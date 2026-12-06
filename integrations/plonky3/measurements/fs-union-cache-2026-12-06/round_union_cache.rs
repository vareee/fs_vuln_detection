use super::*;
use std::cell::{Cell, RefCell};
use std::panic::{AssertUnwindSafe, catch_unwind};

struct FixedHash;

impl FSHash for FixedHash {
    fn hash(_: &[u8]) -> Vec<u8> {
        vec![7]
    }
}

fn rounds(mode: InspectionMode) -> (TranscriptInspector, [TaggedValue; 3], TaggedValue) {
    let mut transcript = TranscriptInspector::with_mode(b"round-union-cache", mode)
        .require_generator(false);
    let a = transcript.add_message("a", Value::int(3)).unwrap();
    transcript.record_challenge::<FixedHash>("e0", &["a"], &BigInt::from(97)).unwrap();
    let b = transcript.add_message("b", Value::int(11)).unwrap();
    transcript.record_challenge::<FixedHash>("e1", &["a", "b"], &BigInt::from(97)).unwrap();
    let c = transcript.add_message("c", Value::int(13)).unwrap();
    let challenge = transcript.record_challenge::<FixedHash>(
        "e2", &["a", "b", "c"], &BigInt::from(97)
    ).unwrap();
    (transcript, [a, b, c], challenge)
}

fn cache_identity(transcript: &TranscriptInspector) -> Option<[usize; 3]> {
    transcript.inspection.lock().unwrap().round_union.as_ref().map(|entry| {
        [&entry.left, &entry.right, &entry.rounds].map(|rounds| Arc::as_ptr(rounds) as *const usize as usize)
    })
}

fn summary(transcript: &TranscriptInspector, value: &TaggedValue) -> Arc<[usize]> {
    transcript.inspection.lock().unwrap()[value.origin_id.unwrap()].submitted_rounds.clone().unwrap()
}

// private histories permit exact length boundaries without changing public round semantics
fn input_with_rounds(transcript: &TranscriptInspector, rounds: Vec<usize>) -> TaggedValue<i64> {
    let origin = ValueOrigin {
        operation: OriginOperation::TestInput,
        required_challenge_round: *rounds.last().unwrap(),
        submitted_rounds: Some(rounds.into()),
        latest_challenge: Some(usize::MAX)
    };
    let origin_id = transcript.inspection.lock().unwrap().push(origin);
    TaggedValue {
        value: 3,
        transcript_id: transcript.transcript_id,
        origin_id: Some(origin_id),
        inspection: Arc::downgrade(&transcript.inspection)
    }
}

#[test]
fn test_round_union_reuse() {
    let (transcript, [a, b, _], challenge) = rounds(InspectionMode::Full);
    let protected = (&challenge * &a).unwrap();
    let before = transcript.inspection.lock().unwrap().clone();
    let bytes = transcript.transcript_bytes().to_vec();
    let first = (&protected + &b).unwrap();
    let cached = cache_identity(&transcript).unwrap();
    let repeated = (&protected * &b).unwrap();
    let reversed = (&b - &protected).unwrap();
    let compound = a.sub_mul(&b, &challenge).unwrap();
    let first_rounds = summary(&transcript, &first);
    for result in [&repeated, &reversed, &compound] {
        assert!(Arc::ptr_eq(&first_rounds, &summary(&transcript, result)));
    }
    assert_eq!(cache_identity(&transcript), Some(cached));
    assert_eq!(first.as_bigint(), Some(&BigInt::from(32)));
    assert_eq!(repeated.as_bigint(), Some(&BigInt::from(231)));
    assert_eq!(reversed.as_bigint(), Some(&BigInt::from(-10)));
    assert_eq!(compound.as_bigint(), Some(&BigInt::from(-56)));
    assert_eq!(transcript.transcript_bytes(), bytes);
    let journal = transcript.inspection.lock().unwrap();
    assert!(journal.iter().take(before.len()).eq(before.iter()));
    let expected = [
        OriginOperation::Add(protected.origin_id.unwrap(), b.origin_id.unwrap()),
        OriginOperation::Mul(protected.origin_id.unwrap(), b.origin_id.unwrap()),
        OriginOperation::Sub(b.origin_id.unwrap(), protected.origin_id.unwrap()),
        OriginOperation::SubMul(a.origin_id.unwrap(), b.origin_id.unwrap(), challenge.origin_id.unwrap())
    ];
    for (offset, (value, operation)) in [&first, &repeated, &reversed, &compound].into_iter().zip(expected).enumerate() {
        assert_eq!(value.origin_id, Some(before.len() + offset));
        let origin = &journal[value.origin_id.unwrap()];
        assert_eq!(origin.operation, operation);
        assert_eq!(origin.submitted_rounds.as_deref(), Some([0, 1].as_slice()));
        assert_eq!(origin.latest_challenge, Some(2));
        assert_eq!(origin.required_challenge_round, 1);
    }
    assert_eq!(journal.len(), before.len() + 4);
}

