use std::cell::Cell;
use std::error::Error;
use std::fmt;

use fs_vuln_detection::{
    ChallengeSource, InspectionMode, NativeTranscriptError, TaggedValue,
    TranscriptError, TranscriptInspector, TranscriptReader
};

// this deterministic reader tests native calls without implementing a cryptographic protocol
#[derive(Debug, Clone, PartialEq, Eq)]
struct NativeReader {
    state: u64,
    proof: Vec<u8>,
    cursor: usize,
    events: Vec<Event>
}

#[derive(Debug, Clone, PartialEq, Eq)]
enum Event {
    Initialize,
    Absorb(i64),
    Read(usize),
    Sample(i64)
}

// native errors deliberately do not require clone or copy
#[derive(Debug, PartialEq, Eq)]
enum NativeError {
    Initialization(String),
    InvalidTag { offset: usize, tag: u8 },
    EndOfInput { offset: usize }
}

impl fmt::Display for NativeError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(formatter, "{self:?}")
    }
}

impl Error for NativeError {}

impl NativeReader {
    fn new(context: i64, proof: Vec<u8>) -> Self {
        let mut reader = Self {
            state: 1,
            proof,
            cursor: 0,
            events: vec![Event::Initialize],
        };
        reader.absorb(context);
        reader
    }

    fn absorb(&mut self, value: i64) {
        for byte in value.to_le_bytes() {
            self.state = self.state.wrapping_mul(257).wrapping_add(u64::from(byte));
        }
        self.events.push(Event::Absorb(value));
    }

    fn next_byte(&mut self) -> Result<u8, NativeError> {
        let byte = *self.proof.get(self.cursor)
            .ok_or(NativeError::EndOfInput { offset: self.cursor })?;
        self.cursor += 1;
        Ok(byte)
    }

    fn read_value(&mut self) -> Result<i64, NativeError> {
        let offset = self.cursor;
        self.events.push(Event::Read(offset));
        let tag = self.next_byte()?;
        if tag != 0 {
            return Err(NativeError::InvalidTag { offset, tag });
        }
        let value = i64::from(self.next_byte()?);
        self.absorb(value);
        Ok(value)
    }

    fn sample_value(&mut self) -> i64 {
        self.state = self.state.wrapping_mul(6364136223846793005).wrapping_add(1);
        let value = (self.state % 11 + 2) as i64;
        self.events.push(Event::Sample(value));
        value
    }
}

// the reader has no TranscriptInput implementation and cannot observe a second copy
impl TranscriptReader<i64> for NativeReader {
    type Error = NativeError;

    fn read(&mut self, _label: &str) -> Result<i64, NativeError> {
        self.read_value()
    }
}

impl ChallengeSource<i64> for NativeReader {
    type Parameters = ();

    fn sample(&mut self, _label: &str, _parameters: &()) -> i64 {
        self.sample_value()
    }
}

fn prepared(
    mode: InspectionMode,
    label: &str,
    proof: Vec<u8>
) -> (TranscriptInspector<NativeReader>, TaggedValue<i64>) {
    TranscriptInspector::with_backend_and_mode((), mode)
        .require_generator(false)
        .initialize(label, 7i64, |context| {
            Ok::<_, NativeError>(NativeReader::new(*context, proof))
        })
        .unwrap()
}

