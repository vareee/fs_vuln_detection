use std::cell::RefCell;
use std::ops::{Add, Mul};
use std::rc::Rc;

use fs_vuln_detection::{
    ChallengeSource, FSHash, InspectionMode, TaggedValue, TranscriptError,
    TranscriptInput, TranscriptInspector, Value, secp256k1_order
};
use k256::{ProjectivePoint, Scalar};
use num_bigint::BigInt;
use sha3::Sha3_256;

struct TestHash;

impl FSHash for TestHash {
    fn hash(_input: &[u8]) -> Vec<u8> {
        vec![7]
    }
}

fn two_rounds(mode: InspectionMode) -> (
    TranscriptInspector, TaggedValue, TaggedValue, TaggedValue, TaggedValue
) {
    let mut transcript = TranscriptInspector::with_mode(b"compound-operations", mode);
    transcript.add_generator("g", Value::int(2)).unwrap();
    let a = transcript.add_message("a", Value::int(3)).unwrap();
    let earlier = transcript.record_challenge::<TestHash>(
        "e0", &["g", "a"], &BigInt::from(97)
    ).unwrap();
    let b = transcript.add_message("b", Value::int(11)).unwrap();
    let challenge = transcript.record_challenge::<TestHash>(
        "e1", &["g", "a", "b"], &BigInt::from(97)
    ).unwrap();
    (transcript, a, b, earlier, challenge)
}

fn assert_suspicious<T>(result: Result<TaggedValue<T>, TranscriptError>) {
    assert!(matches!(
        result,
        Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))
    ));
}

#[test]
fn test_mul_sum() {
    let (transcript, a, b, _, challenge) = two_rounds(InspectionMode::Full);
    let before = transcript.transcript_bytes().to_vec();
    assert_suspicious(&a + &b);

    let borrowed = challenge.mul_sum(&a, &b).unwrap();
    let owned = challenge.mul_sum(a.clone(), b.clone()).unwrap();
    let mixed = challenge.mul_sum(&a, b.clone()).unwrap();
    let reversed = challenge.mul_sum(&b, &a).unwrap();
    // the expanded expression is algebraically equivalent to e * (a + b)
    let expanded = ((&challenge * &a).unwrap() + (&challenge * &b).unwrap()).unwrap();
    for result in [&borrowed, &owned, &mixed, &reversed, &expanded] {
        assert_eq!(result.as_bigint(), Some(&BigInt::from(98)));
    }
    assert_eq!(transcript.transcript_bytes(), before);
    assert_suspicious(&a + &b);
    assert_suspicious(a * b);
}

#[test]
fn test_operator_order() {
    let (transcript, a, b, _, challenge) = two_rounds(InspectionMode::Full);
    let before = transcript.transcript_bytes().to_vec();
    let a_alias = a.clone();
    let b_alias = b.clone();

    let first = ((&challenge * &a).unwrap() + &b).unwrap();
    let second = ((&challenge * &b).unwrap() + &a).unwrap();
    assert_eq!(first.as_bigint(), Some(&BigInt::from(32)));
    assert_eq!(second.as_bigint(), Some(&BigInt::from(80)));
    assert_suspicious((&a * &b).and_then(|product| product + &challenge));
    assert_suspicious(&a + &b);

    challenge.mul_sum(&a, &b).unwrap();
    assert_suspicious(a_alias + b_alias);
    assert_suspicious(a * b);
    assert_eq!(transcript.transcript_bytes(), before);
}

#[test]
fn test_missing_challenge() {
    let (mut transcript, a, b, earlier, challenge) = two_rounds(InspectionMode::Full);
    let zero = transcript.add_constant("zero", Value::int(0)).unwrap();
    let equal_constant = transcript.add_constant("equal", challenge.value().clone()).unwrap();
    let equal_message = transcript.add_message("equal_message", challenge.value().clone()).unwrap();
    let before = transcript.transcript_bytes().to_vec();

    assert_suspicious(earlier.mul_sum(&a, &b));
    assert_suspicious(equal_constant.mul_sum(&a, &b));
    assert_suspicious(equal_message.mul_sum(&a, &b));
    // a neutral operand must not hide the unsafe pair among the other operands
    assert_suspicious(zero.mul_sum(&a, &b));
    assert_eq!(transcript.transcript_bytes(), before);
}