#[test]
fn test_round_union_checks() {
    let (transcript, [a, b, _], challenge) = rounds(InspectionMode::Full);
    let protected = (&challenge * &a).unwrap();
    (&protected + &b).unwrap();
    let neutral = transcript.track_constant(Value::int(1)).unwrap();
    let before = transcript.inspection.lock().unwrap().clone();
    let identity = cache_identity(&transcript);
    let expected = TranscriptError::SuspiciousCrossRoundInteraction("a".into(), "b".into());
    // the same submitted arrays do not authorize a new operation without its challenge
    assert_eq!((&a + &b).unwrap_err(), expected);
    assert_eq!((&a * &b).unwrap_err(), expected);
    assert_eq!(a.sub_mul(&b, &neutral).unwrap_err(), expected);
    assert_eq!(a.mul_sum(&b, &neutral).unwrap_err(), expected);
    assert_eq!((&b - &a).unwrap_err(),
        TranscriptError::SuspiciousCrossRoundInteraction("b".into(), "a".into()));
    assert_eq!(*transcript.inspection.lock().unwrap(), before);
    assert_eq!(cache_identity(&transcript), identity);
}

#[test]
fn test_round_union_native_failures() {
    for warm in [false, true] {
        let (transcript, [a, b, c], challenge) = rounds(InspectionMode::Full);
        let protected = (&challenge * &a).unwrap();
        let point_b = b.map(|_| Value::point(ProjectivePoint::GENERATOR)).unwrap();
        let point_c = c.map(|_| Value::point(ProjectivePoint::GENERATOR)).unwrap();
        if warm {
            (&protected + &b).unwrap();
        }
        let before = transcript.inspection.lock().unwrap().clone();
        let identity = cache_identity(&transcript);
        let bytes = transcript.transcript_bytes().to_vec();
        for point in [&point_b, &point_c] {
            assert_eq!((&protected + point).unwrap_err(),
                TranscriptError::TypeError("Unsupported types for addition!".into()));
            assert!(catch_unwind(AssertUnwindSafe(|| {
                protected.zip_map::<_, ()>(point, |_, _| {
                    assert!(transcript.inspection.try_lock().is_ok());
                    assert_eq!(cache_identity(&transcript), identity);
                    panic!("native cache test panic");
                })
            })).is_err());
            assert_eq!(*transcript.inspection.lock().unwrap(), before);
            assert_eq!(cache_identity(&transcript), identity);
        }
        // both tentative unions are discarded when the compound native addition fails
        assert_eq!(protected.mul_sum(&b, &point_c).unwrap_err(),
            TranscriptError::TypeError("Unsupported types for addition!".into()));
        assert_eq!(*transcript.inspection.lock().unwrap(), before);
        assert_eq!(cache_identity(&transcript), identity);
        assert_eq!(transcript.transcript_bytes(), bytes);
        let recovered = (&protected + &c).unwrap();
        assert_eq!(recovered.origin_id, Some(before.len()));
        assert_eq!(summary(&transcript, &recovered).as_ref(), &[0, 2]);
    }
}

