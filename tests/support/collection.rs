use super::*;

#[derive(Default, Debug, Clone, PartialEq, Eq)]
struct Backend {
    observed: Vec<Vec<i64>>,
    sampled: usize,
}

impl TranscriptInput<i64> for Backend {
    type Value = i64;

    fn into_value(value: i64) -> i64 { value }

    fn observe(&mut self, _: &str, value: &i64) {
        self.observed.push(vec![*value]);
    }
}

impl TranscriptInput<Vec<i64>> for Backend {
    type Value = Vec<i64>;

    fn into_value(value: Vec<i64>) -> Vec<i64> { value }

    fn observe(&mut self, _: &str, value: &Vec<i64>) {
        self.observed.push(value.clone());
    }
}

impl ChallengeSource<i64> for Backend {
    type Parameters = ();

    fn sample(&mut self, _: &str, _: &()) -> i64 {
        self.sampled += 1;
        3
    }
}

fn inspector(policy: CrossRoundPolicy, mode: InspectionMode) -> TranscriptInspector<Backend> {
    TranscriptInspector::with_backend_and_mode(Backend::default(), mode)
        .require_generator(false)
        .with_cross_round_policy(policy)
}

fn two_rounds(
    transcript: &mut TranscriptInspector<Backend>
) -> (TaggedValue<i64>, TaggedValue<i64>) {
    let early = transcript.add_message("early", 7i64).unwrap();
    transcript.sample_challenge::<i64>("challenge", &["early"], &()).unwrap();
    let late = transcript.add_message("late", 7i64).unwrap();
    (early, late)
}

#[test]
fn collection_keeps_ordered_sources_without_arithmetic() {
    for policy in [CrossRoundPolicy::Error, CrossRoundPolicy::Warning] {
        let mut transcript = inspector(policy, InspectionMode::Full);
        let (early, late) = two_rounds(&mut transcript);
        let sources = vec![late.origin_id.unwrap(), early.origin_id.unwrap(), late.origin_id.unwrap()];
        let backend = transcript.backend.clone();
        let index = transcript.index;
        let round = transcript.round;
        let before = transcript.inspection.lock().unwrap().len();
        let batch = transcript.collect_values(vec![late.clone(), early, late]).unwrap();

        assert_eq!(batch.value(), &[7, 7, 7]);
        assert_eq!(transcript.backend, backend);
        assert_eq!((transcript.index, transcript.round), (index, round));
        assert!(transcript.warnings().unwrap().is_empty());
        let journal = transcript.inspection.lock().unwrap();
        assert_eq!(journal.len(), before + 1);
        assert_eq!(journal[batch.origin_id.unwrap()].operation, OriginOperation::Collection(sources.into()));
    }
}

#[test]
fn collection_projection_preserves_the_individual_rounds() {
    let mut transcript = inspector(CrossRoundPolicy::Error, InspectionMode::Full);
    let (early, late) = two_rounds(&mut transcript);
    let early_id = early.origin_id.unwrap();
    let late_id = late.origin_id.unwrap();
    let batch = transcript.collect_values(vec![early, late]).unwrap();
    let first = batch.get(0).unwrap();
    let second = batch.get(1).unwrap();
    {
        let journal = transcript.inspection.lock().unwrap();
        for (projected, source_id, index) in [(&first, early_id, 0), (&second, late_id, 1)] {
            let origin = &journal[projected.origin_id.unwrap()];
            assert_eq!(origin.operation, OriginOperation::ListElement { list: batch.origin_id.unwrap(), index });
            assert_eq!(origin.submitted_rounds, journal[source_id].submitted_rounds);
            assert_eq!(origin.latest_challenge, journal[source_id].latest_challenge);
            assert_eq!(origin.required_challenge_round, journal[source_id].required_challenge_round);
        }
    }
    assert!(matches!(&first + &second, Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))));
}

#[test]
fn collection_projection_does_not_borrow_another_elements_challenge() {
    let mut transcript = inspector(CrossRoundPolicy::Error, InspectionMode::Full);
    let (early, late) = two_rounds(&mut transcript);
    let challenge = transcript.sample_challenge::<i64>("later_challenge", &["early", "late"], &()).unwrap();
    let protected = (&late * challenge).unwrap();
    let batch = transcript.collect_values(vec![early, protected]).unwrap();
    let projected = batch.get(0).unwrap();
    assert_eq!(transcript.inspection.lock().unwrap()[projected.origin_id.unwrap()].latest_challenge, None);
    assert!(matches!(projected + late, Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))));
}

#[test]
fn collection_registration_observes_once_and_preserves_projection() {
    let mut transcript = inspector(CrossRoundPolicy::Error, InspectionMode::Full);
    let (early, late) = two_rounds(&mut transcript);
    let sources = [early.origin_id.unwrap(), late.origin_id.unwrap()];
    let batch = transcript.collect_values(vec![early, late]).unwrap();
    let collection_id = batch.origin_id.unwrap();
    let observed = transcript.backend.observed.len();
    let registered = transcript.add_computed_message("batch", batch).unwrap();
    assert_eq!(transcript.backend.observed.len(), observed + 1);
    assert_eq!(transcript.backend.observed.last().unwrap(), &[7, 7]);
    let registered_id = registered.origin_id.unwrap();
    let registered = transcript.add_response("batch_again", registered).unwrap();
    let projected = [registered.get(0).unwrap(), registered.get(1).unwrap()];
    let journal = transcript.inspection.lock().unwrap();
    assert_eq!(journal[registered_id].operation, OriginOperation::Registered {
        element_index: transcript.elements["batch"].index, source: Some(collection_id)
    });
    assert_eq!(journal[registered.origin_id.unwrap()].operation, OriginOperation::Registered {
        element_index: transcript.elements["batch_again"].index, source: Some(registered_id)
    });
    for (projected, source) in projected.iter().zip(sources) {
        assert_eq!(journal[projected.origin_id.unwrap()].submitted_rounds, journal[source].submitted_rounds);
    }
}

