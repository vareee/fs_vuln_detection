use std::cell::Cell;
use std::ops::{Add, Mul, Sub};
use std::rc::Rc;

use fs_vuln_detection::{
    ChallengeSource, InspectionMode, TaggedValue, TranscriptError, TranscriptInput,
    TranscriptInspector
};

// small native field fixtures exercise the generic API without modelling Plonky3
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct Fp(u8);

impl Add for Fp {
    type Output = Self;

    fn add(self, other: Self) -> Self {
        Self((self.0 + other.0) % 17)
    }
}

impl Sub for Fp {
    type Output = Self;

    fn sub(self, other: Self) -> Self {
        Self((self.0 + 17 - other.0) % 17)
    }
}

impl Mul for Fp {
    type Output = Self;

    fn mul(self, other: Self) -> Self {
        Self(((u16::from(self.0) * u16::from(other.0)) % 17) as u8)
    }
}

// the extension uses u^2 = 3 over F17
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
struct Extension(Fp, Fp);

impl Add for Extension {
    type Output = Self;

    fn add(self, other: Self) -> Self {
        Self(self.0 + other.0, self.1 + other.1)
    }
}

impl Sub for Extension {
    type Output = Self;

    fn sub(self, other: Self) -> Self {
        Self(self.0 - other.0, self.1 - other.1)
    }
}

impl Mul for Extension {
    type Output = Self;

    fn mul(self, other: Self) -> Self {
        Self(
            self.0 * other.0 + Fp(3) * self.1 * other.1,
            self.0 * other.1 + self.1 * other.0
        )
    }
}

impl Mul<Fp> for Extension {
    type Output = Self;

    fn mul(self, other: Fp) -> Self {
        Self(self.0 * other, self.1 * other)
    }
}

#[derive(Debug, PartialEq, Eq)]
struct Commitment(Box<[u8]>);

trait WireValue {
    fn encode(&self) -> Vec<u8>;
}

impl WireValue for Fp {
    fn encode(&self) -> Vec<u8> {
        vec![1, self.0]
    }
}

impl WireValue for Extension {
    fn encode(&self) -> Vec<u8> {
        vec![2, self.0.0, self.1.0]
    }
}

impl WireValue for Commitment {
    fn encode(&self) -> Vec<u8> {
        let mut bytes = vec![3];
        bytes.extend_from_slice(&self.0);
        bytes
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
enum Event {
    Observe(String, Vec<u8>),
    SampleExtension(String),
    SampleBits(String, u8)
}

// this deterministic fixture is not a cryptographic challenger
#[derive(Debug, Clone, PartialEq, Eq)]
struct NativeTranscript {
    state: u64,
    events: Vec<Event>
}

impl NativeTranscript {
    fn new(domain: &[u8]) -> Self {
        let mut transcript = Self { state: 1, events: Vec::new() };
        transcript.mix(domain);
        transcript
    }

    fn mix(&mut self, bytes: &[u8]) {
        for byte in bytes {
            self.state = self.state.wrapping_mul(257).wrapping_add(u64::from(*byte));
        }
    }

    fn draw(&mut self) -> u64 {
        self.state = self.state.wrapping_mul(6364136223846793005).wrapping_add(1);
        self.state
    }
}

impl<T: WireValue> TranscriptInput<T> for NativeTranscript {
    type Value = T;

    fn into_value(value: T) -> T {
        value
    }

    fn observe(&mut self, label: &str, value: &T) {
        let bytes = value.encode();
        self.mix(label.as_bytes());
        self.mix(&bytes);
        self.events.push(Event::Observe(label.to_string(), bytes));
    }
}

impl ChallengeSource<Extension> for NativeTranscript {
    type Parameters = ();

    fn sample(&mut self, label: &str, _parameters: &()) -> Extension {
        self.mix(label.as_bytes());
        let value = Extension(Fp((self.draw() % 17) as u8), Fp((self.draw() % 17) as u8));
        self.events.push(Event::SampleExtension(label.to_string()));
        value
    }
}

impl ChallengeSource<u32> for NativeTranscript {
    type Parameters = u8;

    fn sample(&mut self, label: &str, bits: &u8) -> u32 {
        assert!(*bits < 32);
        self.mix(label.as_bytes());
        let value = (self.draw() as u32) & ((1 << bits) - 1);
        self.events.push(Event::SampleBits(label.to_string(), *bits));
        value
    }
}

fn prepared(mode: InspectionMode) -> (TranscriptInspector<NativeTranscript>, TaggedValue<Fp>) {
    let mut transcript = TranscriptInspector::with_backend_and_mode(
        NativeTranscript::new(b"native-fixture/v1"),
        mode
    );
    transcript.add_generator("g", Fp(2)).unwrap();
    let message = transcript.add_message("m0", Fp(3)).unwrap();
    (transcript, message)
}

fn assert_suspicious<T>(result: Result<TaggedValue<T>, TranscriptError>) {
    assert!(matches!(
        result,
        Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))
    ));
}