#[test]
fn test_round_union_replacement() {
    let transcript = TranscriptInspector::new(b"round-union-replacement");
    let inputs: Vec<_> = (0..12).map(|index| {
        let round = if index < 2 { 0 } else { 2 * index };
        (input_with_rounds(&transcript, vec![round]), input_with_rounds(&transcript, vec![round + 1]))
    }).collect();
    let mut saved = Vec::new();
    let mut results = Vec::new();
    for (left, right) in &inputs {
        let result = (left + right).unwrap();
        let journal = transcript.inspection.lock().unwrap();
        let origin = journal[result.origin_id.unwrap()].clone();
        let entry = journal.round_union.as_ref().unwrap();
        assert!(Arc::ptr_eq(&entry.left, journal[left.origin_id.unwrap()].submitted_rounds.as_ref().unwrap()));
        assert!(Arc::ptr_eq(&entry.right, journal[right.origin_id.unwrap()].submitted_rounds.as_ref().unwrap()));
        assert!(Arc::ptr_eq(&entry.rounds, origin.submitted_rounds.as_ref().unwrap()));
        for (previous, expected) in results.iter().zip(&saved) {
            assert_eq!(&journal[*previous], expected);
        }
        results.push(result.origin_id.unwrap());
        saved.push(origin);
    }
    // equal content in fresh source allocations is a miss for an identity cache
    assert_eq!(saved[0].submitted_rounds, saved[1].submitted_rounds);
    assert!(!Arc::ptr_eq(saved[0].submitted_rounds.as_ref().unwrap(), saved[1].submitted_rounds.as_ref().unwrap()));
    let repeated = (&inputs[0].0 + &inputs[0].1).unwrap();
    let journal = transcript.inspection.lock().unwrap();
    let result = &journal[repeated.origin_id.unwrap()];
    assert_eq!(result.submitted_rounds, saved[0].submitted_rounds);
    assert!(!Arc::ptr_eq(result.submitted_rounds.as_ref().unwrap(), saved[0].submitted_rounds.as_ref().unwrap()));
    for (id, expected) in results.into_iter().zip(saved) {
        assert_eq!(journal[id], expected);
    }
}

#[test]
fn test_round_union_temporary() {
    let (transcript, [a, b, c], challenge) = rounds(InspectionMode::Full);
    let protected = (&challenge * &a).unwrap();
    let compound = protected.mul_sum(&b, &c).unwrap();
    let compound_id = compound.origin_id.unwrap();
    let (temporary, expected) = {
        let journal = transcript.inspection.lock().unwrap();
        let entry = journal.round_union.as_ref().unwrap();
        let temporary = [&entry.left, &entry.right].into_iter()
            .find(|rounds| rounds.as_ref() == [0, 1]).unwrap();
        assert_eq!(Arc::strong_count(temporary), 1);
        assert!(journal.iter().all(|origin| origin.submitted_rounds.as_ref()
            .is_none_or(|rounds| !Arc::ptr_eq(rounds, temporary))));
        assert_eq!(journal[compound_id].operation, OriginOperation::MulSum(
            protected.origin_id.unwrap(), b.origin_id.unwrap(), c.origin_id.unwrap()
        ));
        (Arc::downgrade(temporary), journal[compound_id].clone())
    };
    assert!(temporary.upgrade().is_some());
    let replacement = (&protected + &b).unwrap();
    assert!(temporary.upgrade().is_none());
    let journal = transcript.inspection.lock().unwrap();
    assert_eq!(journal[compound_id], expected);
    assert_eq!(journal[compound_id].submitted_rounds.as_deref(), Some([0, 1, 2].as_slice()));
    assert_eq!(journal[replacement.origin_id.unwrap()].submitted_rounds.as_deref(), Some([0, 1].as_slice()));
}

#[test]
fn test_round_union_limits() {
    assert_eq!(ROUND_UNION_MAX_INPUTS, 16);
    let transcript = TranscriptInspector::new(b"round-union-limits");
    let left = input_with_rounds(&transcript, (0..8).collect());
    let right = input_with_rounds(&transcript, (8..16).collect());
    let long = input_with_rounds(&transcript, (8..17).collect());
    let first = (&left + &right).unwrap();
    let identity = cache_identity(&transcript).unwrap();
    let bypassed = (&left + &long).unwrap();
    assert_eq!(cache_identity(&transcript), Some(identity));
    let repeated = (&right + &left).unwrap();
    let journal = transcript.inspection.lock().unwrap();
    let first = &journal[first.origin_id.unwrap()];
    let repeated = &journal[repeated.origin_id.unwrap()];
    assert!(Arc::ptr_eq(first.submitted_rounds.as_ref().unwrap(), repeated.submitted_rounds.as_ref().unwrap()));
    assert_eq!(journal[bypassed.origin_id.unwrap()].submitted_rounds.as_deref(), Some((0..17).collect::<Vec<_>>().as_slice()));
    assert_eq!(journal.round_union.as_ref().unwrap().rounds.len(), 16);
}

