use fs_vuln_detection::{InspectionMode, TaggedValue, TranscriptError, TranscriptInspector, Value};
use num_bigint::BigInt;
use sha3::Sha3_256;

fn constant(
    transcript: &mut TranscriptInspector,
    named: bool,
    label: &str,
    value: i32
) -> TaggedValue {
    if named {
        transcript.add_constant(label, Value::int(value)).unwrap()
    } else {
        transcript.track_constant(Value::int(value)).unwrap()
    }
}

#[test]
fn native_constants_keep_values_across_backend_mapping() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let transcript = TranscriptInspector::with_backend_and_mode((), mode);
        let first = transcript.track_constant(3u64).unwrap();
        let second = transcript.track_constant(5u64).unwrap();
        let transcript = transcript.map_backend(|backend| (backend, 7u8));
        let third = transcript.track_constant(7u64).unwrap();
        let sum = (&first + &second).unwrap();
        let product = (sum * third).unwrap();
        assert_eq!(product.into_value(), 56u64);
        assert_eq!(first.into_value(), 3u64);
        assert_eq!(second.into_value(), 5u64);
        assert_eq!(transcript.into_backend(), ((), 7u8));
    }
}

#[test]
fn constants_do_not_observe_values_or_replace_required_inputs() {
    let order = BigInt::from(97);
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let transcript = TranscriptInspector::with_mode(b"constant-inputs", mode);
        let before = transcript.transcript_bytes().to_vec();
        for value in [0, 1, 7, 7, -2] {
            assert_eq!(transcript.track_constant(Value::int(value)).unwrap().value(), &Value::int(value));
        }
        assert_eq!(transcript.transcript_bytes(), before);
    }

    let mut missing_message = TranscriptInspector::new(b"missing-message");
    missing_message.add_generator("g", Value::int(2)).unwrap();
    missing_message.track_constant(Value::int(3)).unwrap();
    assert_eq!(
        missing_message.record_challenge::<Sha3_256>("e", &["g"], &order).unwrap_err(),
        TranscriptError::PlaintextNotInFirstChallenge
    );

    let mut missing_generator = TranscriptInspector::new(b"missing-generator");
    missing_generator.add_message("m", Value::int(3)).unwrap();
    missing_generator.track_constant(Value::int(2)).unwrap();
    assert_eq!(
        missing_generator.record_challenge::<Sha3_256>("e", &["m"], &order).unwrap_err(),
        TranscriptError::GeneratorNotInFirstChallenge
    );

    let mut transcript = TranscriptInspector::new(b"missing-commitment");
    transcript.add_generator("g", Value::int(2)).unwrap();
    transcript.add_message("m", Value::int(3)).unwrap();
    transcript.track_constant(Value::int(9)).unwrap();
    assert_eq!(
        transcript.record_challenge::<Sha3_256>("e", &["g", "m", "constant"], &order).unwrap_err(),
        TranscriptError::UnknownElementInChallenge("e".into(), "constant".into())
    );
    transcript.add_constant("constant", Value::int(9)).unwrap();
    transcript.add_commitment("c", Value::int(9)).unwrap();
    assert_eq!(
        transcript.record_challenge::<Sha3_256>("e", &["g", "m"], &order).unwrap_err(),
        TranscriptError::NotEveryProverMessagesIncluded
    );
    transcript.record_challenge::<Sha3_256>("e", &["g", "m", "c", "constant"], &order).unwrap();
}

fn run_rounds(mode: InspectionMode, named: bool) -> (Vec<u8>, Value, Value) {
    let mut transcript = TranscriptInspector::with_mode(b"constant-rounds", mode);
    transcript.add_generator("g", Value::int(2)).unwrap();
    let earlier = transcript.add_message("earlier", Value::int(3)).unwrap();
    transcript.record_challenge::<Sha3_256>("alpha", &["g", "earlier"], &BigInt::from(97)).unwrap();
    let later = transcript.add_message("later", Value::int(5)).unwrap();
    let factor = constant(&mut transcript, named, "factor", 7);
    let scaled = (&earlier * &factor).unwrap();

    // a neutral constant must not erase the earlier operand's round or supply a challenge
    for result in [&scaled + &later, factor.mul_sum(&earlier, &later)] {
        if mode == InspectionMode::Full {
            assert!(matches!(result, Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))));
        } else {
            assert!(result.is_ok());
        }
    }

    let beta = transcript.record_challenge::<Sha3_256>(
        "beta", &["g", "earlier", "later"], &BigInt::from(97)
    ).unwrap();
    let beta_value = beta.value().clone();
    let covered = (beta * scaled).unwrap();
    let response = (covered + later).unwrap();
    let value = response.value().clone();
    transcript.add_response("response", response).unwrap();
    (transcript.transcript_bytes().to_vec(), beta_value, value)
}

#[test]
fn constants_preserve_round_checks_and_protocol_results() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        assert_eq!(run_rounds(mode, true), run_rounds(mode, false));
    }
    assert_eq!(run_rounds(InspectionMode::Full, false), run_rounds(InspectionMode::Disabled, false));
}

#[test]
fn constants_retain_transcript_and_lifetime_checks() {
    let left = TranscriptInspector::with_backend(());
    let right = TranscriptInspector::with_backend(());
    let a = left.track_constant(3u64).unwrap();
    let b = right.track_constant(5u64).unwrap();
    assert_eq!((&a + &b).unwrap_err(), TranscriptError::DifferentTranscripts);

    let c = left.track_constant(7u64).unwrap();
    drop(left);
    assert_eq!((&a * &c).unwrap_err(), TranscriptError::InspectionUnavailable);

    let disabled = TranscriptInspector::with_backend_and_mode((), InspectionMode::Disabled);
    let a = disabled.track_constant(3u64).unwrap();
    let b = disabled.track_constant(5u64).unwrap();
    drop(disabled);
    assert_eq!((a + b).unwrap().into_value(), 8u64);
}

#[test]
fn constant_creation_order_is_preserved_when_binding_commitments() {
    for named in [true, false] {
        let mut transcript = TranscriptInspector::new(b"constant-binding");
        let before = constant(&mut transcript, named, "before", 7);
        transcript.add_commitment("c", Value::int(7)).unwrap();
        let after = constant(&mut transcript, named, "after", 7);
        assert_eq!(
            transcript.bind_committed_response("c", after).unwrap_err(),
            TranscriptError::TypeError("A computed value must precede the commitment that binds it".into())
        );
        assert_eq!(transcript.bind_committed_response("c", before).unwrap().value(), &Value::int(7));
    }
}

#[test]
fn named_constants_keep_label_validation_in_both_modes() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let mut transcript = TranscriptInspector::with_mode(b"named-constants", mode);
        let before = transcript.transcript_bytes().to_vec();
        assert_eq!(
            transcript.add_constant("", Value::int(1)).unwrap_err(),
            TranscriptError::EmptyElementLabel
        );
        transcript.track_constant(Value::int(3)).unwrap();
        transcript.add_constant("factor", Value::int(3)).unwrap();
        assert_eq!(
            transcript.add_constant("factor", Value::int(5)).unwrap_err(),
            TranscriptError::DuplicateElementLabel("factor".into())
        );
        assert_eq!(transcript.transcript_bytes(), before);
    }
}