#[test]
fn local_inputs_preserve_native_values_and_execution() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let (mut transcript, _) = prepared(mode);
        let before = transcript.backend().clone();
        let first = transcript.track_local_value(Fp(3)).unwrap();
        let second = transcript.track_local_value(Fp(5)).unwrap();
        let product = (first * second).unwrap();
        assert_eq!(product.value(), &Fp(15));
        assert_eq!(transcript.backend(), &before);

        transcript.add_commitment("c", Commitment(vec![1].into_boxed_slice())).unwrap();
        let before = transcript.backend().clone();
        let bound = transcript.bind_committed_response("c", product).unwrap();
        assert_eq!(bound.value(), &Fp(15));
        assert_eq!(transcript.backend(), &before);
        let alpha = transcript.sample_challenge::<Extension>("alpha", &["g", "m0", "c"], &()).unwrap();
        let mut direct = before;
        let expected: Extension = direct.sample("alpha", &());
        assert_eq!(alpha.value(), &expected);
        assert_eq!(transcript.backend(), &direct);
    }
}

#[test]
fn local_inputs_do_not_replace_required_transcript_messages() {
    let mut transcript = TranscriptInspector::with_backend(NativeTranscript::new(b"local-inputs"));
    let _local = transcript.track_local_value(Fp(3)).unwrap();
    transcript.add_generator("g", Fp(2)).unwrap();
    let before = transcript.backend().clone();
    assert!(matches!(
        transcript.sample_challenge::<Extension>("alpha", &["g"], &()),
        Err(TranscriptError::PlaintextNotInFirstChallenge)
    ));
    assert_eq!(transcript.backend(), &before);

    transcript.add_message("m", Fp(3)).unwrap();
    transcript.add_commitment("c", Commitment(vec![1].into_boxed_slice())).unwrap();
    let before = transcript.backend().clone();
    assert!(matches!(
        transcript.sample_challenge::<Extension>("alpha", &["g", "m"], &()),
        Err(TranscriptError::NotEveryProverMessagesIncluded)
    ));
    assert_eq!(transcript.backend(), &before);
    assert!(transcript.sample_challenge::<Extension>("alpha", &["g", "m", "c"], &()).is_ok());
}

#[test]
fn committed_values_do_not_change_native_execution() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let (mut transcript, _) = prepared(mode);
        transcript.add_commitment("c0", Commitment(vec![1].into_boxed_slice())).unwrap();
        let before = transcript.backend().clone();
        let first = transcript.bind_committed_value("c0", Extension(Fp(3), Fp(4))).unwrap();
        let second = transcript.bind_committed_value("c0", Extension(Fp(5), Fp(6))).unwrap();
        let sum = (first + second).unwrap();
        assert_eq!(sum.value(), &Extension(Fp(8), Fp(10)));
        assert_eq!(transcript.backend(), &before);

        let alpha = transcript.sample_challenge::<Extension>("alpha", &["g", "m0", "c0"], &()).unwrap();
        let mut direct = before;
        let expected: Extension = direct.sample("alpha", &());
        assert_eq!(alpha.value(), &expected);
        assert_eq!(transcript.backend(), &direct);

        let product = (sum * alpha).unwrap();
        let product_value = *product.value();
        transcript.add_commitment("c1", Commitment(vec![2].into_boxed_slice())).unwrap();
        let before = transcript.backend().clone();
        let rebound = transcript.bind_committed_response("c1", product).unwrap();
        assert_eq!(rebound.value(), &product_value);
        assert_eq!(transcript.backend(), &before);

        let beta = transcript.sample_challenge::<Extension>("beta", &["g", "m0", "c0", "c1"], &()).unwrap();
        let mut direct = before;
        let expected: Extension = direct.sample("beta", &());
        assert_eq!(beta.value(), &expected);
        assert_eq!(transcript.backend(), &direct);
    }
}