#[test]
fn test_round_union_fast_paths() {
    let transcript = TranscriptInspector::new(b"round-union-fast-paths");
    let a = input_with_rounds(&transcript, vec![0]);
    let b = input_with_rounds(&transcript, vec![1]);
    let equal = input_with_rounds(&transcript, vec![0]);
    let larger = input_with_rounds(&transcript, vec![0, 1, 2]);
    let neutral = transcript.track_constant(7_i64).unwrap();
    (&a + &b).unwrap();
    let identity = cache_identity(&transcript);
    for (left, right, expected) in [
        (&a, &neutral, &a), (&neutral, &a, &a), (&a, &a, &a),
        (&a, &equal, &a), (&a, &larger, &larger), (&larger, &a, &larger)
    ] {
        let result = (left + right).unwrap();
        let journal = transcript.inspection.lock().unwrap();
        assert!(Arc::ptr_eq(
            journal[result.origin_id.unwrap()].submitted_rounds.as_ref().unwrap(),
            journal[expected.origin_id.unwrap()].submitted_rounds.as_ref().unwrap()
        ));
        drop(journal);
        assert_eq!(cache_identity(&transcript), identity);
    }
    let no_rounds = (&neutral + &neutral).unwrap();
    assert!(transcript.inspection.lock().unwrap()[no_rounds.origin_id.unwrap()].submitted_rounds.is_none());
    assert_eq!(cache_identity(&transcript), identity);
}

#[test]
fn test_round_union_reentrant_callback() {
    for fail in [false, true] {
        let (transcript, [a, b, c], challenge) = rounds(InspectionMode::Full);
        let protected = (&challenge * &a).unwrap();
        let nested_id = Cell::new(None);
        let nested_journal = RefCell::new(None);
        let nested_identity = Cell::new(None);
        let result = protected.record_binary(&b, OriginOperation::NativeBinary, || {
            assert!(transcript.inspection.try_lock().is_ok());
            let nested = (&protected + &c)?;
            nested_id.set(nested.origin_id);
            nested_identity.set(cache_identity(&transcript));
            *nested_journal.borrow_mut() = Some(transcript.inspection.lock().unwrap().clone());
            if fail {
                Err(TranscriptError::TypeError("native reentrant failure".into()))
            } else {
                Ok(19_i64)
            }
        });
        let nested = nested_journal.into_inner().unwrap();
        let journal = transcript.inspection.lock().unwrap();
        if fail {
            assert_eq!(result.unwrap_err(), TranscriptError::TypeError("native reentrant failure".into()));
            assert_eq!(*journal, nested);
            drop(journal);
            assert_eq!(cache_identity(&transcript), nested_identity.get());
        } else {
            let result = result.unwrap();
            assert_eq!(result.origin_id, Some(nested_id.get().unwrap() + 1));
            assert!(journal.iter().take(nested.len()).eq(nested.iter()));
            assert_eq!(journal[result.origin_id.unwrap()].submitted_rounds.as_deref(), Some([0, 1].as_slice()));
            assert_eq!(journal.round_union.as_ref().unwrap().rounds.as_ref(), &[0, 1]);
        }
    }
}