#[test]
fn collection_rejects_foreign_owners_before_mutation() {
    let mut transcript = inspector(CrossRoundPolicy::Error, InspectionMode::Full);
    let (local, _) = two_rounds(&mut transcript);
    let other = inspector(CrossRoundPolicy::Error, InspectionMode::Full);
    let mut foreign = other.track_local_value(11i64).unwrap();
    // a matching id cannot substitute for ownership of this journal
    foreign.transcript_id = transcript.transcript_id;
    let before = transcript.inspection.lock().unwrap().clone();
    let backend = transcript.backend.clone();
    assert!(matches!(transcript.collect_values(vec![local, foreign]), Err(TranscriptError::DifferentTranscripts)));
    assert_eq!(*transcript.inspection.lock().unwrap(), before);
    assert_eq!(transcript.backend, backend);
}

#[test]
fn collection_rejects_invalid_origins_before_mutation() {
    let transcript = inspector(CrossRoundPolicy::Error, InspectionMode::Full);
    let local = transcript.track_local_value(5i64).unwrap();
    let mut invalid = transcript.track_local_value(6i64).unwrap();
    invalid.origin_id = Some(usize::MAX);
    let before = transcript.inspection.lock().unwrap().clone();
    assert!(matches!(transcript.collect_values(vec![local, invalid]), Err(TranscriptError::InspectionUnavailable)));
    assert_eq!(*transcript.inspection.lock().unwrap(), before);
}

#[test]
fn collection_keeps_warnings_and_checks_later_arithmetic() {
    let mut transcript = inspector(CrossRoundPolicy::Warning, InspectionMode::Full);
    let (early, late) = two_rounds(&mut transcript);
    (&early + &late).unwrap();
    let before = transcript.warnings().unwrap();
    assert_eq!(before.len(), 1);
    let batch = transcript.collect_values(vec![early, late]).unwrap();
    let first = batch.get(0).unwrap();
    let second = batch.get(1).unwrap();
    assert_eq!(transcript.warnings().unwrap(), before);
    (first + second).unwrap();
    assert_eq!(transcript.warnings().unwrap().len(), 2);
}

#[test]
fn collection_projection_respects_transform_and_commitment_boundaries() {
    let mut transcript = inspector(CrossRoundPolicy::Error, InspectionMode::Full);
    let (early, late) = two_rounds(&mut transcript);
    let batch = transcript.collect_values(vec![early, late]).unwrap();
    let transformed = batch.map(|values| values.iter().rev().copied().collect::<Vec<_>>()).unwrap();
    let projected = transformed.get(0).unwrap();
    {
        let journal = transcript.inspection.lock().unwrap();
        assert_eq!(journal[projected.origin_id.unwrap()].submitted_rounds,
            journal[transformed.origin_id.unwrap()].submitted_rounds);
    }
    transcript.add_commitment("root", 19i64).unwrap();
    let bound = transcript.bind_committed_response("root", batch).unwrap();
    let projected = bound.get(0).unwrap();
    let journal = transcript.inspection.lock().unwrap();
    assert_eq!(journal[projected.origin_id.unwrap()].submitted_rounds,
        journal[bound.origin_id.unwrap()].submitted_rounds);
    assert_eq!(journal[projected.origin_id.unwrap()].required_challenge_round,
        journal[bound.origin_id.unwrap()].required_challenge_round);
}

#[test]
fn collection_empty_and_invalid_index_do_not_add_spurious_origins() {
    let transcript = inspector(CrossRoundPolicy::Error, InspectionMode::Full);
    let batch = transcript.collect_values::<i64>(Vec::new()).unwrap();
    let before = transcript.inspection.lock().unwrap().clone();
    assert!(batch.value().is_empty());
    assert!(matches!(batch.get(0), Err(TranscriptError::TypeError(_))));
    assert_eq!(*transcript.inspection.lock().unwrap(), before);
    assert!(transcript.warnings().unwrap().is_empty());
}

#[test]
fn collection_disabled_uses_current_values_without_retained_origins() {
    let full = inspector(CrossRoundPolicy::Error, InspectionMode::Full);
    let source = full.track_local_value(12i64).unwrap();
    let disabled = inspector(CrossRoundPolicy::Warning, InspectionMode::Disabled);
    let local = disabled.track_local_value(13i64).unwrap();
    let batch = disabled.collect_values(vec![source, local]).unwrap();
    assert_eq!(batch.value(), &[12, 13]);
    let item = batch.get(1).unwrap();
    assert_eq!(*item.value(), 13);
    assert_eq!(item.origin_id, None);
    assert_eq!(batch.origin_id, None);
    assert!(disabled.inspection.lock().unwrap().is_empty());
    assert!(disabled.warnings().unwrap().is_empty());
}