#[test]
fn committed_rounds_are_checked_before_arithmetic() {
    let (mut transcript, _) = prepared(InspectionMode::Full);
    transcript.add_commitment("c0", Commitment(vec![1].into_boxed_slice())).unwrap();
    let earlier = transcript.bind_committed_value("c0", Extension(Fp(3), Fp(4))).unwrap();
    let alpha = transcript.sample_challenge::<Extension>("alpha", &["g", "m0", "c0"], &()).unwrap();
    transcript.add_commitment("c1", Commitment(vec![2].into_boxed_slice())).unwrap();
    let later = transcript.bind_committed_value("c1", Extension(Fp(5), Fp(6))).unwrap();
    let computed = Cell::new(false);
    assert_suspicious(earlier.zip_map(&later, |left, right| {
        computed.set(true);
        *left + *right
    }));
    assert!(!computed.get());
    assert_suspicious((alpha * &earlier).unwrap() + &later);

    let beta = transcript.sample_challenge::<Extension>("beta", &["g", "m0", "c0", "c1"], &()).unwrap();
    let expected = *beta.value() * *earlier.value() + *later.value();
    let mixed = ((beta * earlier).unwrap() + later).unwrap();
    assert_eq!(mixed.value(), &expected);
}

#[test]
fn committed_binding_rejects_unregistered_and_wrong_category_labels() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let (mut transcript, _) = prepared(mode);
        transcript.add_commitment("c0", Commitment(vec![1].into_boxed_slice())).unwrap();
        let alpha = transcript.sample_challenge::<Extension>("alpha", &["g", "m0", "c0"], &()).unwrap();
        let before = transcript.backend().clone();
        assert!(matches!(
            transcript.bind_committed_value("missing", Fp(3)),
            Err(TranscriptError::UnknownElement(label)) if label == "missing"
        ));
        for label in ["g", "m0", "alpha"] {
            assert!(matches!(
                transcript.bind_committed_value(label, Fp(3)),
                Err(TranscriptError::TypeError(_))
            ));
        }
        assert!(matches!(
            transcript.bind_committed_response("m0", alpha),
            Err(TranscriptError::TypeError(_))
        ));
        assert_eq!(transcript.backend(), &before);
        assert!(transcript.bind_committed_value("c0", Fp(3)).is_ok());
    }
}

#[test]
fn committed_binding_rejects_foreign_computed_values() {
    let (mut transcript, _) = prepared(InspectionMode::Full);
    transcript.add_commitment("c0", Commitment(vec![1].into_boxed_slice())).unwrap();
    let before = transcript.backend().clone();
    let foreign = {
        let (other, message) = prepared(InspectionMode::Full);
        drop(other);
        message
    };
    assert!(matches!(
        transcript.bind_committed_response("c0", foreign),
        Err(TranscriptError::DifferentTranscripts)
    ));
    let (disabled, untracked) = prepared(InspectionMode::Disabled);
    assert!(matches!(
        transcript.bind_committed_response("c0", untracked),
        Err(TranscriptError::DifferentTranscripts)
    ));
    drop(disabled);
    assert_eq!(transcript.backend(), &before);
}

#[test]
fn committed_binding_rejects_retroactive_computed_values() {
    let (mut transcript, message) = prepared(InspectionMode::Full);
    transcript.add_commitment("c0", Commitment(vec![1].into_boxed_slice())).unwrap();
    let later_computation = message.map(|value| *value + Fp(1)).unwrap();
    let before = transcript.backend().clone();
    assert!(matches!(
        transcript.bind_committed_response("c0", later_computation),
        Err(TranscriptError::TypeError(_))
    ));
    assert_eq!(transcript.backend(), &before);

    let alpha = transcript.sample_challenge::<Extension>("alpha", &["g", "m0", "c0"], &()).unwrap();
    let later_computation = (alpha * message).unwrap();
    let before = transcript.backend().clone();
    assert!(matches!(
        transcript.bind_committed_response("c0", later_computation),
        Err(TranscriptError::TypeError(_))
    ));
    assert_eq!(transcript.backend(), &before);
}

