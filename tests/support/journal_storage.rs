use super::*;

fn journal_origin(id: usize) -> ValueOrigin {
    let operation = if id < 2 {
        OriginOperation::Constant
    } else {
        match id % 14 {
            0 => OriginOperation::Constant,
            1 => OriginOperation::LocalInput,
            2 => OriginOperation::Add(id - 2, id - 1),
            3 => OriginOperation::Sub(id - 2, id - 1),
            4 => OriginOperation::Mul(id - 2, id - 1),
            5 => OriginOperation::MulSum(id - 2, id - 1, 0),
            6 => OriginOperation::Modulo(id - 2, id - 1),
            7 => OriginOperation::ListElement { list: id - 1, index: usize::MAX },
            8 => OriginOperation::ModPowUntrackedParameters(id - 1),
            9 => OriginOperation::NativeUnary(id - 1),
            10 => OriginOperation::NativeBinary(id - 2, id - 1),
            11 => OriginOperation::Registered {
                element_index: usize::MAX - id, source: Some(id - 1)
            },
            12 => OriginOperation::CommittedValue {
                commitment: id - 1, source: Some(id - 2)
            },
            _ => OriginOperation::TestInput
        }
    };
    ValueOrigin {
        operation,
        submitted_rounds: Some(Arc::from([id, usize::MAX])),
        latest_challenge: Some(usize::MAX - id),
        required_challenge_round: id,
        label: Some(Arc::from(format!("origin #{id}")))
    }
}

fn journal_capacities(journal: &OriginJournal) -> Vec<usize> {
    journal.chunks.iter().chain(std::iter::once(&journal.current)).map(Vec::capacity).collect()
}

fn fill_journal(transcript: &TranscriptInspector, length: usize) {
    let current = transcript.inspection.lock().unwrap().len();
    assert!(current <= length);
    for _ in current..length {
        transcript.track_constant(0_u8).unwrap();
    }
}

#[test]
fn test_journal_history() {
    let expected: Vec<_> = (0..2 * JOURNAL_CHUNK_SIZE + 2).map(journal_origin).collect();
    let mut journal = OriginJournal::default();
    assert_eq!(journal.get(0), None);
    assert_eq!(journal.get(usize::MAX), None);
    for (id, origin) in expected.iter().enumerate() {
        assert_eq!(journal.len(), id);
        assert_eq!(journal.get(id), None);
        assert_eq!(journal.push(origin.clone()), id);
        assert_eq!(journal.get(id), Some(origin));
        if [JOURNAL_CHUNK_SIZE - 1, JOURNAL_CHUNK_SIZE,
            2 * JOURNAL_CHUNK_SIZE - 1, 2 * JOURNAL_CHUNK_SIZE].contains(&id)
        {
            assert_eq!(journal.chunks.len(), id / JOURNAL_CHUNK_SIZE);
            assert_eq!(journal.current.len(), id % JOURNAL_CHUNK_SIZE + 1);
            assert!(journal.chunks.iter().all(|chunk| chunk.len() == JOURNAL_CHUNK_SIZE));
        }
        assert_eq!(journal.get(id + 1), None);
    }

    for id in [0, JOURNAL_CHUNK_SIZE - 1, JOURNAL_CHUNK_SIZE,
        2 * JOURNAL_CHUNK_SIZE - 1, 2 * JOURNAL_CHUNK_SIZE]
    {
        assert_eq!(&journal[id], &expected[id]);
    }
    assert_eq!(journal.get(expected.len()), None);
    assert_eq!(journal.get(usize::MAX), None);
    assert_eq!(journal.iter().cloned().collect::<Vec<_>>(), expected);
    let collected: OriginJournal = expected.into_iter().collect();
    assert_eq!(journal, collected);
    let mut copy = journal.clone();
    copy.push(journal_origin(journal.len()));
    assert_eq!(copy.len(), journal.len() + 1);
    assert_eq!(journal.get(journal.len()), None);
    assert_eq!(copy.iter().take(journal.len()).cloned().collect::<Vec<_>>(),
        journal.iter().cloned().collect::<Vec<_>>());
}

