use std::collections::HashSet;

use fs_vuln_detection::{
    FSHash, InspectionMode, ScalarTranscript, TranscriptInput, TranscriptInspector, Value,
    secp256k1_order
};
use k256::ProjectivePoint;
use num_bigint::{BigInt, Sign};
use sha3::Sha3_256;

fn base_field() -> BigInt {
    BigInt::parse_bytes(b"FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEFFFFFC2F", 16).unwrap()
}

fn encoded(values: &[Value]) -> Vec<u8> {
    let mut transcript = ScalarTranscript::new(b"integer-encoding");
    for value in values {
        <ScalarTranscript as TranscriptInput<Value>>::observe(&mut transcript, "value", value);
    }
    transcript.bytes().to_vec()
}

#[test]
fn test_integer_collision_pairs() {
    let p = base_field();
    let pairs = [
        (BigInt::from(0), p.clone()),
        (BigInt::from(1), &p + 1),
        (BigInt::from(-1), &p - 1),
        (-&p, BigInt::from(0)),
        (-&p - 1, BigInt::from(-1)),
        (BigInt::from(23), &p * 3 + 23)
    ];
    for (left, right) in pairs {
        assert_ne!(left, right);
        assert_ne!(encoded(&[Value::int(left)]), encoded(&[Value::int(right)]));
    }
}

#[test]
fn test_integer_boundaries() {
    let mut values: Vec<BigInt> = [-257, -256, -255, -129, -128, -127, -1, 0, 1, 127, 128, 129, 255, 256, 257]
        .into_iter().map(BigInt::from).collect();
    for bits in [255usize, 256, 257, 1024, 4096] {
        let boundary = BigInt::from(1) << bits;
        for offset in [-1i32, 0, 1] {
            let value = &boundary + offset;
            values.push(value.clone());
            values.push(-value);
        }
    }
    let mut seen = HashSet::new();
    for value in values {
        let bytes = encoded(&[Value::int(value.clone())]);
        assert!(seen.insert(bytes), "distinct integer shares an encoding: {value}");
    }
}

#[test]
fn test_integer_canonical_form() {
    for value in [BigInt::from(0), BigInt::from(1), BigInt::from(-1), base_field(), -base_field()] {
        let (sign, magnitude) = value.to_bytes_be();
        let mut padded = vec![0, 0, 0];
        padded.extend_from_slice(&magnitude);
        let reconstructed = BigInt::from_bytes_be(sign, &padded);
        assert_eq!(value, reconstructed);
        assert_eq!(encoded(&[Value::int(value)]), encoded(&[Value::int(reconstructed)]));
    }
    for sign in [Sign::Minus, Sign::NoSign, Sign::Plus] {
        let zero = BigInt::from_bytes_be(sign, &[0, 0]);
        assert_eq!(encoded(&[Value::int(zero)]), encoded(&[Value::int(0)]));
    }
}

#[test]
fn test_value_framing() {
    let cases = vec![
        vec![],
        vec![Value::int(0)],
        vec![Value::point(ProjectivePoint::IDENTITY)],
        vec![Value::point(ProjectivePoint::GENERATOR)],
        vec![Value::List(vec![])],
        vec![Value::List(vec![Value::int(0)])],
        vec![Value::List(vec![Value::List(vec![])])],
        vec![Value::int(1), Value::int(256)],
        vec![Value::int(257), Value::int(0)],
        vec![Value::List(vec![Value::int(1), Value::int(256)])],
        vec![Value::List(vec![Value::int(257), Value::int(0)])],
        vec![Value::List(vec![Value::int(1)]), Value::int(256)],
        vec![Value::int(1), Value::List(vec![Value::int(256)])],
        vec![Value::List(vec![Value::List(vec![Value::int(1)]), Value::int(256)])],
        vec![Value::List(vec![Value::int(1), Value::List(vec![Value::int(256)])])]
    ];
    let mut seen = HashSet::new();
    for values in cases {
        assert!(seen.insert(encoded(&values)), "distinct value sequence shares an encoding: {values:?}");
    }
    let p = base_field();
    assert_ne!(
        encoded(&[Value::List(vec![Value::int(0), Value::List(vec![Value::int(-1)])])]),
        encoded(&[Value::List(vec![Value::int(p.clone()), Value::List(vec![Value::int(p - 1)])])])
    );
}

fn inspected(
    value: Value,
    mode: InspectionMode,
    generator_label: &str,
    message_label: &str,
    challenge_labels: &[&str]
) -> (Vec<Value>, Vec<u8>) {
    let mut transcript = TranscriptInspector::with_mode(b"integer-encoding", mode);
    transcript.add_generator(generator_label, ProjectivePoint::GENERATOR).unwrap();
    transcript.add_message(message_label, value).unwrap();
    let order = BigInt::from(1) << 512usize;
    let challenges = transcript.record_challenges::<Sha3_256>(
        challenge_labels, &[generator_label, message_label], &order
    ).unwrap().into_iter().map(|value| value.into_value()).collect();
    (challenges, transcript.transcript_bytes().to_vec())
}