#[test]
fn native_transcript_matches_direct_execution_in_both_modes() {
    let mut direct = NativeTranscript::new(b"native-fixture/v1");
    direct.observe("g", &Fp(2));
    direct.observe("m0", &Fp(3));
    direct.observe("commitment", &Commitment(vec![9, 8, 7].into_boxed_slice()));
    let alpha: Extension = direct.sample("alpha", &());
    let beta: Extension = direct.sample("beta", &());
    let response = (alpha + beta) * Fp(3);
    direct.observe("response", &response);
    let query: u32 = direct.sample("query", &7);

    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let (mut transcript, message) = prepared(mode);
        transcript.add_constant("constant", Fp(4)).unwrap();
        let commitment = transcript.add_commitment(
            "commitment",
            Commitment(vec![9, 8, 7].into_boxed_slice())
        ).unwrap();
        assert_eq!(commitment.value().0.as_ref(), &[9, 8, 7]);

        let mut challenges = transcript.sample_challenges::<Extension>(
            &["alpha", "beta"],
            &["g", "m0", "commitment"],
            &()
        ).unwrap().into_iter();
        let actual_alpha = challenges.next().unwrap();
        let actual_beta = challenges.next().unwrap();
        assert_eq!(actual_alpha.value(), &alpha);
        assert_eq!(actual_beta.value(), &beta);
        let actual_response = ((actual_alpha + actual_beta).unwrap() * message).unwrap();
        assert_eq!(actual_response.value(), &response);
        transcript.add_response("response", actual_response).unwrap();

        let actual_query = transcript.sample_challenge::<u32>(
            "query",
            &["g", "m0", "commitment", "response"],
            &7
        ).unwrap();
        assert_eq!(actual_query.value(), &query);
        assert_eq!(transcript.backend(), &direct);
        assert_eq!(transcript.into_backend(), direct);
    }
}

#[test]
fn native_first_challenge_keeps_existing_requirements() {
    let mut without_message = TranscriptInspector::with_backend(NativeTranscript::new(b"missing-message"));
    without_message.add_generator("g", Fp(2)).unwrap();
    let before = without_message.backend().clone();
    assert!(matches!(
        without_message.sample_challenge::<Extension>("e", &["g"], &()),
        Err(TranscriptError::PlaintextNotInFirstChallenge)
    ));
    assert_eq!(without_message.backend(), &before);

    let mut without_generator = TranscriptInspector::with_backend(NativeTranscript::new(b"missing-generator"));
    without_generator.add_message("m", Fp(3)).unwrap();
    let before = without_generator.backend().clone();
    assert!(matches!(
        without_generator.sample_challenge::<Extension>("e", &["m"], &()),
        Err(TranscriptError::GeneratorNotInFirstChallenge)
    ));
    assert_eq!(without_generator.backend(), &before);
}

#[test]
fn native_generator_requirement_rejects_before_sampling() {
    for requirement in [None, Some(true)] {
        let transcript = TranscriptInspector::with_backend(NativeTranscript::new(b"required-generator"));
        let mut transcript = match requirement {
            Some(required) => transcript.require_generator(required),
            None => transcript,
        };
        transcript.add_message("m", Fp(3)).unwrap();
        let before = transcript.backend().clone();

        assert!(matches!(
            transcript.sample_challenges::<Extension>(&["alpha", "beta"], &["m"], &()),
            Err(TranscriptError::GeneratorNotInFirstChallenge)
        ));
        assert_eq!(transcript.backend(), &before);

        // a rejected batch leaves the same challenge labels available
        transcript.add_generator("g", Fp(2)).unwrap();
        let actual = transcript.sample_challenges::<Extension>(
            &["alpha", "beta"], &["m", "g"], &()
        ).unwrap();
        let mut direct = before;
        direct.observe("g", &Fp(2));
        let alpha: Extension = direct.sample("alpha", &());
        let beta: Extension = direct.sample("beta", &());
        assert_eq!(actual[0].value(), &alpha);
        assert_eq!(actual[1].value(), &beta);
        assert_eq!(transcript.backend(), &direct);
    }
}