#[test]
fn native_inputs_match_direct_execution() {
    let proof = vec![0, 3, 0, 9, 0, 13];
    let mut direct = NativeReader::new(7, proof.clone());
    let message = direct.read_value().unwrap();
    let commitment = direct.read_value().unwrap();
    let challenge = direct.sample_value();
    let response = direct.read_value().unwrap();
    let next = direct.sample_value();

    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let (mut transcript, context) = prepared(mode, "instance", proof.clone());
        assert_eq!(context.value(), &7);
        assert_eq!(transcript.mode(), mode);
        assert_eq!(transcript.read_message::<i64>("message").unwrap().value(), &message);
        assert_eq!(transcript.read_commitment::<i64>("commitment").unwrap().value(), &commitment);
        let before = transcript.backend().clone();
        let bound = transcript.bind_committed_value("commitment", commitment).unwrap();
        assert_eq!(bound.value(), &commitment);
        assert!(matches!(
            transcript.bind_committed_value("message", message),
            Err(TranscriptError::TypeError(_))
        ));
        assert_eq!(transcript.backend(), &before);
        let actual = transcript.sample_challenge::<i64>(
            "challenge", &["instance", "message", "commitment"], &()
        ).unwrap();
        assert_eq!(actual.value(), &challenge);
        assert_eq!(transcript.read_response::<i64>("response").unwrap().value(), &response);
        let actual = transcript.sample_challenge::<i64>(
            "next", &["instance", "message", "commitment", "response"], &()
        ).unwrap();
        assert_eq!(actual.value(), &next);
        assert_eq!(transcript.into_backend(), direct);
    }
}

#[test]
fn native_labels_remain_metadata() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let (mut prover, _) = prepared(mode, "prover_instance", vec![0, 11]);
        let (mut verifier, _) = prepared(mode, "verifier_instance", vec![0, 11]);
        prover.read_commitment::<i64>("prover_commitment").unwrap();
        verifier.read_commitment::<i64>("verifier_commitment").unwrap();
        let prover_challenge = prover.sample_challenge::<i64>(
            "prover_challenge", &["prover_instance", "prover_commitment"], &()
        ).unwrap();
        let verifier_challenge = verifier.sample_challenge::<i64>(
            "verifier_challenge", &["verifier_instance", "verifier_commitment"], &()
        ).unwrap();
        assert_eq!(prover_challenge.value(), verifier_challenge.value());
        assert_eq!(prover.backend(), verifier.backend());
    }
}

#[test]
fn native_context_keeps_input_requirements() {
    let (mut transcript, _) = prepared(InspectionMode::Full, "instance", vec![0, 9]);
    transcript.read_commitment::<i64>("commitment").unwrap();
    let before = transcript.backend().clone();
    assert!(matches!(
        transcript.sample_challenge::<i64>("challenge", &["commitment"], &()),
        Err(TranscriptError::NotEveryProverMessagesIncluded)
    ));
    assert_eq!(transcript.backend(), &before);
    transcript.sample_challenge::<i64>("challenge", &["instance", "commitment"], &()).unwrap();

    let (mut required, _) = TranscriptInspector::with_backend(())
        .initialize("instance", 7i64, |context| {
            Ok::<_, NativeError>(NativeReader::new(*context, Vec::new()))
        }).unwrap();
    let before = required.backend().clone();
    assert_eq!(
        required.sample_challenge::<i64>("challenge", &["instance"], &()).unwrap_err(),
        TranscriptError::GeneratorNotInFirstChallenge
    );
    assert_eq!(required.backend(), &before);
}

#[test]
fn invalid_labels_do_not_read_native_input() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let (mut transcript, _) = prepared(mode, "instance", vec![0, 3, 0, 9, 0, 13]);
        let before = transcript.backend().clone();
        for error in [
            transcript.read_message::<i64>("").unwrap_err(),
            transcript.read_commitment::<i64>("").unwrap_err(),
            transcript.read_response::<i64>("").unwrap_err()
        ] {
            assert!(matches!(error, NativeTranscriptError::Inspection(TranscriptError::EmptyElementLabel)));
        }
        assert_eq!(transcript.backend(), &before);

        for error in [
            transcript.read_message::<i64>("instance").unwrap_err(),
            transcript.read_commitment::<i64>("instance").unwrap_err(),
            transcript.read_response::<i64>("instance").unwrap_err()
        ] {
            assert!(matches!(
                error,
                NativeTranscriptError::Inspection(TranscriptError::DuplicateElementLabel(label))
                    if label == "instance"
            ));
        }
        assert_eq!(transcript.backend(), &before);

        transcript.read_message::<i64>("message").unwrap();
        let before = transcript.backend().clone();
        assert!(matches!(
            transcript.read_response::<i64>("message"),
            Err(NativeTranscriptError::Inspection(TranscriptError::DuplicateElementLabel(_)))
        ));
        assert_eq!(transcript.backend(), &before);
    }
}

