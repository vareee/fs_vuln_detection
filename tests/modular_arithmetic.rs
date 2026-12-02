use fs_vuln_detection::{FSHash, InspectionMode, TranscriptError, TranscriptInspector, Value};
use num_bigint::BigInt;
use sha3::Sha3_256;

struct TestHash;

impl FSHash for TestHash {
    fn hash(_input: &[u8]) -> Vec<u8> {
        vec![7]
    }
}

#[test]
fn test_negative_modpow() {
    // exact small vectors are independent of the modular-exponentiation implementation
    let cases = [(3, -1, 11, 4), (3, -2, 11, 5), (-3, -1, 11, 7),
        (-3, -3, 11, 2), (10, -1, 17, 12), (2, -3, 5, 2)];
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let mut transcript = TranscriptInspector::with_mode(b"negative-modpow", mode)
            .require_generator(false);
        let mut control = TranscriptInspector::with_mode(b"negative-modpow", mode)
            .require_generator(false);
        transcript.add_message("m", Value::int(7)).unwrap();
        control.add_message("m", Value::int(7)).unwrap();
        let before = transcript.transcript_bytes().to_vec();

        for (base, exponent, modulus, expected) in cases {
            let base = transcript.track_constant(Value::int(base)).unwrap();
            let result = base.modpow(&BigInt::from(exponent), &BigInt::from(modulus)).unwrap();
            assert_eq!(result.as_bigint(), Some(&BigInt::from(expected)));
        }
        for (base, modulus) in [(6, 9), (0, 11), (3, 0)] {
            let base = transcript.track_constant(Value::int(base)).unwrap();
            assert!(matches!(base.modpow(&BigInt::from(-1), &BigInt::from(modulus)),
                Err(TranscriptError::TypeError(_))));
        }
        assert_eq!(transcript.transcript_bytes(), before);
        let challenge = transcript.record_challenge::<Sha3_256>("e", &["m"], &BigInt::from(97)).unwrap();
        let expected = control.record_challenge::<Sha3_256>("e", &["m"], &BigInt::from(97)).unwrap();
        assert_eq!(challenge.as_bigint(), expected.as_bigint());
        assert_eq!(transcript.transcript_bytes(), control.transcript_bytes());
    }
}

#[test]
fn test_negative_modpow_origin() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let mut transcript = TranscriptInspector::with_mode(b"negative-modpow-origin", mode)
            .require_generator(false);
        let earlier = transcript.add_message("m0", Value::int(3)).unwrap();
        let early_challenge = transcript.record_challenge::<TestHash>(
            "e0", &["m0"], &BigInt::from(97)
        ).unwrap();
        let later = transcript.add_message("m1", Value::int(5)).unwrap();
        // computing an inverse in a later round must not relabel the old base
        let inverse = earlier.modpow(&BigInt::from(-1), &BigInt::from(11)).unwrap();
        assert_eq!(inverse.as_bigint(), Some(&BigInt::from(4)));
        let stale = (&early_challenge * &inverse).unwrap();
        for result in [&inverse + &later, &stale + &later] {
            match mode {
                InspectionMode::Full => assert!(matches!(result,
                    Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _)))),
                InspectionMode::Disabled => assert!(result.is_ok())
            }
        }

        let next_challenge = transcript.record_challenge::<TestHash>(
            "e1", &["m0", "m1"], &BigInt::from(97)
        ).unwrap();
        let before = transcript.transcript_bytes().to_vec();
        let challenged = (&next_challenge * &earlier).unwrap();
        let covered_inverse = challenged.modpow(&BigInt::from(-1), &BigInt::from(11)).unwrap();
        assert_eq!(covered_inverse.as_bigint(), Some(&BigInt::from(10)));
        let result = (&covered_inverse + &later).unwrap();
        assert_eq!(result.as_bigint(), Some(&BigInt::from(15)));
        assert_eq!(transcript.transcript_bytes(), before);

        drop(transcript);
        let result = inverse.modpow(&BigInt::from(-1), &BigInt::from(11));
        match mode {
            InspectionMode::Full => assert!(matches!(result, Err(TranscriptError::InspectionUnavailable))),
            InspectionMode::Disabled => assert_eq!(result.unwrap().as_bigint(), Some(&BigInt::from(3)))
        }
    }
}