#[test]
fn optional_native_generator_preserves_direct_execution() {
    let mut direct = NativeTranscript::new(b"optional-generator");
    direct.observe("m", &Fp(3));
    direct.observe("commitment", &Commitment(vec![9, 8, 7].into_boxed_slice()));
    let alpha: Extension = direct.sample("alpha", &());
    let beta: Extension = direct.sample("beta", &());
    let response = (alpha + beta) * Fp(3);
    direct.observe("response", &response);
    let query: u32 = direct.sample("query", &7);

    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let mut transcript = TranscriptInspector::with_backend_and_mode(
            NativeTranscript::new(b"optional-generator"), mode
        ).require_generator(false);
        let message = transcript.add_message("m", Fp(3)).unwrap();
        transcript.add_commitment(
            "commitment", Commitment(vec![9, 8, 7].into_boxed_slice())
        ).unwrap();
        let mut challenges = transcript.sample_challenges::<Extension>(
            &["alpha", "beta"], &["m", "commitment"], &()
        ).unwrap().into_iter();
        let actual_alpha = challenges.next().unwrap();
        let actual_beta = challenges.next().unwrap();
        assert_eq!(actual_alpha.value(), &alpha);
        assert_eq!(actual_beta.value(), &beta);

        let actual_response = ((actual_alpha + actual_beta).unwrap() * message).unwrap();
        assert_eq!(actual_response.value(), &response);
        transcript.add_response("response", actual_response).unwrap();
        let actual_query = transcript.sample_challenge::<u32>(
            "query", &["m", "commitment", "response"], &7
        ).unwrap();
        assert_eq!(actual_query.value(), &query);
        assert_eq!(transcript.backend(), &direct);
    }
}

#[test]
fn optional_native_generator_keeps_input_validation() {
    let mut transcript = TranscriptInspector::with_backend(NativeTranscript::new(b"optional-inputs"))
        .require_generator(false);
    transcript.add_commitment("commitment", Commitment(vec![1].into_boxed_slice())).unwrap();
    let before = transcript.backend().clone();
    assert!(matches!(
        transcript.sample_challenge::<Extension>("e", &["commitment"], &()),
        Err(TranscriptError::PlaintextNotInFirstChallenge)
    ));
    assert_eq!(transcript.backend(), &before);

    transcript.add_message("m", Fp(3)).unwrap();
    let before = transcript.backend().clone();
    assert!(matches!(
        transcript.sample_challenge::<Extension>("e", &["m"], &()),
        Err(TranscriptError::NotEveryProverMessagesIncluded)
    ));
    assert!(matches!(
        transcript.sample_challenge::<Extension>("e", &["m", "commitment", "m"], &()),
        Err(TranscriptError::DuplicateElementsInChallenge)
    ));
    assert!(matches!(
        transcript.sample_challenge::<Extension>("e", &["m", "commitment", "unknown"], &()),
        Err(TranscriptError::UnknownElementInChallenge(_, _))
    ));
    assert_eq!(transcript.backend(), &before);

    let actual = transcript.sample_challenge::<Extension>("e", &["m", "commitment"], &()).unwrap();
    let mut direct = before;
    let expected: Extension = direct.sample("e", &());
    assert_eq!(actual.value(), &expected);
    assert_eq!(transcript.backend(), &direct);
}

#[test]
fn optional_native_generator_keeps_provenance_checks() {
    let mut transcript = TranscriptInspector::with_backend(NativeTranscript::new(b"optional-provenance"))
        .require_generator(false);
    let earlier = transcript.add_message("early", Extension(Fp(3), Fp(4))).unwrap();
    let alpha = transcript.sample_challenge::<Extension>("alpha", &["early"], &()).unwrap();
    let later = transcript.add_message("late", Extension(Fp(5), Fp(6))).unwrap();

    assert_suspicious(&earlier + &later);
    let stale = (alpha * &earlier).unwrap();
    assert_suspicious(stale + &later);

    let beta = transcript.sample_challenge::<Extension>("beta", &["early", "late"], &()).unwrap();
    let bound = (beta * earlier).unwrap();
    assert!((bound + &later).is_ok());

    let mut foreign = TranscriptInspector::with_backend(NativeTranscript::new(b"optional-provenance"))
        .require_generator(false);
    let foreign_value = foreign.add_message("late", Extension(Fp(5), Fp(6))).unwrap();
    assert!(matches!(&later + foreign_value, Err(TranscriptError::DifferentTranscripts)));
}