#[test]
fn test_journal_operation_edges() {
    let mut transcript = TranscriptInspector::new(b"journal-edges").require_generator(false);
    fill_journal(&transcript, JOURNAL_CHUNK_SIZE - 5);
    let message = transcript.add_message("m", Value::int(2)).unwrap();
    let challenge = transcript.record_challenge::<sha3::Sha3_256>(
        "e", &["m"], &BigInt::from(97)
    ).unwrap();
    let constant = transcript.track_constant(Value::int(17)).unwrap();
    let list = transcript.track_constant(Value::List(vec![Value::int(3), Value::int(5)])).unwrap();
    let element = list.get(1).unwrap();
    let mixed = challenge.mul_sum(&message, &element).unwrap();
    let sum = (&mixed + &constant).unwrap();
    let difference = (&sum - &constant).unwrap();
    let product = (&difference * &constant).unwrap();
    let residue = product.modulo(&constant).unwrap();
    let power = residue.modpow(&BigInt::from(2), &BigInt::from(97)).unwrap();
    let mapped = power.map(Clone::clone).unwrap();
    let computed = mapped.zip_map(&constant, |left, _| left.clone()).unwrap();
    let computed_id = computed.origin_id.unwrap();
    let source_before = transcript.inspection.lock().unwrap()[computed_id].clone();
    fill_journal(&transcript, 2 * JOURNAL_CHUNK_SIZE - 1);
    let commitment = transcript.add_commitment("c", Value::int(11)).unwrap();
    let bound = transcript.bind_committed_response("c", computed).unwrap();
    let bound_id = bound.origin_id.unwrap();
    let response = transcript.add_response("z", bound).unwrap();

    assert_eq!(element.origin_id, Some(JOURNAL_CHUNK_SIZE - 1));
    assert_eq!(mixed.origin_id, Some(JOURNAL_CHUNK_SIZE));
    assert_eq!(commitment.origin_id, Some(2 * JOURNAL_CHUNK_SIZE - 1));
    assert_eq!(bound_id, 2 * JOURNAL_CHUNK_SIZE);
    assert_eq!(response.as_bigint(), Some(&BigInt::from(0)));
    let origins = transcript.inspection.lock().unwrap();
    let operations = [
        (element.origin_id.unwrap(), OriginOperation::ListElement {
            list: list.origin_id.unwrap(), index: 1
        }),
        (mixed.origin_id.unwrap(), OriginOperation::MulSum(
            challenge.origin_id.unwrap(), message.origin_id.unwrap(), element.origin_id.unwrap()
        )),
        (sum.origin_id.unwrap(), OriginOperation::Add(mixed.origin_id.unwrap(), constant.origin_id.unwrap())),
        (difference.origin_id.unwrap(), OriginOperation::Sub(sum.origin_id.unwrap(), constant.origin_id.unwrap())),
        (product.origin_id.unwrap(), OriginOperation::Mul(difference.origin_id.unwrap(), constant.origin_id.unwrap())),
        (residue.origin_id.unwrap(), OriginOperation::Modulo(product.origin_id.unwrap(), constant.origin_id.unwrap())),
        (power.origin_id.unwrap(), OriginOperation::ModPowUntrackedParameters(residue.origin_id.unwrap())),
        (mapped.origin_id.unwrap(), OriginOperation::NativeUnary(power.origin_id.unwrap())),
        (computed_id, OriginOperation::NativeBinary(mapped.origin_id.unwrap(), constant.origin_id.unwrap())),
        (bound_id, OriginOperation::CommittedValue {
            commitment: commitment.origin_id.unwrap(), source: Some(computed_id)
        }),
        (response.origin_id.unwrap(), OriginOperation::Registered {
            element_index: transcript.elements["z"].index, source: Some(bound_id)
        })
    ];
    for (id, operation) in operations {
        assert_eq!(origins[id].operation, operation);
    }
    assert_eq!(origins[computed_id], source_before);
    assert_eq!(source_before.submitted_rounds.as_deref(), Some([0].as_slice()));
    assert_eq!(source_before.latest_challenge, Some(0));
    for id in [bound_id, response.origin_id.unwrap()] {
        assert_eq!(origins[id].submitted_rounds.as_deref(), Some([1].as_slice()));
        assert_eq!(origins[id].latest_challenge, None);
        assert_eq!(origins[id].required_challenge_round, 1);
    }
    assert_eq!(origins[bound_id].label.as_deref(), Some("c"));
    assert_eq!(origins[response.origin_id.unwrap()].label.as_deref(), Some("z"));
}