#[test]
fn test_round_union_concurrent_callbacks() {
    use std::sync::Barrier;

    let (transcript, [a, b, c], challenge) = rounds(InspectionMode::Full);
    let protected = (&challenge * &a).unwrap();
    let before = transcript.inspection.lock().unwrap().clone();
    let barrier = Barrier::new(4);
    let results = std::thread::scope(|scope| {
        let workers: Vec<_> = (0..4).map(|worker| {
            let barrier = &barrier;
            let protected = &protected;
            let other = if worker % 2 == 0 { &b } else { &c };
            scope.spawn(move || {
                protected.zip_map(other, |_, _| {
                    barrier.wait();
                    worker
                }).unwrap()
            })
        }).collect();
        workers.into_iter().map(|worker| worker.join().unwrap()).collect::<Vec<_>>()
    });
    let journal = transcript.inspection.lock().unwrap();
    assert!(journal.iter().take(before.len()).eq(before.iter()));
    assert_eq!(journal.len(), before.len() + 4);
    let mut ids: Vec<_> = results.iter().map(|result| result.origin_id.unwrap()).collect();
    ids.sort_unstable();
    assert_eq!(ids, (before.len()..before.len() + 4).collect::<Vec<_>>());
    for (worker, result) in results.iter().enumerate() {
        assert_eq!(*result.value(), worker);
        let right = if worker % 2 == 0 { &b } else { &c };
        let origin = &journal[result.origin_id.unwrap()];
        assert_eq!(origin.operation, OriginOperation::NativeBinary(protected.origin_id.unwrap(), right.origin_id.unwrap()));
        assert_eq!(origin.submitted_rounds.as_deref(), Some([0, 1 + worker % 2].as_slice()));
        assert_eq!(origin.latest_challenge, Some(2));
    }
    let entry = journal.round_union.as_ref().unwrap();
    assert!([&[0, 1][..], &[0, 2][..]].contains(&entry.rounds.as_ref()));
}

#[test]
fn test_round_union_lifetime() {
    let (transcript, [a, b, _], challenge) = rounds(InspectionMode::Full);
    let protected = (&challenge * &a).unwrap();
    let result = (&protected + &b).unwrap();
    let references = {
        let journal = transcript.inspection.lock().unwrap();
        let entry = journal.round_union.as_ref().unwrap();
        [&entry.left, &entry.right, &entry.rounds].map(Arc::downgrade)
    };
    let inspection = Arc::downgrade(&transcript.inspection);
    drop(transcript);
    assert!(inspection.upgrade().is_none());
    assert!(references.iter().all(|reference| reference.upgrade().is_none()));
    assert_eq!((&protected + &b).unwrap_err(), TranscriptError::InspectionUnavailable);
    assert_eq!((&result + &b).unwrap_err(), TranscriptError::InspectionUnavailable);
}

#[test]
fn test_round_union_disabled() {
    let (transcript, [a, b, c], challenge) = rounds(InspectionMode::Disabled);
    let protected = (&challenge * &a).unwrap();
    let result = (&protected + &b).unwrap();
    let compound = protected.mul_sum(&b, &c).unwrap();
    let journal = transcript.inspection.lock().unwrap();
    assert!(journal.round_union.is_none());
    assert!(journal.is_empty());
    assert_eq!(journal.current.capacity(), 0);
    assert_eq!(journal.chunks.capacity(), 0);
    assert_eq!(result.as_bigint(), Some(&BigInt::from(32)));
    assert_eq!(compound.as_bigint(), Some(&BigInt::from(504)));
    assert!(result.origin_id.is_none());
    assert!(compound.origin_id.is_none());
}

#[test]
fn test_round_union_poisoned_callback() {
    for hit in [false, true] {
        let (transcript, [a, b, c], challenge) = rounds(InspectionMode::Full);
        let protected = (&challenge * &a).unwrap();
        (&protected + &b).unwrap();
        let before = transcript.inspection.lock().unwrap().clone();
        let identity = cache_identity(&transcript);
        let bytes = transcript.transcript_bytes().to_vec();
        let other = if hit { &b } else { &c };
        let result = protected.zip_map(other, |_, _| {
            assert!(catch_unwind(AssertUnwindSafe(|| {
                let _guard = transcript.inspection.lock().unwrap();
                panic!("poison journal during native callback");
            })).is_err());
            19_i64
        });
        assert_eq!(result.unwrap_err(), TranscriptError::InspectionStatePoisoned);
        let journal = transcript.inspection.lock().unwrap_err().into_inner();
        assert_eq!(*journal, before);
        let entry = journal.round_union.as_ref().unwrap();
        assert_eq!(Some([&entry.left, &entry.right, &entry.rounds]
            .map(|rounds| Arc::as_ptr(rounds) as *const usize as usize)), identity);
        assert_eq!(transcript.transcript_bytes(), bytes);
    }
}
