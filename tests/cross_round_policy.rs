use std::cell::Cell;
use std::panic::{AssertUnwindSafe, catch_unwind};

use fs_vuln_detection::{
    CrossRoundPolicy, FSHash, InspectionMode, TaggedValue, TranscriptError,
    TranscriptInspector, Value
};
use k256::ProjectivePoint;
use num_bigint::BigInt;
use sha3::Sha3_256;

struct TestHash;

impl FSHash for TestHash {
    fn hash(_input: &[u8]) -> Vec<u8> {
        vec![7]
    }
}

fn two_rounds(
    mut transcript: TranscriptInspector
) -> (TranscriptInspector, TaggedValue, TaggedValue) {
    transcript.add_generator("g", Value::int(2)).unwrap();
    let earlier = transcript.add_message("m0", Value::int(3)).unwrap();
    transcript.record_challenge::<TestHash>(
        "e0", &["g", "m0"], &BigInt::from(97)
    ).unwrap();
    let later = transcript.add_message("m1", Value::int(11)).unwrap();
    (transcript, earlier, later)
}

fn warning_rounds() -> (TranscriptInspector, TaggedValue, TaggedValue) {
    two_rounds(TranscriptInspector::new(b"cross-round-policy")
        .with_cross_round_policy(CrossRoundPolicy::Warning))
}

fn warning_ids(transcript: &TranscriptInspector) -> Vec<usize> {
    transcript.warnings().unwrap().iter().map(|warning| {
        warning.operation_id.expect("arithmetic warning identifies its recorded operation")
    }).collect()
}

#[test]
fn test_default_policy() {
    for transcript in [
        TranscriptInspector::new(b"cross-round-policy"),
        TranscriptInspector::new(b"cross-round-policy")
            .with_cross_round_policy(CrossRoundPolicy::Error)
    ] {
        let (transcript, earlier, later) = two_rounds(transcript);
        let called = Cell::new(false);
        assert!(matches!(
            &earlier + &later,
            Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))
        ));
        assert!(matches!(
            earlier.zip_map(&later, |_, _| { called.set(true); Value::int(0) }),
            Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))
        ));
        assert!(!called.get());
        assert!(transcript.warnings().unwrap().is_empty());
    }
}

#[test]
fn test_warning_policy() {
    let (transcript, earlier, later) = warning_rounds();
    let before = transcript.transcript_bytes().to_vec();
    let result = (&earlier + &later).unwrap();
    assert_eq!(result.as_bigint(), Some(&BigInt::from(14)));

    let warnings = transcript.warnings().unwrap();
    assert_eq!(warnings.len(), 1);
    assert_eq!(warnings[0].left, "m0");
    assert_eq!(warnings[0].right, "m1");
    assert!(warnings[0].to_string().contains("m0"));
    assert!(warnings[0].to_string().contains("m1"));
    assert_eq!(warning_ids(&transcript), vec![warnings[0].operation_id.unwrap()]);
    assert_eq!(transcript.transcript_bytes(), before);
}

#[test]
fn test_native_and_inspector_operations() {
    let (transcript, earlier, later) = warning_rounds();
    let earlier = earlier.map(|value| match value {
        Value::Integer(value) => value.clone(),
        _ => unreachable!()
    }).unwrap();
    let later = later.map(|value| match value {
        Value::Integer(value) => value.clone(),
        _ => unreachable!()
    }).unwrap();
    let called = Cell::new(0);
    let sum = earlier.zip_map(&later, |left, right| {
        called.set(called.get() + 1);
        left + right
    }).unwrap();
    assert_eq!(called.get(), 1);
    assert_eq!(sum.value(), &BigInt::from(14));
    assert_eq!(transcript.add_values(&earlier, &later).unwrap().value(), &BigInt::from(14));
    assert_eq!(transcript.sub_values(earlier.clone(), &later).unwrap().value(), &BigInt::from(-8));
    assert_eq!(transcript.mul_values(&earlier, later.clone()).unwrap().value(), &BigInt::from(33));
    assert_eq!(earlier.add_with_inspector(&transcript, later).unwrap().value(), &BigInt::from(14));

    let ids = warning_ids(&transcript);
    assert_eq!(ids.len(), 5);
    assert!(ids.windows(2).all(|pair| pair[0] < pair[1]));
}

#[test]
fn test_compound_operations() {
    let (transcript, earlier, later) = warning_rounds();
    let factor = transcript.track_constant(Value::int(2)).unwrap();

    assert_eq!(factor.mul_sum(&earlier, &later).unwrap().as_bigint(), Some(&BigInt::from(28)));
    assert_eq!(earlier.sub_mul(&later, &factor).unwrap().as_bigint(), Some(&BigInt::from(-16)));
    assert_eq!(earlier.sub_mul_with_inspector(&transcript, &later, &factor)
        .unwrap().as_bigint(), Some(&BigInt::from(-16)));

    let ids = warning_ids(&transcript);
    assert_eq!(ids.len(), 3);
    assert!(ids.windows(2).all(|pair| pair[0] < pair[1]));
}

