use super::*;
use std::cell::Cell;
use std::panic::{AssertUnwindSafe, catch_unwind};
use num_traits::ToPrimitive;

struct FixedHash;

impl FSHash for FixedHash {
    fn hash(_: &[u8]) -> Vec<u8> {
        vec![7]
    }
}

fn two_rounds(mode: InspectionMode) -> (TranscriptInspector, TaggedValue, TaggedValue, TaggedValue) {
    let mut transcript = TranscriptInspector::with_mode(b"pcs-arithmetic", mode);
    transcript.add_generator("g", Value::int(2)).unwrap();
    let a = transcript.add_message("a", Value::int(3)).unwrap();
    transcript.record_challenge::<FixedHash>("e0", &["g", "a"], &BigInt::from(97)).unwrap();
    let b = transcript.add_message("b", Value::int(11)).unwrap();
    let challenge = transcript.record_challenge::<FixedHash>(
        "e1", &["g", "a", "b"], &BigInt::from(97)
    ).unwrap();
    (transcript, a, b, challenge)
}

fn native(value: &TaggedValue) -> TaggedValue<u64> {
    value.map(|value| match value {
        Value::Integer(value) => value.to_u64().unwrap(),
        _ => panic!("integer fixture expected")
    }).unwrap()
}

#[test]
fn test_sub_mul() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let (transcript, a, b, challenge) = two_rounds(mode);
        let before = transcript.inspection.lock().unwrap().clone();
        let bytes = transcript.transcript_bytes().to_vec();
        let result = a.sub_mul(&b, &challenge).unwrap();
        assert_eq!(result.as_bigint(), Some(&BigInt::from(-56)));
        assert_eq!(transcript.transcript_bytes(), bytes);
        let origins = transcript.inspection.lock().unwrap();
        if mode == InspectionMode::Full {
            assert_eq!(origins.len(), before.len() + 1);
            let origin = &origins[result.origin_id.unwrap()];
            assert_eq!(origin.operation, OriginOperation::SubMul(
                a.origin_id.unwrap(), b.origin_id.unwrap(), challenge.origin_id.unwrap()
            ));
            assert_eq!(origin.submitted_rounds.as_deref(), Some([0, 1].as_slice()));
            assert_eq!(origin.latest_challenge, Some(1));
            drop(origins);
            assert!(matches!(&a - &b, Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))));
            assert!(matches!(&a * &b, Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))));
        } else {
            assert!(origins.is_empty());
            assert!(result.origin_id.is_none());
        }
    }
}

#[test]
fn test_sub_mul_errors() {
    let (transcript, a, b, challenge) = two_rounds(InspectionMode::Full);
    let neutral = transcript.track_constant(Value::int(1)).unwrap();
    let point = transcript.track_constant(Value::point(ProjectivePoint::GENERATOR)).unwrap();
    let other = TranscriptInspector::new(b"other-pcs-arithmetic");
    let foreign = other.track_constant(Value::int(1)).unwrap();
    let before = transcript.inspection.lock().unwrap().clone();
    for result in [a.sub_mul(&b, &neutral), a.sub_mul(&neutral, &b)] {
        assert!(matches!(result, Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))));
    }
    for result in [a.sub_mul(&point, &challenge), point.sub_mul(&point, &point)] {
        assert!(matches!(result, Err(TranscriptError::TypeError(_))));
    }
    for result in [foreign.sub_mul(&b, &challenge), a.sub_mul(&foreign, &challenge), a.sub_mul(&b, &foreign)] {
        assert_eq!(result.unwrap_err(), TranscriptError::DifferentTranscripts);
    }
    assert_eq!(*transcript.inspection.lock().unwrap(), before);
}

#[test]
fn test_sub_mul_rounding() {
    let transcript = TranscriptInspector::new(b"sub-mul-rounding");
    let a = transcript.track_constant(1.0f64 + f64::EPSILON).unwrap();
    let b = transcript.track_constant(1.0f64).unwrap();
    let c = transcript.track_constant(1.0e16f64).unwrap();
    let expected = (*a.value() - *b.value()) * *c.value();
    let distributed = *a.value() * *c.value() - *b.value() * *c.value();
    assert_ne!(expected, distributed);
    assert_eq!(*a.sub_mul(&b, &c).unwrap().value(), expected);
}

