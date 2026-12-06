use super::*;
use std::panic::{AssertUnwindSafe, catch_unwind};

struct FixedHash;

impl FSHash for FixedHash {
    fn hash(_: &[u8]) -> Vec<u8> {
        vec![7]
    }
}

fn two_rounds() -> (TranscriptInspector, TaggedValue, TaggedValue, TaggedValue) {
    let mut transcript = TranscriptInspector::new(b"origin-labels").require_generator(false);
    let first = transcript.add_message("first", Value::int(3)).unwrap();
    let challenge = transcript.record_challenge::<FixedHash>(
        "e0", &["first"], &BigInt::from(97)
    ).unwrap();
    let later = transcript.add_message("later", Value::int(5)).unwrap();
    (transcript, first, later, challenge)
}

fn assert_conflict<T: fmt::Debug>(
    result: Result<T, TranscriptError>,
    left: &str,
    right: &str
) {
    let error = result.unwrap_err();
    assert_eq!(error, TranscriptError::SuspiciousCrossRoundInteraction(left.into(), right.into()));
    assert_eq!(error.to_string(), format!(
        "Suspicious interaction between '{left}' and '{right}': no sufficiently late challenge in the observed computation"
    ));
}

#[test]
fn test_registered_origin_labels() {
    let (mut transcript, first, later, _) = two_rounds();
    let original = transcript.inspection.lock().unwrap()[first.origin_id.unwrap()].clone();
    let response = transcript.add_response("response", first.clone()).unwrap();
    let alias = transcript.add_response("alias", response.clone()).unwrap();
    for (value, label) in [(&first, "first"), (&response, "response"), (&alias, "alias")] {
        assert_conflict(value + &later, label, "later");
        assert_conflict(value - &later, label, "later");
        assert_conflict(value * &later, label, "later");
        assert_conflict(&later + value, "later", label);
        assert_conflict(transcript.check_cross_round_interaction(label, "later"), label, "later");
    }
    let origins = transcript.inspection.lock().unwrap();
    assert_eq!(origins[first.origin_id.unwrap()], original);
    assert_eq!(origins[response.origin_id.unwrap()].operation, OriginOperation::Registered {
        element_index: transcript.elements["response"].index, source: first.origin_id
    });
    assert_eq!(origins[alias.origin_id.unwrap()].operation, OriginOperation::Registered {
        element_index: transcript.elements["alias"].index, source: response.origin_id
    });
}

#[test]
fn test_committed_origin_labels() {
    let (mut transcript, first, later, _) = two_rounds();
    let unit = transcript.track_constant(Value::int(1)).unwrap();
    let computed = (&first * &unit).unwrap();
    let source = computed.origin_id;
    let commitment = transcript.add_commitment("commitment", Value::int(11)).unwrap();
    let received = transcript.bind_committed_value("commitment", Value::int(3)).unwrap();
    let received_again = transcript.bind_committed_value("commitment", Value::int(3)).unwrap();
    let bound = transcript.bind_committed_response("commitment", computed).unwrap();
    let alias = transcript.add_response("bound response", bound.clone()).unwrap();
    let saved = transcript.inspection.lock().unwrap().clone();
    let bytes = transcript.transcript_bytes().to_vec();
    for value in [&received, &received_again, &bound, &commitment] {
        assert_conflict(&first + value, "first", "commitment");
        assert_conflict(value - &first, "commitment", "first");
    }
    assert_conflict(&first + &alias, "first", "bound response");
    assert_conflict(&first + &bound, "first", "commitment");
    assert_conflict(&first + &later, "first", "later");
    let origins = transcript.inspection.lock().unwrap();
    assert_eq!(*origins, saved);
    assert_eq!(transcript.transcript_bytes(), bytes);
    assert_eq!(origins[bound.origin_id.unwrap()].operation, OriginOperation::CommittedValue {
        commitment: commitment.origin_id.unwrap(), source
    });
    assert_eq!(origins[alias.origin_id.unwrap()].operation, OriginOperation::Registered {
        element_index: transcript.elements["bound response"].index, source: bound.origin_id
    });
}