#[test]
fn mapped_backend_preserves_history_and_native_state() {
    let mut transcript = TranscriptInspector::with_backend(
        NativeTranscript::new(b"mapped-backend")
    ).require_generator(false);
    let early = transcript.add_message("early", Extension(Fp(3), Fp(4))).unwrap();
    let alpha = transcript.sample_challenge::<Extension>("alpha", &["early"], &()).unwrap();
    let mut direct = transcript.backend().clone();

    let mut native = None;
    let parked = transcript.map_backend(|backend| native = Some(backend));
    // parked metadata owns the same journal even though no backend is attached
    let bound = (alpha * &early).unwrap();
    assert_eq!(parked.mode(), InspectionMode::Full);
    let mut transcript = parked.map_backend(|()| native.take().unwrap());
    let late = transcript.add_message("late", Extension(Fp(5), Fp(6))).unwrap();
    direct.observe("late", &Extension(Fp(5), Fp(6)));
    assert_suspicious(&early + &late);
    assert_suspicious(bound + &late);

    let before = transcript.backend().clone();
    assert_eq!(
        transcript.add_message("early", Fp(9)).unwrap_err(),
        TranscriptError::DuplicateElementLabel("early".to_string())
    );
    assert_eq!(
        transcript.sample_challenge::<Extension>("alpha", &["early", "late"], &()).unwrap_err(),
        TranscriptError::DuplicateElementLabel("alpha".to_string())
    );
    assert_eq!(
        transcript.sample_challenges::<Extension>(&["beta", "gamma"], &["late"], &()).unwrap_err(),
        TranscriptError::NotEveryProverMessagesIncluded
    );
    assert_eq!(transcript.backend(), &before);

    let challenges = transcript.sample_challenges::<Extension>(
        &["beta", "gamma"], &["early", "late"], &()
    ).unwrap();
    let beta: Extension = direct.sample("beta", &());
    let gamma: Extension = direct.sample("gamma", &());
    assert_eq!(challenges[0].value(), &beta);
    assert_eq!(challenges[1].value(), &gamma);
    assert_eq!(transcript.backend(), &direct);
    for challenge in challenges {
        let bound = (challenge * &early).unwrap();
        assert!((bound + &late).is_ok());
    }

    let (foreign, foreign_value) = prepared(InspectionMode::Full);
    assert_eq!(
        early.zip_map(&foreign_value, |left, right| left.0 + *right).unwrap_err(),
        TranscriptError::DifferentTranscripts
    );
    drop(foreign);
    let backend = transcript.into_backend();
    assert_eq!(backend, direct);
    assert_eq!((&early + &early).unwrap_err(), TranscriptError::InspectionUnavailable);
}

#[test]
fn mapped_backend_keeps_default_generator_requirement() {
    let mut transcript = TranscriptInspector::with_backend(NativeTranscript::new(b"mapped-default"));
    transcript.add_message("m", Fp(3)).unwrap();
    let mut transcript = transcript.map_backend(|backend| backend);
    let before = transcript.backend().clone();
    assert_eq!(
        transcript.sample_challenge::<Extension>("alpha", &["m"], &()).unwrap_err(),
        TranscriptError::GeneratorNotInFirstChallenge
    );
    assert_eq!(transcript.backend(), &before);

    // moving adapters does not reopen configuration after registration
    let changed = std::panic::catch_unwind(move || transcript.require_generator(false));
    assert!(changed.is_err());

    let mut optional = TranscriptInspector::with_backend(NativeTranscript::new(b"mapped-optional"))
        .require_generator(false)
        .map_backend(|backend| backend);
    optional.add_message("m", Fp(3)).unwrap();
    optional.sample_challenge::<Extension>("alpha", &["m"], &()).unwrap();
}

#[test]
fn mapped_backend_keeps_disabled_mode() {
    let mut transcript = TranscriptInspector::with_backend_and_mode(
        NativeTranscript::new(b"mapped-disabled"), InspectionMode::Disabled
    );
    let early = transcript.add_message("early", Fp(3)).unwrap();
    let mut direct = transcript.backend().clone();
    let mut transcript = transcript.map_backend(|backend| backend);
    assert_eq!(transcript.mode(), InspectionMode::Disabled);

    let challenge = transcript.sample_challenge::<Extension>("alpha", &[], &()).unwrap();
    let expected: Extension = direct.sample("alpha", &());
    assert_eq!(challenge.value(), &expected);
    let late = transcript.add_message("late", Fp(5)).unwrap();
    direct.observe("late", &Fp(5));
    assert_eq!((&early + &late).unwrap().value(), &Fp(8));
    assert_eq!(transcript.backend(), &direct);
    drop(transcript);
    assert_eq!((&early + late).unwrap().value(), &Fp(8));
}