#[test]
fn test_compound_challenge_and_pairs() {
    let (mut transcript, earlier, later) = warning_rounds();
    let challenge = transcript.record_challenge::<TestHash>(
        "e1", &["g", "m0", "m1"], &BigInt::from(97)
    ).unwrap();
    assert!(earlier.sub_mul(&later, &challenge).is_ok());
    assert!(challenge.mul_sum(&earlier, &later).is_ok());
    assert!(transcript.warnings().unwrap().is_empty());

    let newest = transcript.add_message("m2", Value::int(5)).unwrap();
    assert!(earlier.sub_mul(&later, &newest).is_ok());
    let warnings = transcript.warnings().unwrap();
    assert_eq!(warnings.len(), 3);
    assert!(warnings.iter().all(|warning| warning.operation_id == warnings[0].operation_id));
    let pairs: Vec<_> = warnings.iter().map(|warning| (warning.left.as_str(), warning.right.as_str())).collect();
    assert_eq!(pairs, vec![("m0", "m1"), ("m0", "m2"), ("m1", "m2")]);
}

#[test]
fn test_parallel_warnings() {
    let (transcript, earlier, later) = warning_rounds();
    std::thread::scope(|scope| {
        for _ in 0..4 {
            let earlier = &earlier;
            let later = &later;
            scope.spawn(move || {
                for _ in 0..32 {
                    assert_eq!((earlier + later).unwrap().as_bigint(), Some(&BigInt::from(14)));
                }
            });
        }
    });
    let ids = warning_ids(&transcript);
    assert_eq!(ids.len(), 128);
    assert!(ids.windows(2).all(|pair| pair[0] < pair[1]));
    drop(transcript);
    assert!(matches!(&earlier + &later, Err(TranscriptError::InspectionUnavailable)));
}

#[test]
fn test_other_errors() {
    let (mut transcript, earlier, later) = warning_rounds();
    let mut other = TranscriptInspector::new(b"other-policy")
        .with_cross_round_policy(CrossRoundPolicy::Warning);
    let foreign = other.add_message("foreign", Value::int(5)).unwrap();
    let called = Cell::new(false);
    assert!(matches!(&earlier + &foreign, Err(TranscriptError::DifferentTranscripts)));
    assert!(matches!(earlier.zip_map(&foreign, |_, _| {
        called.set(true);
        Value::int(0)
    }), Err(TranscriptError::DifferentTranscripts)));
    assert!(!called.get());
    assert!(matches!(
        earlier.sub_mul(&later, &foreign),
        Err(TranscriptError::DifferentTranscripts)
    ));
    let before = transcript.transcript_bytes().to_vec();
    assert!(matches!(
        transcript.record_challenge::<TestHash>("e1", &["g", "m0"], &BigInt::from(97)),
        Err(TranscriptError::NotEveryProverMessagesIncluded)
    ));
    assert_eq!(transcript.transcript_bytes(), before);
    assert!(transcript.warnings().unwrap().is_empty());
    assert!(other.warnings().unwrap().is_empty());
}

#[test]
fn test_failed_operations() {
    let (mut transcript, earlier, later) = warning_rounds();
    let point = transcript.add_message("point", Value::Point(ProjectivePoint::GENERATOR)).unwrap();
    let before = transcript.transcript_bytes().to_vec();
    assert!(matches!(&earlier + &point, Err(TranscriptError::TypeError(_))));
    assert!(matches!(transcript.add_values(&earlier, &point), Err(TranscriptError::TypeError(_))));
    let factor = transcript.track_constant(Value::int(2)).unwrap();
    assert!(matches!(factor.mul_sum(&earlier, &point), Err(TranscriptError::TypeError(_))));
    assert!(transcript.warnings().unwrap().is_empty());

    let called = Cell::new(0);
    let failed = catch_unwind(AssertUnwindSafe(|| {
        let _ = earlier.zip_map(&later, |_, _| -> Value {
            called.set(called.get() + 1);
            panic!("native calculation failed")
        });
    }));
    assert!(failed.is_err());
    assert_eq!(called.get(), 1);
    assert!(transcript.warnings().unwrap().is_empty());
    assert_eq!(transcript.transcript_bytes(), before);
    assert_eq!((&earlier + &later).unwrap().as_bigint(), Some(&BigInt::from(14)));
    assert_eq!(transcript.warnings().unwrap().len(), 1);
}