#[test]
fn test_arithmetic_origin_labels() {
    let (mut transcript, first, later, _) = two_rounds();
    let unit = transcript.track_constant(Value::int(1)).unwrap();
    let list = first.map(|value| Value::List(vec![value.clone()])).unwrap();
    let commitment = transcript.add_commitment("commitment", Value::int(11)).unwrap();
    let bound = transcript.bind_committed_value("commitment", Value::int(3)).unwrap();
    let values = [
        (&first + &unit).unwrap(),
        (&first - &unit).unwrap(),
        (&first * &unit).unwrap(),
        first.modulo(&unit).unwrap(),
        first.modpow(&BigInt::from(2), &BigInt::from(97)).unwrap(),
        first.map(Clone::clone).unwrap(),
        first.zip_map(&unit, |left, _| left.clone()).unwrap(),
        list.get(0).unwrap()
    ];
    let derived_bound = (&bound + &unit).unwrap();
    let derived_label = format!("operation #{}", derived_bound.origin_id.unwrap());
    assert_conflict(&first + &derived_bound, "first", &derived_label);
    assert_conflict(&first + &bound, "first", "commitment");
    assert_conflict(&first + &commitment, "first", "commitment");
    let saved = transcript.inspection.lock().unwrap().clone();
    for value in values {
        let label = format!("operation #{}", value.origin_id.unwrap());
        assert_conflict(&value + &later, &label, "later");
        assert_conflict(&later + &value, "later", &label);
    }
    assert_eq!(*transcript.inspection.lock().unwrap(), saved);
}

#[test]
fn test_compound_origin_labels() {
    let (mut transcript, first, later, challenge) = two_rounds();
    let unit = transcript.track_constant(Value::int(1)).unwrap();
    let saved = transcript.inspection.lock().unwrap().clone();
    assert_conflict(challenge.mul_sum(&first, &later), "first", "later");
    assert_conflict(first.sub_mul(&unit, &later), "first", "later");
    assert_conflict(later.sub_mul(&unit, &first), "later", "first");
    assert_eq!(*transcript.inspection.lock().unwrap(), saved);
    let next = transcript.record_challenge::<FixedHash>(
        "e1", &["first", "later"], &BigInt::from(97)
    ).unwrap();
    let sum = next.mul_sum(&first, &later).unwrap();
    let difference = first.sub_mul(&later, &next).unwrap();
    assert_eq!(sum.as_bigint(), Some(&BigInt::from(56)));
    assert_eq!(difference.as_bigint(), Some(&BigInt::from(-14)));
    let latest = transcript.add_message("latest", Value::int(13)).unwrap();
    for value in [&sum, &difference] {
        assert_conflict(value + &latest,
            &format!("operation #{}", value.origin_id.unwrap()), "latest");
    }
}