#[test]
fn test_modes_and_labels() {
    let large = (BigInt::from(1) << 1024usize) + 17;
    let value = Value::List(vec![
        Value::int(-base_field()), Value::int(0), Value::int(large),
        Value::point(ProjectivePoint::GENERATOR)
    ]);
    let expected = inspected(value.clone(), InspectionMode::Full, "g", "m", &["x", "y"]);
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        assert_eq!(
            inspected(value.clone(), mode, "generator", "message", &["alpha", "beta"]),
            expected
        );
    }
}

#[test]
fn test_distinct_inputs_affect_challenges() {
    let p = base_field();
    for (left, right) in [(BigInt::from(0), p.clone()), (BigInt::from(-1), p - 1)] {
        let (left_challenges, left_bytes) = inspected(Value::int(left), InspectionMode::Full, "g", "m", &["e"]);
        let (right_challenges, right_bytes) = inspected(Value::int(right), InspectionMode::Full, "g", "m", &["e"]);
        assert_ne!(left_bytes, right_bytes);
        assert_ne!(left_challenges, right_challenges);
    }
}

struct SmallHash;

impl FSHash for SmallHash {
    fn hash(_input: &[u8]) -> Vec<u8> {
        vec![9]
    }
}

struct LargeHash;

impl FSHash for LargeHash {
    fn hash(_input: &[u8]) -> Vec<u8> {
        (base_field() + BigInt::from(9)).to_bytes_be().1
    }
}

#[test]
fn test_challenge_encoding() {
    let mut small = TranscriptInspector::new(b"challenge-encoding");
    let mut large = TranscriptInspector::new(b"challenge-encoding");
    for transcript in [&mut small, &mut large] {
        transcript.add_generator("g", ProjectivePoint::GENERATOR).unwrap();
        transcript.add_message("m", Value::int(1)).unwrap();
    }
    let order = base_field() * 2;
    let small_value = small.record_challenge::<SmallHash>("e", &["g", "m"], &order).unwrap();
    let large_value = large.record_challenge::<LargeHash>("e", &["g", "m"], &order).unwrap();
    assert_eq!(small_value.as_bigint(), Some(&BigInt::from(9)));
    assert_eq!(large_value.as_bigint(), Some(&(base_field() + 9)));
    assert_ne!(small.transcript_bytes(), large.transcript_bytes());
}

#[test]
fn test_integer_wire_format() {
    let boundary = BigInt::from(1) << 256usize;
    let cases = [
        (BigInt::from(0), "010000000000000000000000000000000000000000000000000000000000000000"),
        (BigInt::from(1), "010000000000000000000000000000000000000000000000000000000000000001"),
        (base_field() - 1, "01fffffffffffffffffffffffffffffffffffffffffffffffffffffffefffffc2e"),
        (base_field(), "01fffffffffffffffffffffffffffffffffffffffffffffffffffffffefffffc2f"),
        (BigInt::from(1) << 255usize, "018000000000000000000000000000000000000000000000000000000000000000"),
        (&boundary - 1, "01ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff"),
        (boundary, "040000000000000021010000000000000000000000000000000000000000000000000000000000000000"),
        (BigInt::from(-1), "040000000000000001ff"),
        (BigInt::from(-128), "04000000000000000180"),
        (BigInt::from(-129), "040000000000000002ff7f")
    ];
    let prefix = encoded(&[]);
    for (value, expected) in cases {
        let bytes = encoded(&[Value::int(value)]);
        assert_eq!(hex::encode(&bytes[prefix.len()..]), expected);
    }
}

#[test]
fn test_scalar_compatibility() {
    let initial = hex::decode(concat!(
        "00000009636f6d7061742f7631",
        "010000000000000000000000000000000000000000000000000000000000000002",
        "010000000000000000000000000000000000000000000000000000000000000003"
    )).unwrap();
    let after = hex::decode(concat!(
        "00000009636f6d7061742f7631",
        "010000000000000000000000000000000000000000000000000000000000000002",
        "010000000000000000000000000000000000000000000000000000000000000003",
        "01958fa0867c9bbc575e0008637906d5dac06f4db9eb0d51950a4590731b92ac48",
        "01c2e732ea37a2e478d58877af8d14eab7a43680a917bd12ff79e4b2c3bcc8aa88"
    )).unwrap();
    let expected = [
        BigInt::parse_bytes(b"958fa0867c9bbc575e0008637906d5dac06f4db9eb0d51950a4590731b92ac48", 16).unwrap(),
        BigInt::parse_bytes(b"c2e732ea37a2e478d58877af8d14eab7a43680a917bd12ff79e4b2c3bcc8aa88", 16).unwrap()
    ];
    // this fixed vector was calculated independently from the previous byte format
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let mut transcript = TranscriptInspector::with_mode(b"compat/v1", mode);
        transcript.add_generator("g", Value::int(2)).unwrap();
        transcript.add_message("m", Value::int(3)).unwrap();
        assert_eq!(transcript.transcript_bytes(), initial);
        let challenges = transcript.record_challenges::<Sha3_256>(
            &["e", "f"], &["g", "m"], &secp256k1_order()
        ).unwrap();
        for (challenge, expected) in challenges.iter().zip(&expected) {
            assert_eq!(challenge.as_bigint(), Some(expected));
        }
        assert_eq!(transcript.transcript_bytes(), after);
    }
}