#[test]
fn test_foreign_operand() {
    let (transcript, a, b, _, challenge) = two_rounds(InspectionMode::Full);
    let mut other = TranscriptInspector::new(b"other-compound-transcript");
    let foreign = other.add_constant("value", Value::int(7)).unwrap();
    let before = transcript.transcript_bytes().to_vec();

    for result in [
        foreign.mul_sum(&a, &b),
        challenge.mul_sum(&foreign, &b),
        challenge.mul_sum(&a, &foreign)
    ] {
        assert_eq!(result.unwrap_err(), TranscriptError::DifferentTranscripts);
    }
    assert_eq!(transcript.transcript_bytes(), before);
}

#[test]
fn test_result_dependencies() {
    let (mut transcript, a, b, _, challenge) = two_rounds(InspectionMode::Full);
    let result = challenge.mul_sum(&a, &b).unwrap();
    let alias = transcript.add_response("response", result.clone()).unwrap();
    let later = transcript.add_message("later", Value::int(13)).unwrap();
    assert_suspicious(&result + &later);
    assert_suspicious(&alias + &later);
    assert_suspicious(&a + &b);

    let next = transcript.record_challenge::<TestHash>(
        "next", &["g", "a", "b", "response", "later"], &BigInt::from(97)
    ).unwrap();
    let updated = ((&next * &result).unwrap() + &later).unwrap();
    assert_eq!(updated.as_bigint(), Some(&BigInt::from(699)));
    assert_suspicious(alias + later);
}

#[test]
fn test_modes() {
    fn run(mode: InspectionMode) -> (Vec<Value>, Vec<u8>) {
        let (mut transcript, a, b, _, challenge) = two_rounds(mode);
        let before = transcript.transcript_bytes().to_vec();
        let sum = challenge.mul_sum(&a, &b).unwrap();
        assert_eq!(transcript.transcript_bytes(), before);
        let values = vec![sum.value().clone()];
        transcript.add_response("sum", sum).unwrap();
        let next = transcript.record_challenge::<Sha3_256>(
            "next", &["g", "a", "b", "sum"], &secp256k1_order()
        ).unwrap();
        let mut values = values;
        values.push(next.into_value());
        (values, transcript.transcript_bytes().to_vec())
    }

    assert_eq!(run(InspectionMode::Full), run(InspectionMode::Disabled));
}

#[test]
fn test_points() {
    let mut transcript = TranscriptInspector::new(b"compound-points");
    let g = ProjectivePoint::GENERATOR;
    transcript.add_generator("g", g).unwrap();
    let a = transcript.add_message("a", g * Scalar::from(2u64)).unwrap();
    transcript.record_challenge::<TestHash>("e0", &["g", "a"], &secp256k1_order()).unwrap();
    let b = transcript.add_message("b", g * Scalar::from(3u64)).unwrap();
    let challenge = transcript.record_challenge::<TestHash>(
        "e1", &["g", "a", "b"], &secp256k1_order()
    ).unwrap();

    assert_suspicious(&a + &b);
    assert_eq!(challenge.mul_sum(&a, &b).unwrap().as_point(), Some(&(g * Scalar::from(35u64))));
}

#[test]
fn test_invalid_types() {
    let mut transcript = TranscriptInspector::new(b"compound-types");
    let integer = transcript.add_constant("integer", Value::int(3)).unwrap();
    let point = transcript.add_constant("point", ProjectivePoint::GENERATOR).unwrap();
    let before = transcript.transcript_bytes().to_vec();

    for result in [
        integer.mul_sum(&integer, &point),
        point.mul_sum(&point, &point)
    ] {
        assert!(matches!(result, Err(TranscriptError::TypeError(_))));
    }
    assert_eq!(integer.mul_sum(&integer, &integer).unwrap().as_bigint(), Some(&BigInt::from(18)));
    assert_eq!(transcript.transcript_bytes(), before);
}