#[test]
fn native_read_errors_preserve_parser_state() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let proof = vec![255, 0, 9];
        let mut direct = NativeReader::new(7, proof.clone());
        let expected = direct.read_value().unwrap_err();
        let (mut transcript, _) = prepared(mode, "instance", proof);
        let error = transcript.read_message::<i64>("message").unwrap_err();
        assert_eq!(error.source().unwrap().downcast_ref::<NativeError>(), Some(&expected));
        assert!(error.to_string().contains(&expected.to_string()));
        assert!(matches!(error, NativeTranscriptError::Native(NativeError::InvalidTag { offset: 0, tag: 255 })));
        assert_eq!(transcript.backend(), &direct);
        assert_eq!(transcript.backend().cursor, 1);

        if mode == InspectionMode::Full {
            let before = transcript.backend().clone();
            assert!(matches!(
                transcript.sample_challenge::<i64>("challenge", &["instance", "message"], &()),
                Err(TranscriptError::UnknownElementInChallenge(_, label)) if label == "message"
            ));
            assert_eq!(transcript.backend(), &before);
        }

        // this fixture permits continuing after a bad tag and does not roll its cursor back
        let expected = direct.read_value().unwrap();
        let actual = transcript.read_message::<i64>("message").unwrap();
        assert_eq!(actual.value(), &expected);
        let expected = direct.sample_value();
        let actual = transcript.sample_challenge::<i64>("challenge", &["instance", "message"], &()).unwrap();
        assert_eq!(actual.value(), &expected);
        assert_eq!(transcript.backend(), &direct);
    }
}

#[test]
fn native_read_failures_keep_all_roles_unregistered() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let (mut transcript, _) = prepared(mode, "instance", vec![255, 254, 253]);
        for error in [
            transcript.read_message::<i64>("retry").unwrap_err(),
            transcript.read_commitment::<i64>("retry").unwrap_err(),
            transcript.read_response::<i64>("retry").unwrap_err()
        ] {
            assert!(matches!(error, NativeTranscriptError::Native(NativeError::InvalidTag { .. })));
        }
        let error = transcript.read_response::<i64>("retry").unwrap_err();
        assert!(matches!(
            error,
            NativeTranscriptError::Native(NativeError::EndOfInput { offset: 3 })
        ));
        assert_eq!(transcript.backend().events, [
            Event::Initialize, Event::Absorb(7),
            Event::Read(0), Event::Read(1), Event::Read(2), Event::Read(3)
        ]);
    }
}

#[test]
fn native_reads_keep_response_provenance() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let (mut transcript, context) = prepared(mode, "instance", vec![0, 11, 0, 11, 0, 11]);
        let challenge = transcript.sample_challenge::<i64>("challenge", &["instance"], &()).unwrap();
        let response = transcript.read_response::<i64>("response").unwrap();
        let message = transcript.read_message::<i64>("message").unwrap();
        let commitment = transcript.read_commitment::<i64>("commitment").unwrap();
        let before = transcript.backend().clone();
        let covered = (&challenge * &context).unwrap();
        assert_eq!((&response - &covered).unwrap().value(), &(11 - challenge.value() * 7));

        for result in [&response + &context, &message - &covered, &commitment - &covered] {
            if mode == InspectionMode::Full {
                assert!(matches!(result, Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))));
            } else {
                assert!(result.is_ok());
            }
        }
        assert_eq!(transcript.backend(), &before);
    }
}