#[test]
fn test_warning_modes() {
    fn run(mode: InspectionMode) -> (Value, Value, Vec<u8>, usize) {
        let (mut transcript, earlier, later) = two_rounds(
            TranscriptInspector::with_mode(b"cross-round-policy", mode)
                .with_cross_round_policy(CrossRoundPolicy::Warning)
        );
        let response = (&earlier + &later).unwrap();
        let value = response.value().clone();
        transcript.add_response("response", response).unwrap();
        let challenge = transcript.record_challenge::<Sha3_256>(
            "e1", &["g", "m0", "m1", "response"], &BigInt::from(97)
        ).unwrap();
        (value, challenge.into_value(), transcript.transcript_bytes().to_vec(),
            transcript.warnings().unwrap().len())
    }

    let full = run(InspectionMode::Full);
    let disabled = run(InspectionMode::Disabled);
    assert_eq!((&full.0, &full.1, &full.2), (&disabled.0, &disabled.1, &disabled.2));
    assert_eq!(full.3, 1);
    assert_eq!(disabled.3, 0);
}

#[test]
fn test_warning_history() {
    let (mut transcript, earlier, later) = warning_rounds();
    let result = (&earlier + &later).unwrap();
    let first = transcript.warnings().unwrap();
    assert_eq!(first.len(), 1);
    assert_eq!(transcript.warnings().unwrap(), first);

    // reading diagnostics preserves the finding and the mixed result's provenance
    let alias = transcript.add_response("response", result).unwrap();
    let reused = (&alias + &earlier).unwrap();
    assert_eq!(reused.as_bigint(), Some(&BigInt::from(17)));
    let next = transcript.warnings().unwrap();
    assert_eq!(next.len(), 2);
    assert_eq!(next[0], first[0]);
    assert!(next[1].operation_id > first[0].operation_id);
    assert_eq!(next[1].left, "response");
    assert_eq!(next[1].right, "m0");

    let challenge = transcript.record_challenge::<TestHash>(
        "e1", &["g", "m0", "m1", "response"], &BigInt::from(97)
    ).unwrap();
    assert!(((&challenge * &alias).unwrap() + &earlier).is_ok());
    assert_eq!(transcript.warnings().unwrap(), next);
    assert!((&alias + &earlier).is_ok());
    assert_eq!(transcript.warnings().unwrap().len(), 3);
}

#[test]
fn test_mapped_policy() {
    let (transcript, earlier, later) = warning_rounds();
    let mut backend = None;
    let parked = transcript.map_backend(|value| backend = Some(value));
    assert_eq!((&earlier + &later).unwrap().as_bigint(), Some(&BigInt::from(14)));
    assert_eq!(parked.warnings().unwrap().len(), 1);
    let moved = parked.map_backend(|()| backend.take().unwrap());
    assert_eq!((&earlier - &later).unwrap().as_bigint(), Some(&BigInt::from(-8)));
    assert_eq!(moved.warnings().unwrap().len(), 2);
    assert_eq!(moved.mode(), InspectionMode::Full);

    let (strict, earlier, later) = two_rounds(TranscriptInspector::new(b"strict-move"));
    let strict = strict.map_backend(|backend| backend);
    assert!(matches!(
        earlier + later,
        Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))
    ));
    assert!(strict.warnings().unwrap().is_empty());
}

#[test]
fn test_explicit_check() {
    let (transcript, earlier, later) = warning_rounds();
    let (reference, reference_earlier, reference_later) = warning_rounds();
    let before = transcript.transcript_bytes().to_vec();
    transcript.check_cross_round_interaction("m0", "m1").unwrap();
    let warnings = transcript.warnings().unwrap();
    assert_eq!(warnings.len(), 1);
    assert_eq!(warnings[0].operation_id, None);
    assert_eq!(warnings[0].left, "m0");
    assert_eq!(warnings[0].right, "m1");
    transcript.check_cross_round_interaction("m0", "m0").unwrap();
    for (left, right) in [("missing", "m0"), ("m0", "missing")] {
        assert!(matches!(
            transcript.check_cross_round_interaction(left, right),
            Err(TranscriptError::UnknownElement(label)) if label == "missing"
        ));
    }
    assert_eq!(transcript.warnings().unwrap(), warnings);
    assert_eq!(transcript.transcript_bytes(), before);

    // an explicit check has no arithmetic node and does not change the next origin id
    let actual = (&earlier + &later).unwrap();
    let expected = (&reference_earlier + &reference_later).unwrap();
    assert_eq!(actual.value(), expected.value());
    let findings = transcript.warnings().unwrap();
    assert_eq!(findings.len(), 2);
    assert_eq!(findings[0], warnings[0]);
    assert_eq!(findings[1].operation_id, Some(warning_ids(&reference)[0]));
}

#[test]
fn test_configuration_boundary() {
    for kind in 0..3 {
        let mut transcript = TranscriptInspector::new(b"late-policy");
        match kind {
            0 => { transcript.add_message("m", Value::int(3)).unwrap(); }
            1 => { transcript.track_local_value(Value::int(3)).unwrap(); }
            _ => { transcript.track_constant(Value::int(3)).unwrap(); }
        };
        let late = catch_unwind(AssertUnwindSafe(|| {
            transcript.with_cross_round_policy(CrossRoundPolicy::Warning)
        }));
        assert!(late.is_err());
    }
}