#[test]
fn test_expired_context() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let (transcript, a, b, _, challenge) = two_rounds(mode);
        drop(transcript);
        let sum = challenge.mul_sum(&a, &b);
        match mode {
            InspectionMode::Full => {
                assert_eq!(sum.unwrap_err(), TranscriptError::InspectionUnavailable);
            }
            InspectionMode::Disabled => {
                assert_eq!(sum.unwrap().as_bigint(), Some(&BigInt::from(98)));
            }
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct Fp(u8);

impl Add for Fp {
    type Output = Self;

    fn add(self, other: Self) -> Self {
        Self((self.0 + other.0) % 17)
    }
}

impl Mul for Fp {
    type Output = Self;

    fn mul(self, other: Self) -> Self {
        Self(((u16::from(self.0) * u16::from(other.0)) % 17) as u8)
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct Extension(Fp, Fp);

impl Mul<Fp> for Extension {
    type Output = Self;

    fn mul(self, other: Fp) -> Self {
        Self(self.0 * other, self.1 * other)
    }
}

#[derive(Default, Debug, Clone, PartialEq, Eq)]
struct NativeTranscript {
    events: Vec<String>
}

// the fixture records native calls without implementing a cryptographic transcript
impl<T> TranscriptInput<T> for NativeTranscript {
    type Value = T;

    fn into_value(value: T) -> T {
        value
    }

    fn observe(&mut self, label: &str, _value: &T) {
        self.events.push(format!("observe/{label}"));
    }
}

impl ChallengeSource<Extension> for NativeTranscript {
    type Parameters = ();

    fn sample(&mut self, label: &str, _parameters: &()) -> Extension {
        self.events.push(format!("sample/{label}"));
        Extension(Fp(7), Fp(2))
    }
}

#[test]
fn test_native_types() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let mut transcript = TranscriptInspector::with_backend_and_mode(NativeTranscript::default(), mode);
        transcript.add_generator("g", Fp(2)).unwrap();
        let a = transcript.add_message("a", Fp(3)).unwrap();
        transcript.sample_challenge::<Extension>("e0", &["g", "a"], &()).unwrap();
        let b = transcript.add_message("b", Fp(11)).unwrap();
        let challenge = transcript.sample_challenge::<Extension>("e1", &["g", "a", "b"], &()).unwrap();
        let before = transcript.backend().clone();

        let sum = challenge.mul_sum(&a, &b).unwrap();
        assert_eq!(sum.value(), &(*challenge.value() * (*a.value() + *b.value())));
        assert_eq!(transcript.backend(), &before);
    }
}

#[test]
fn test_native_mul_sum_rounding() {
    let mut transcript = TranscriptInspector::with_backend(NativeTranscript::default());
    let multiplier = transcript.add_constant("multiplier", 1.0e16f64).unwrap();
    let a = transcript.add_constant("a", 1.0f64 + f64::EPSILON).unwrap();
    let b = transcript.add_constant("b", -1.0f64).unwrap();
    let sum = *a.value() + *b.value();
    let expected = *multiplier.value() * sum;
    let expanded = *multiplier.value() * *a.value() + *multiplier.value() * *b.value();

    assert_ne!(expected, expanded);
    assert_eq!(*multiplier.mul_sum(&a, &b).unwrap().value(), expected);
}

#[derive(Debug, Clone)]
struct Counted {
    value: i32,
    calls: Rc<RefCell<Vec<&'static str>>>
}

impl Add for Counted {
    type Output = Self;

    fn add(self, other: Self) -> Self {
        self.calls.borrow_mut().push("add");
        Self { value: self.value + other.value, calls: self.calls }
    }
}

impl Mul for Counted {
    type Output = Self;

    fn mul(self, other: Self) -> Self {
        self.calls.borrow_mut().push("mul");
        Self { value: self.value * other.value, calls: self.calls }
    }
}

#[test]
fn test_native_execution_order() {
    let calls = Rc::new(RefCell::new(Vec::new()));
    let make = |value| Counted { value, calls: Rc::clone(&calls) };
    let mut transcript = TranscriptInspector::with_backend(NativeTranscript::default());
    transcript.add_generator("g", Fp(2)).unwrap();
    let a = transcript.add_message("a", make(3)).unwrap();
    transcript.sample_challenge::<Extension>("e0", &["g", "a"], &()).unwrap();
    let b = transcript.add_message("b", make(11)).unwrap();
    let zero = transcript.add_constant("zero", make(0)).unwrap();

    assert_suspicious(zero.mul_sum(&a, &b));
    assert!(calls.borrow().is_empty());
    let challenge = transcript.sample_challenge::<Extension>("e1", &["g", "a", "b"], &()).unwrap();
    let challenge = challenge.map(|value| make(i32::from(value.0.0))).unwrap();

    assert_eq!(challenge.mul_sum(&a, &b).unwrap().value().value, 98);
    assert_eq!(calls.borrow().as_slice(), &["add", "mul"]);
}