#[test]
fn test_map_batch_origins() {
    let (transcript, a, b, challenge) = two_rounds(InspectionMode::Full);
    let inputs = [native(&a), native(&b), native(&challenge)];
    let before = transcript.inspection.lock().unwrap().len();
    let bytes = transcript.transcript_bytes().to_vec();
    let calls = Cell::new(0);
    let outputs = TaggedValue::map_batch(&inputs, |values| {
        calls.set(calls.get() + 1);
        values.iter().map(|value| value * value).collect()
    }).unwrap();
    assert_eq!(calls.get(), 1);
    assert_eq!(outputs.iter().map(|value| *value.value()).collect::<Vec<_>>(), vec![9, 121, 49]);
    assert_eq!(transcript.transcript_bytes(), bytes);
    let origins = transcript.inspection.lock().unwrap();
    assert_eq!(origins.len(), before + inputs.len());
    for (input, output) in inputs.iter().zip(&outputs) {
        let source = &origins[input.origin_id.unwrap()];
        let result = &origins[output.origin_id.unwrap()];
        assert_eq!(result.operation, OriginOperation::NativeUnary(input.origin_id.unwrap()));
        assert_eq!(result.submitted_rounds, source.submitted_rounds);
        assert_eq!(result.latest_challenge, source.latest_challenge);
        assert_eq!(result.required_challenge_round, source.required_challenge_round);
    }
    drop(origins);
    // an unrelated challenge in the batch must not authorize the other two results
    assert!(matches!(&outputs[0] + &outputs[1], Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))));
    let weighted = (&outputs[2] * &outputs[0]).unwrap();
    assert!((weighted + &outputs[1]).is_ok());
}

#[test]
fn test_map_batch_contexts() {
    let first = TranscriptInspector::new(b"batch-context");
    let other = TranscriptInspector::new(b"batch-context");
    let valid = first.track_constant(3u64).unwrap();
    let foreign = other.track_constant(5u64).unwrap();
    let mut collision = foreign.clone();
    collision.transcript_id = valid.transcript_id;
    let mut missing = valid.clone();
    missing.origin_id = None;
    let mut invalid = valid.clone();
    invalid.origin_id = Some(usize::MAX);
    let before = first.inspection.lock().unwrap().clone();
    for value in [foreign, collision, missing, invalid] {
        let inputs = [valid.clone(), value];
        let result = TaggedValue::map_batch::<u64>(&inputs, |_| panic!("invalid context ran native code"));
        assert!(matches!(result, Err(TranscriptError::DifferentTranscripts | TranscriptError::InspectionUnavailable)));
        assert_eq!(*first.inspection.lock().unwrap(), before);
    }
    let expired = {
        let transcript = TranscriptInspector::new(b"expired-batch");
        transcript.track_constant(5u64).unwrap()
    };
    assert!(matches!(
        TaggedValue::map_batch::<u64>(&[expired], |_| panic!("expired context ran native code")),
        Err(TranscriptError::InspectionUnavailable)
    ));
}

#[test]
fn test_map_batch_atomicity() {
    let transcript = TranscriptInspector::new(b"batch-atomicity");
    let input = transcript.track_constant(3u64).unwrap();
    let before = transcript.inspection.lock().unwrap().clone();
    for count in [0, 2] {
        let calls = Cell::new(0);
        let result = TaggedValue::map_batch(std::slice::from_ref(&input), |_| {
            calls.set(calls.get() + 1);
            vec![1u64; count]
        });
        assert!(matches!(result, Err(TranscriptError::TypeError(_))));
        assert_eq!(calls.get(), 1);
        assert_eq!(*transcript.inspection.lock().unwrap(), before);
    }
    let result = catch_unwind(AssertUnwindSafe(|| {
        TaggedValue::map_batch::<u64>(std::slice::from_ref(&input), |_| panic!("native failure"))
    }));
    assert!(result.is_err());
    assert_eq!(*transcript.inspection.lock().unwrap(), before);
    let recovered = TaggedValue::map_batch(std::slice::from_ref(&input), |values| values.to_vec()).unwrap();
    assert_eq!(recovered[0].origin_id, Some(before.len()));
}

#[test]
fn test_map_batch_disabled_and_empty() {
    let first = TranscriptInspector::with_mode(b"disabled-batch", InspectionMode::Disabled);
    let second = TranscriptInspector::with_mode(b"disabled-batch-other", InspectionMode::Disabled);
    let inputs = [first.track_constant(3u64).unwrap(), second.track_constant(5u64).unwrap()];
    let calls = Cell::new(0);
    let outputs = TaggedValue::map_batch(&inputs, |values| {
        calls.set(calls.get() + 1);
        values.iter().map(|value| value * value).collect()
    }).unwrap();
    assert_eq!(calls.get(), 1);
    assert_eq!(outputs.iter().map(|value| *value.value()).collect::<Vec<_>>(), vec![9, 25]);
    assert!(outputs.iter().all(|value| value.origin_id.is_none() && value.transcript_id.is_nil()));
    assert!(first.inspection.lock().unwrap().is_empty());
    assert!(second.inspection.lock().unwrap().is_empty());
    assert!(matches!(TaggedValue::map_batch(&inputs, |_| vec![1u64]), Err(TranscriptError::TypeError(_))));
    drop(first);
    drop(second);
    assert!(TaggedValue::map_batch(&inputs, |values| values.to_vec()).is_ok());
    let outputs = TaggedValue::<u64>::map_batch(&[], |values| {
        calls.set(calls.get() + 1);
        assert!(values.is_empty());
        Vec::<u32>::new()
    }).unwrap();
    assert!(outputs.is_empty());
    assert_eq!(calls.get(), 2);
    assert!(matches!(TaggedValue::<u64>::map_batch(&[], |_| vec![1u32]), Err(TranscriptError::TypeError(_))));
}