#[test]
fn test_failed_origin_labels() {
    let (mut transcript, first, later, _) = two_rounds();
    let commitment = transcript.add_commitment("commitment", Value::int(11)).unwrap();
    let after_commitment = transcript.track_constant(Value::int(3)).unwrap();
    let mut invalid = first.clone();
    invalid.origin_id = Some(usize::MAX);
    let saved = transcript.inspection.lock().unwrap().clone();
    let bytes = transcript.transcript_bytes().to_vec();
    let index = transcript.index;
    assert_eq!(transcript.add_message("", Value::int(3)).unwrap_err(), TranscriptError::EmptyElementLabel);
    assert_eq!(transcript.add_message("first", Value::int(3)).unwrap_err(),
        TranscriptError::DuplicateElementLabel("first".into()));
    assert_eq!(transcript.add_response("first", first.clone()).unwrap_err(),
        TranscriptError::TypeError("Transcript element 'first' already exists".into()));
    assert_eq!(transcript.add_response("invalid", invalid).unwrap_err(), TranscriptError::InspectionUnavailable);
    assert_eq!(transcript.record_challenges::<FixedHash>(
        &["e1", "e1"], &["first", "later", "commitment"], &BigInt::from(97)
    ).unwrap_err(), TranscriptError::TypeError("Challenge batch contains duplicate names".into()));
    assert_eq!(transcript.bind_committed_value("unknown", Value::int(3)).unwrap_err(),
        TranscriptError::UnknownElement("unknown".into()));
    assert_eq!(transcript.bind_committed_value("first", Value::int(3)).unwrap_err(),
        TranscriptError::TypeError("Transcript element 'first' is not a commitment".into()));
    assert_eq!(transcript.bind_committed_response("commitment", after_commitment).unwrap_err(),
        TranscriptError::TypeError("A computed value must precede the commitment that binds it".into()));
    assert_eq!(*transcript.inspection.lock().unwrap(), saved);
    assert_eq!(transcript.transcript_bytes(), bytes);
    assert_eq!(transcript.index, index);
    assert_conflict(&first + &later, "first", "later");
    assert_conflict(&first + &commitment, "first", "commitment");
    let response = transcript.add_response("recovered", first).unwrap();
    assert_eq!(transcript.elements["recovered"].index, index);
    assert_conflict(&response + &later, "recovered", "later");
}

#[test]
fn test_parked_origin_labels() {
    let (transcript, first, later, _) = two_rounds();
    let saved = transcript.inspection.lock().unwrap().clone();
    let mut backend = None;
    let parked = transcript.map_backend(|value| backend = Some(value));
    assert_conflict(&first + &later, "first", "later");
    let mut transcript = parked.map_backend(|()| backend.take().unwrap());
    let alias = transcript.add_response("alias", first.clone()).unwrap();
    let (left, right) = (alias.clone(), later.clone());
    let error = std::thread::spawn(move || left + right).join().unwrap();
    assert_conflict(error, "alias", "later");
    let origins = transcript.inspection.lock().unwrap();
    assert!(origins.iter().take(saved.len()).eq(saved.iter()));
    drop(origins);
    drop(transcript);
    assert_eq!((&first + &later).unwrap_err(), TranscriptError::InspectionUnavailable);
}

#[test]
fn test_poisoned_origin_labels() {
    let (mut transcript, first, later, _) = two_rounds();
    let saved = transcript.inspection.lock().unwrap().clone();
    let bytes = transcript.transcript_bytes().to_vec();
    let context = Arc::clone(&transcript.inspection);
    assert!(catch_unwind(AssertUnwindSafe(|| {
        let _guard = context.lock().unwrap();
        panic!("poison the inspection context")
    })).is_err());
    assert_eq!((&first + &later).unwrap_err(), TranscriptError::InspectionStatePoisoned);
    assert_eq!(transcript.add_message("new", Value::int(1)).unwrap_err(), TranscriptError::InspectionStatePoisoned);
    assert_eq!(transcript.add_response("response", first).unwrap_err(), TranscriptError::InspectionStatePoisoned);
    assert_eq!(transcript.record_challenges::<FixedHash>(
        &["e1", "e2"], &["first", "later"], &BigInt::from(97)
    ).unwrap_err(), TranscriptError::InspectionStatePoisoned);
    assert_eq!(**transcript.inspection.lock().unwrap_err().get_ref(), saved);
    assert_eq!(transcript.transcript_bytes(), bytes);
    assert!(!transcript.elements.contains_key("new"));
    assert!(!transcript.elements.contains_key("response"));
}


#[test]
fn report_layout() {
    println!("LAYOUT ValueOrigin={} OriginJournal={} TaggedValue={} pointer={}",
        std::mem::size_of::<ValueOrigin>(), std::mem::size_of::<OriginJournal>(),
        std::mem::size_of::<TaggedValue>(), std::mem::size_of::<usize>());
}
