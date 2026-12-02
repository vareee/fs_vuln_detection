use super::*;

fn register_response(
    transcript: &mut TranscriptInspector,
    response: TaggedValue,
    bind: bool
) -> Result<TaggedValue, TranscriptError> {
    if bind {
        transcript.bind_committed_response("commitment", response)
    } else {
        transcript.add_response("response", response)
    }
}

#[test]
fn test_response_identity() {
    for bind in [false, true] {
        let mut transcript = TranscriptInspector::new(b"response-identity");
        let source = transcript.track_constant(Value::int(3)).unwrap();
        let commitment = transcript.add_commitment("commitment", Value::int(7)).unwrap();
        let other = TranscriptInspector::new(b"response-identity");
        let mut foreign = other.track_constant(Value::int(3)).unwrap();
        // a synthetic uuid collision must not identify different journals as one context
        foreign.transcript_id = transcript.transcript_id;
        assert_eq!(foreign.origin_id, source.origin_id);
        let mut expired = {
            let expired_context = TranscriptInspector::new(b"response-identity");
            expired_context.track_constant(Value::int(3)).unwrap()
        };
        expired.transcript_id = transcript.transcript_id;
        assert_eq!(expired.origin_id, source.origin_id);
        assert!(expired.inspection.upgrade().is_none());
        let mut empty = source.clone();
        empty.inspection = Weak::new();
        let mut different_id = source.clone();
        different_id.transcript_id = other.transcript_id;
        assert_ne!(different_id.transcript_id, transcript.transcript_id);

        let before = transcript.inspection.lock().unwrap().clone();
        let bytes = transcript.transcript_bytes().to_vec();
        let metadata = (transcript.index, transcript.round, transcript.elements.len());
        for invalid in [foreign, expired, empty, different_id] {
            assert!(matches!(
                register_response(&mut transcript, invalid, bind),
                Err(TranscriptError::DifferentTranscripts)
            ));
            assert_eq!(*transcript.inspection.lock().unwrap(), before);
            assert_eq!(transcript.transcript_bytes(), bytes);
            assert_eq!((transcript.index, transcript.round, transcript.elements.len()), metadata);
            assert!(!transcript.elements.contains_key("response"));
        }

        let registered = register_response(&mut transcript, source.clone(), bind).unwrap();
        assert_eq!(registered.as_bigint(), source.as_bigint());
        assert!(Weak::ptr_eq(&registered.inspection, &source.inspection));
        let origins = transcript.inspection.lock().unwrap();
        assert_eq!(origins.len(), before.len() + 1);
        assert_eq!(registered.origin_id, Some(before.len()));
        let expected = if bind {
            OriginOperation::CommittedValue {
                commitment: commitment.origin_id.unwrap(), source: source.origin_id
            }
        } else {
            OriginOperation::Registered { element_index: metadata.0, source: source.origin_id }
        };
        assert_eq!(origins[registered.origin_id.unwrap()].operation, expected);
        assert_eq!(other.inspection.lock().unwrap().len(), 1);
        drop(origins);
        drop(transcript);
        assert!(matches!(
            registered.map::<()>(|_| panic!("expired binding ran native code")),
            Err(TranscriptError::InspectionUnavailable)
        ));
    }
}

#[test]
fn test_disabled_response_identity() {
    for bind in [false, true] {
        let other = TranscriptInspector::new(b"disabled-response-identity");
        let foreign = other.track_constant(Value::int(3)).unwrap();
        let expired = {
            let expired_context = TranscriptInspector::new(b"disabled-response-identity");
            expired_context.track_constant(Value::int(3)).unwrap()
        };
        let mut empty = foreign.clone();
        empty.inspection = Weak::new();
        for response in [foreign, expired, empty] {
            let mut transcript = TranscriptInspector::with_mode(
                b"disabled-response-identity", InspectionMode::Disabled
            );
            transcript.add_commitment("commitment", Value::int(7)).unwrap();
            let bytes = transcript.transcript_bytes().to_vec();
            let registered = register_response(&mut transcript, response, bind).unwrap();
            assert_eq!(registered.as_bigint(), Some(&BigInt::from(3)));
            assert_eq!(registered.transcript_id, Uuid::nil());
            assert_eq!(registered.origin_id, None);
            assert!(registered.inspection.upgrade().is_none());
            assert!(transcript.inspection.lock().unwrap().is_empty());
            if bind {
                assert_eq!(transcript.transcript_bytes(), bytes);
            } else {
                assert_ne!(transcript.transcript_bytes(), bytes);
            }
        }
        assert_eq!(other.inspection.lock().unwrap().len(), 1);
    }
}


#[test]
fn test_committed_response_drop_order() {
    use std::cell::Cell;
    use std::rc::Rc;

    #[derive(Debug)]
    struct DropProbe {
        peer: TaggedValue<u32>,
        observed: Rc<Cell<Option<(usize, u32)>>>
    }

    impl Drop for DropProbe {
        fn drop(&mut self) {
            let inspection = self.peer.inspection.upgrade().unwrap();
            let weak_count = Arc::weak_count(&inspection);
            // fail promptly if a rejected binding still holds the journal lock
            drop(inspection.try_lock().expect("binding kept the journal locked during drop"));
            let recorded = self.peer.map(|value| value + 1).unwrap();
            self.observed.set(Some((weak_count, *recorded.value())));
        }
    }

    for label in ["missing", "commitment"] {
        let mut transcript = TranscriptInspector::new(b"committed-response-drop");
        let peer = transcript.track_constant(7_u32).unwrap();
        transcript.add_commitment("commitment", Value::int(7)).unwrap();
        let observed = Rc::new(Cell::new(None));
        // this computation follows the commitment, so the existing label must reject it
        let response = transcript.track_local_value(DropProbe {
            peer: peer.clone(), observed: Rc::clone(&observed)
        }).unwrap();
        let weak_count = Arc::weak_count(&transcript.inspection);
        let before = transcript.inspection.lock().unwrap().clone();
        let bytes = transcript.transcript_bytes().to_vec();
        let error = transcript.bind_committed_response(label, response).unwrap_err();
        if label == "missing" {
            assert!(matches!(error, TranscriptError::UnknownElement(_)));
        } else {
            assert!(matches!(error, TranscriptError::TypeError(_)));
        }
        // the consumed value is dropped while its enclosing tagged value still owns the weak link
        assert_eq!(observed.get(), Some((weak_count, 8)));
        assert_eq!(transcript.transcript_bytes(), bytes);
        let origins = transcript.inspection.lock().unwrap();
        assert_eq!(origins.len(), before.len() + 1);
        assert!(origins.iter().take(before.len()).eq(before.iter()));
        assert_eq!(origins[before.len()].operation, OriginOperation::NativeUnary(peer.origin_id.unwrap()));
    }
}