#[test]
fn panicking_backend_mapping_releases_inspection_context() {
    let (transcript, value) = prepared(InspectionMode::Full);
    let result = std::panic::catch_unwind(move || {
        transcript.map_backend::<()>(|_| panic!("backend mapping failed"))
    });
    assert!(result.is_err());
    assert_eq!((&value + &value).unwrap_err(), TranscriptError::InspectionUnavailable);
}

#[test]
fn invalid_native_inputs_do_not_advance_the_backend() {
    let (mut transcript, _) = prepared(InspectionMode::Full);
    let before = transcript.backend().clone();

    assert!(matches!(
        transcript.add_message("m0", Fp(4)),
        Err(TranscriptError::DuplicateElementLabel(_))
    ));
    assert!(matches!(
        transcript.add_commitment("", Commitment(vec![1].into_boxed_slice())),
        Err(TranscriptError::EmptyElementLabel)
    ));
    assert!(matches!(
        transcript.sample_challenge::<Extension>("e", &["g"], &()),
        Err(TranscriptError::NotEveryProverMessagesIncluded)
    ));
    assert!(matches!(
        transcript.sample_challenge::<Extension>("e", &["g", "m0", "unknown"], &()),
        Err(TranscriptError::UnknownElementInChallenge(_, _))
    ));
    assert!(matches!(
        transcript.sample_challenge::<Extension>("e", &["g", "m0", "m0"], &()),
        Err(TranscriptError::DuplicateElementsInChallenge)
    ));
    assert!(transcript.sample_challenges::<Extension>(&[], &["g", "m0"], &()).is_err());
    assert!(transcript.sample_challenges::<Extension>(&["e", "e"], &["g", "m0"], &()).is_err());
    assert!(transcript.sample_challenges::<Extension>(&["valid", "m0"], &["g", "m0"], &()).is_err());
    assert!(transcript.sample_challenges::<Extension>(&["valid", ""], &["g", "m0"], &()).is_err());
    assert_eq!(transcript.backend(), &before);

    transcript.sample_challenge::<Extension>("e", &["g", "m0"], &()).unwrap();
    let before = transcript.backend().clone();
    assert!(matches!(
        transcript.add_public_key("late", Fp(5)),
        Err(TranscriptError::ElementAddedAfterChallenge(_, _))
    ));
    assert!(transcript.sample_challenge::<Extension>("e", &["g", "m0"], &()).is_err());
    assert_eq!(transcript.backend(), &before);
}

#[test]
fn native_challenge_batch_has_one_generation_round() {
    let (mut transcript, earlier) = prepared(InspectionMode::Full);
    let challenges = transcript.sample_challenges::<Extension>(
        &["alpha", "beta", "gamma"],
        &["g", "m0"],
        &()
    ).unwrap();
    let later = transcript.add_message("m1", Extension(Fp(4), Fp(5))).unwrap();

    for challenge in challenges {
        let product = (challenge * &earlier).unwrap();
        assert_suspicious(product + &later);
    }

    let latest = transcript.sample_challenge::<Extension>("next", &["g", "m0", "m1"], &()).unwrap();
    let product = (latest * earlier).unwrap();
    assert!((product + later).is_ok());
}

#[test]
fn native_arithmetic_uses_field_operations_and_mixed_types() {
    let (mut transcript, _) = prepared(InspectionMode::Full);
    let a = transcript.add_constant("a", Extension(Fp(7), Fp(11))).unwrap();
    let b = transcript.add_constant("b", Extension(Fp(3), Fp(8))).unwrap();
    let scalar = transcript.add_constant("scalar", Fp(9)).unwrap();
    let expected = Extension(Fp(7), Fp(11)) * Extension(Fp(3), Fp(8));

    assert_eq!((&a * &b).unwrap().value(), &expected);
    assert_eq!((a.clone() * &b).unwrap().value(), &expected);
    assert_eq!((&a * b.clone()).unwrap().value(), &expected);
    assert_eq!((a.clone() * b.clone()).unwrap().value(), &expected);
    assert_eq!((&a * &scalar).unwrap().value(), &(Extension(Fp(7), Fp(11)) * Fp(9)));
    assert_eq!((a.clone() * scalar).unwrap().value(), &(Extension(Fp(7), Fp(11)) * Fp(9)));
    assert_eq!((&a + &b).unwrap().value(), &Extension(Fp(10), Fp(2)));
    assert_eq!((a - b).unwrap().value(), &Extension(Fp(4), Fp(3)));
}