#[test]
fn native_initialization_errors_preserve_the_cause() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let calls = Cell::new(0);
        let result = TranscriptInspector::with_backend_and_mode((), mode)
            .initialize::<_, NativeReader, _>("instance", 7i64, |context| {
                assert_eq!(*context, 7);
                calls.set(calls.get() + 1);
                Err(NativeError::Initialization("native setup failed".to_string()))
            });
        let error = result.err().expect("native initialization must fail");
        assert_eq!(calls.get(), 1);
        assert_eq!(
            error.source().unwrap().downcast_ref::<NativeError>(),
            Some(&NativeError::Initialization("native setup failed".to_string()))
        );
        assert!(matches!(error, NativeTranscriptError::Native(NativeError::Initialization(_))));
    }
}

#[test]
fn native_initialization_validates_before_calling() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let calls = Cell::new(0);
        let result = TranscriptInspector::with_backend_and_mode((), mode)
            .initialize("", 7i64, |context| {
                calls.set(calls.get() + 1);
                Ok::<_, NativeError>(NativeReader::new(*context, Vec::new()))
            });
        let error = result.err().expect("empty context label must fail");
        assert!(matches!(error, NativeTranscriptError::Inspection(TranscriptError::EmptyElementLabel)));
        assert_eq!(calls.get(), 0);

        for label in ["instance", "replacement"] {
            let (transcript, _) = prepared(mode, "instance", Vec::new());
            let parked = transcript.map_backend(|_| ());
            let result = parked.initialize(label, 7i64, |context| {
                calls.set(calls.get() + 1);
                Ok::<_, NativeError>(NativeReader::new(*context, Vec::new()))
            });
            let error = result.err().expect("native initialization cannot replace existing history");
            if label == "instance" {
                assert!(matches!(error, NativeTranscriptError::Inspection(TranscriptError::DuplicateElementLabel(_))));
            } else {
                assert!(matches!(error, NativeTranscriptError::Inspection(TranscriptError::TypeError(_))));
            }
            assert_eq!(calls.get(), 0);
        }
    }

    // unregistered arithmetic also belongs to an existing full inspection context
    let calls = Cell::new(0);
    let transcript = TranscriptInspector::with_backend(());
    let tracked = transcript.track_constant(0i64).unwrap();
    let result = transcript.initialize("instance", 7i64, |context| {
        calls.set(calls.get() + 1);
        Ok::<_, NativeError>(NativeReader::new(*context, Vec::new()))
    });
    let error = result.err().expect("native initialization cannot retain earlier tracked values");
    assert!(matches!(error, NativeTranscriptError::Inspection(TranscriptError::TypeError(_))));
    assert_eq!(calls.get(), 0);
    assert_eq!((&tracked + &tracked).unwrap_err(), TranscriptError::InspectionUnavailable);
}

#[derive(Debug, PartialEq, Eq)]
struct OwnedValue(Box<i64>);

impl TranscriptReader<OwnedValue> for NativeReader {
    type Error = NativeError;

    fn read(&mut self, _label: &str) -> Result<OwnedValue, NativeError> {
        self.read_value().map(|value| OwnedValue(Box::new(value)))
    }
}

#[test]
fn native_input_ownership_does_not_require_clone() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let calls = Cell::new(0);
        let context = OwnedValue(Box::new(7));
        let (mut transcript, context) = TranscriptInspector::with_backend_and_mode((), mode)
            .require_generator(false)
            .initialize("instance", context, |context| {
                calls.set(calls.get() + 1);
                Ok::<_, NativeError>(NativeReader::new(*context.0, vec![0, 9]))
            }).unwrap();
        assert_eq!(calls.get(), 1);
        assert_eq!(context.value(), &OwnedValue(Box::new(7)));
        let received = transcript.read_message::<OwnedValue>("message").unwrap();
        assert_eq!(received.value(), &OwnedValue(Box::new(9)));
        assert_eq!(transcript.backend().events, [
            Event::Initialize, Event::Absorb(7), Event::Read(0), Event::Absorb(9)
        ]);
    }
}
