use fs_vuln_detection::{
    FSHash, TaggedValue, TranscriptError, TranscriptInspector, Value
};
use num_bigint::BigInt;

struct TestHash;

impl FSHash for TestHash {
    fn hash(_input: &[u8]) -> Vec<u8> {
        vec![7]
    }
}

fn first_round() -> (TranscriptInspector, TaggedValue, TaggedValue) {
    let mut transcript = TranscriptInspector::new(b"response-rounds");
    transcript.add_generator("g", Value::int(2)).unwrap();
    let message = transcript.add_message("m0", Value::int(3)).unwrap();
    let challenge = transcript.record_challenge::<TestHash>(
        "e0", &["g", "m0"], &BigInt::from(97)
    ).unwrap();
    (transcript, message, challenge)
}

fn assert_suspicious(result: Result<TaggedValue, TranscriptError>) {
    assert!(matches!(
        result,
        Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))
    ));
}

#[test]
fn test_response_without_challenge() {
    let (mut transcript, message, challenge) = first_round();
    let response = transcript.add_received_response("response", Value::int(11)).unwrap();
    let before = transcript.transcript_bytes().to_vec();

    // response registration does not invent a challenge dependency
    assert_suspicious(&response + &message);
    assert_suspicious(&message - &response);
    let covered = (challenge * &message).unwrap();
    assert_eq!((response - covered).unwrap().as_bigint(), Some(&BigInt::from(-10)));
    assert_eq!(transcript.transcript_bytes(), before);
}

#[test]
fn test_late_response() {
    let (mut transcript, message, earlier_challenge) = first_round();
    transcript.add_message("m1", Value::int(5)).unwrap();
    let challenge = transcript.record_challenge::<TestHash>(
        "e1", &["g", "m0", "m1"], &BigInt::from(97)
    ).unwrap();
    let response = transcript.add_received_response("response", Value::int(11)).unwrap();
    let stale = (earlier_challenge * &message).unwrap();

    assert_suspicious(&response - &stale);
    assert_suspicious(stale - &response);
    let covered = (challenge * message).unwrap();
    assert_eq!((response - covered).unwrap().as_bigint(), Some(&BigInt::from(-10)));
}

#[test]
fn test_message_after_challenge() {
    let (mut transcript, earlier, challenge) = first_round();
    let response = transcript.add_received_response("response", Value::int(11)).unwrap();
    let message = transcript.add_message("m1", Value::int(11)).unwrap();
    let commitment = transcript.add_commitment("commitment", Value::int(11)).unwrap();
    let covered = (challenge * earlier).unwrap();

    assert_eq!((&response - &covered).unwrap().as_bigint(), Some(&BigInt::from(-10)));
    // a same-round response cannot lower the requirement of an ordinary message
    let mixed = (&response + &message).unwrap();
    assert_suspicious(mixed - &covered);
    // a new commitment establishes its own boundary even for a computed response
    let committed = transcript.bind_committed_response("commitment", response.clone()).unwrap();
    assert_suspicious(committed - &covered);
    assert_suspicious(&message - &covered);
    assert_suspicious(&commitment - &covered);
    assert_suspicious(&covered + message);
    assert_suspicious(covered + commitment);
}

#[test]
fn test_early_response() {
    let mut transcript = TranscriptInspector::new(b"early-response");
    transcript.add_generator("g", Value::int(2)).unwrap();
    transcript.add_message("m0", Value::int(3)).unwrap();
    let earlier = transcript.add_received_response("early", Value::int(5)).unwrap();
    let challenge = transcript.record_challenge::<TestHash>(
        "e0", &["g", "m0", "early"], &BigInt::from(97)
    ).unwrap();
    let later = transcript.add_received_response("later", Value::int(11)).unwrap();

    // the first response has no preceding challenge and must not manufacture one
    assert_suspicious(&earlier + &later);
    assert_suspicious(&later + &earlier);
    let covered = (challenge * earlier).unwrap();
    assert_eq!((later - covered).unwrap().as_bigint(), Some(&BigInt::from(-24)));
}

#[test]
fn test_response_alias() {
    let (mut transcript, message, challenge) = first_round();
    let response = transcript.add_received_response("response", Value::int(11)).unwrap();
    let alias = transcript.add_response("alias", response.clone()).unwrap();
    let unused = (&challenge * &alias).unwrap();
    assert_eq!(unused.as_bigint(), Some(&BigInt::from(77)));

    // computing a challenge-dependent branch cannot change existing aliases
    assert_suspicious(&response + &message);
    assert_suspicious(&alias + &message);
    let covered = (challenge * message).unwrap();
    assert_eq!((&alias - &covered).unwrap().as_bigint(), Some(&BigInt::from(-10)));
    assert_eq!((response - covered).unwrap().as_bigint(), Some(&BigInt::from(-10)));
}