#[test]
fn native_conversions_keep_computation_origins() {
    let (mut transcript, earlier) = prepared(InspectionMode::Full);
    let alpha = transcript.sample_challenge::<Extension>("alpha", &["g", "m0"], &()).unwrap();
    let product = (alpha * &earlier).unwrap();
    let coefficient = product.map(|value| value.0).unwrap();
    let alias = transcript.add_response("alias", coefficient).unwrap();
    let later = transcript.add_message("m1", Fp(4)).unwrap();
    assert_suspicious(&alias + &later);

    let called = Cell::new(false);
    assert_suspicious(alias.zip_map(&later, |left, right| {
        called.set(true);
        *left + *right
    }));
    assert!(!called.get());

    let beta = transcript.sample_challenge::<Extension>(
        "beta",
        &["g", "m0", "alias", "m1"],
        &()
    ).unwrap();
    let bound = (beta * earlier).unwrap();
    let combined = bound.zip_map(&later, |left, right| left.0 + *right).unwrap();
    assert_eq!(combined.value(), &(bound.value().0 + *later.value()));
}

#[derive(Debug, Clone)]
struct Counted {
    value: Fp,
    calls: Rc<Cell<usize>>
}

impl WireValue for Counted {
    fn encode(&self) -> Vec<u8> {
        self.value.encode()
    }
}

impl Add for Counted {
    type Output = Self;

    fn add(self, other: Self) -> Self {
        self.calls.set(self.calls.get() + 1);
        Self { value: self.value + other.value, calls: self.calls }
    }
}

#[test]
fn rejected_native_arithmetic_does_not_run_the_operator() {
    let calls = Rc::new(Cell::new(0));
    let (mut transcript, _) = prepared(InspectionMode::Full);
    let earlier = transcript.add_message("early", Counted {
        value: Fp(4), calls: calls.clone()
    }).unwrap();
    transcript.sample_challenge::<Extension>("e", &["g", "m0", "early"], &()).unwrap();
    let later = transcript.add_message("late", Counted {
        value: Fp(6), calls: calls.clone()
    }).unwrap();

    assert_suspicious(&earlier + &later);
    assert_eq!(calls.get(), 0);
    assert!((&earlier + &earlier).is_ok());
    assert_eq!(calls.get(), 1);
}

#[test]
fn native_values_keep_transcript_identity_and_lifetime_checks() {
    let (mut first, first_message) = prepared(InspectionMode::Full);
    let (second, second_message) = prepared(InspectionMode::Full);
    assert!(matches!(&first_message + &second_message, Err(TranscriptError::DifferentTranscripts)));
    let before = first.backend().clone();
    assert!(matches!(first.add_response("foreign", second_message), Err(TranscriptError::DifferentTranscripts)));
    assert_eq!(first.backend(), &before);
    drop(second);
    drop(first);
    assert!(matches!(&first_message + &first_message, Err(TranscriptError::InspectionUnavailable)));

    let (disabled, value) = prepared(InspectionMode::Disabled);
    drop(disabled);
    assert_eq!((&value + &value).unwrap().value(), &Fp(6));
}

#[test]
fn a_panicking_native_conversion_does_not_poison_the_journal() {
    let (_transcript, value) = prepared(InspectionMode::Full);
    let panic = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
        let _ = value.map::<Fp>(|_| panic!("native conversion failed"));
    }));
    assert!(panic.is_err());
    assert_eq!((&value + &value).unwrap().value(), &Fp(6));
}

#[test]
fn native_response_is_not_converted_again_when_checks_are_disabled() {
    #[derive(Debug, Default, PartialEq, Eq)]
    struct NormalizingTranscript(Vec<Fp>);

    impl TranscriptInput<Fp> for NormalizingTranscript {
        type Value = Fp;

        fn into_value(value: Fp) -> Fp {
            value + Fp(1)
        }

        fn observe(&mut self, _label: &str, value: &Fp) {
            self.0.push(*value);
        }
    }

    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let mut transcript = TranscriptInspector::with_backend_and_mode(
            NormalizingTranscript::default(), mode
        );
        let message = transcript.add_message("message", Fp(3)).unwrap();
        let response = (&message + &message).unwrap();
        let registered = transcript.add_response("response", response).unwrap();
        assert_eq!(registered.value(), &Fp(8));
        assert_eq!(transcript.backend().0, [Fp(4), Fp(8)]);
    }
}