#[test]
fn test_journal_commitment_order() {
    for boundary in [JOURNAL_CHUNK_SIZE, 2 * JOURNAL_CHUNK_SIZE] {
        let mut transcript = TranscriptInspector::new(b"journal-commitment-order");
        fill_journal(&transcript, boundary - 1);
        let before = transcript.track_constant(Value::int(7)).unwrap();
        let commitment = transcript.add_commitment("c", Value::int(9)).unwrap();
        let after = transcript.track_constant(Value::int(7)).unwrap();
        let saved = transcript.inspection.lock().unwrap().clone();
        let bytes = transcript.transcript_bytes().to_vec();

        assert_eq!(before.origin_id, Some(boundary - 1));
        assert_eq!(commitment.origin_id, Some(boundary));
        assert_eq!(after.origin_id, Some(boundary + 1));
        assert!(matches!(transcript.bind_committed_response("c", after),
            Err(TranscriptError::TypeError(message))
                if message == "A computed value must precede the commitment that binds it"));
        assert_eq!(*transcript.inspection.lock().unwrap(), saved);
        let bound = transcript.bind_committed_response("c", before).unwrap();
        let origins = transcript.inspection.lock().unwrap();
        assert_eq!(origins[bound.origin_id.unwrap()].operation, OriginOperation::CommittedValue {
            commitment: boundary, source: Some(boundary - 1)
        });
        assert_eq!(origins[boundary - 1].operation, OriginOperation::Constant);
        assert_eq!(origins[boundary + 1].operation, OriginOperation::Constant);
        assert_eq!(transcript.transcript_bytes(), bytes);
    }
}

#[test]
fn test_journal_errors() {
    let mut transcript = TranscriptInspector::new(b"journal-errors").require_generator(false);
    let first = transcript.add_message("first", Value::int(3)).unwrap();
    let challenge = transcript.record_challenge::<sha3::Sha3_256>(
        "e", &["first"], &BigInt::from(97)
    ).unwrap();
    let later = transcript.add_message("later", Value::int(5)).unwrap();
    let list = transcript.track_constant(Value::List(vec![Value::int(7)])).unwrap();
    for boundary in [JOURNAL_CHUNK_SIZE, 2 * JOURNAL_CHUNK_SIZE] {
        fill_journal(&transcript, boundary);
        let saved = transcript.inspection.lock().unwrap().clone();
        let capacities = journal_capacities(&transcript.inspection.lock().unwrap());
        let bytes = transcript.transcript_bytes().to_vec();

        assert!(matches!(&first + &later,
            Err(TranscriptError::SuspiciousCrossRoundInteraction(left, right))
                if left == "first" && right == "later"));
        assert!(matches!(list.get(usize::MAX), Err(TranscriptError::TypeError(_))));
        {
            let origins = transcript.inspection.lock().unwrap();
            assert_eq!(*origins, saved);
            assert_eq!(journal_capacities(&origins), capacities);
        }
        assert_eq!(transcript.transcript_bytes(), bytes);
        let valid = (&first * &challenge).unwrap();
        assert_eq!(valid.origin_id, Some(boundary));
        let origins = transcript.inspection.lock().unwrap();
        assert_eq!(origins.len(), boundary + 1);
        assert_eq!(origins[boundary].operation, OriginOperation::Mul(
            first.origin_id.unwrap(), challenge.origin_id.unwrap()
        ));
    }
}

#[test]
fn test_journal_capacity() {
    let mut journal = OriginJournal::default();
    assert!(journal.chunks.is_empty());
    assert_eq!(journal.current.capacity(), 0);
    journal.push(journal_origin(0));
    assert_eq!(journal.chunks.capacity(), 0);
    assert!(journal.current.capacity() < JOURNAL_CHUNK_SIZE);
    let length = 3 * JOURNAL_CHUNK_SIZE + 17;
    for id in 1..length {
        journal.push(journal_origin(id));
    }
    let capacities = journal_capacities(&journal);
    let capacity: usize = capacities.iter().sum();
    assert!(capacity >= length);
    assert!(capacity - length < JOURNAL_CHUNK_SIZE);
    assert!(capacities.iter().all(|&capacity| capacity <= JOURNAL_CHUNK_SIZE));
    assert!(journal.chunks.iter().all(|chunk| chunk.len() == JOURNAL_CHUNK_SIZE));
    assert_eq!(journal.current.len(), 17);
    assert_eq!(journal.len(), length);
    for id in [0, JOURNAL_CHUNK_SIZE - 1, JOURNAL_CHUNK_SIZE, length - 1] {
        assert_eq!(journal[id], journal_origin(id));
    }
}
