use super::*;
use std::cell::Cell;
use std::panic::{AssertUnwindSafe, catch_unwind};

struct Reader {
    calls: usize,
    fail: bool,
    panic: bool,
}

impl TranscriptReader<i64> for Reader {
    type Error = usize;

    fn read(&mut self, _: &str) -> Result<i64, Self::Error> {
        self.calls += 1;
        assert!(!self.panic, "native read panic fixture");
        if std::mem::take(&mut self.fail) {
            Err(self.calls)
        } else {
            Ok(9)
        }
    }
}

fn reader(mode: InspectionMode) -> TranscriptInspector<Reader> {
    TranscriptInspector::with_backend_and_mode((), mode).require_generator(false)
        .initialize("context", 5i64, |_| Ok::<_, usize>(Reader {
            calls: 0, fail: false, panic: false
        })).unwrap().0
}

#[test]
fn native_read_error_preserves_registration() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        for category in [ObjectCategory::Message, ObjectCategory::Commitment, ObjectCategory::Response] {
            let mut transcript = reader(mode);
            transcript.backend.fail = true;
            let before = transcript.inspection.lock().unwrap().clone();
            let position = (transcript.index, transcript.round, transcript.elements.len());
            let result: Result<TaggedValue<i64>, _> = transcript.read("input", category);
            assert!(matches!(result, Err(NativeTranscriptError::Native(1))));
            assert_eq!(transcript.backend.calls, 1);
            assert_eq!(position, (transcript.index, transcript.round, transcript.elements.len()));
            assert_eq!(*transcript.inspection.lock().unwrap(), before);
            assert!(!transcript.elements.contains_key("input"));

            let received: TaggedValue<i64> = transcript.read("input", category).unwrap();
            assert_eq!(received.value(), &9);
            assert_eq!(transcript.backend.calls, 2);
            assert_eq!(transcript.elements["input"].category, category);
            assert_eq!(transcript.index, position.0 + 1);
            assert_eq!(transcript.round, position.1);
            let journal = transcript.inspection.lock().unwrap();
            if mode == InspectionMode::Full {
                assert_eq!(journal.len(), before.len() + 1);
                assert_eq!(journal.labels.len(), before.labels.len() + 1);
                let origin = journal.get(received.origin_id.unwrap()).unwrap();
                assert!(matches!(origin.operation, OriginOperation::Registered { source: None, .. }));
                assert_eq!(origin.latest_challenge, None);
            } else {
                assert_eq!(*journal, before);
                assert!(received.origin_id.is_none());
            }
        }
    }
}

#[test]
fn native_read_checks_poison_before_backend() {
    let mut transcript = reader(InspectionMode::Full);
    let inspection = Arc::clone(&transcript.inspection);
    let before = inspection.lock().unwrap().clone();
    assert!(catch_unwind(|| {
        let _guard = inspection.lock().unwrap();
        panic!("poison fixture");
    }).is_err());
    assert!(matches!(
        transcript.read_message::<i64>("input"),
        Err(NativeTranscriptError::Inspection(TranscriptError::InspectionStatePoisoned))
    ));
    assert_eq!(transcript.backend.calls, 0);
    assert_eq!(transcript.index, 1);
    assert_eq!(transcript.round, 0);
    assert_eq!(*inspection.lock().unwrap_err().into_inner(), before);
}

#[test]
fn native_initialization_checks_poison_before_constructor() {
    let transcript = TranscriptInspector::with_backend(());
    let inspection = Arc::clone(&transcript.inspection);
    assert!(catch_unwind(|| {
        let _guard = inspection.lock().unwrap();
        panic!("poison fixture");
    }).is_err());
    let calls = Cell::new(0);
    let result = transcript.initialize("context", 5i64, |_| {
        calls.set(calls.get() + 1);
        Ok::<_, usize>(())
    });
    assert!(matches!(
        result,
        Err(NativeTranscriptError::Inspection(TranscriptError::InspectionStatePoisoned))
    ));
    assert_eq!(calls.get(), 0);
    assert_eq!(inspection.lock().unwrap_err().into_inner().len(), 0);
}

#[test]
fn native_initialization_error_preserves_empty_journal() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let transcript = TranscriptInspector::with_backend_and_mode((), mode);
        let inspection = Arc::clone(&transcript.inspection);
        let calls = Cell::new(0);
        let result = transcript.initialize("context", 5i64, |_| {
            calls.set(calls.get() + 1);
            Err::<(), _>(17usize)
        });
        assert!(matches!(result, Err(NativeTranscriptError::Native(17))));
        assert_eq!(calls.get(), 1);
        let journal = inspection.lock().unwrap();
        assert_eq!(journal.len(), 0);
        assert!(journal.labels.is_empty());
    }
}

#[test]
fn native_read_panic_keeps_partial_native_state() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let mut transcript = reader(mode);
        transcript.backend.panic = true;
        let inspection = Arc::clone(&transcript.inspection);
        let before = inspection.lock().unwrap().clone();
        assert!(catch_unwind(AssertUnwindSafe(|| {
            let _ = transcript.read_response::<i64>("input");
        })).is_err());
        assert_eq!(transcript.backend.calls, 1);
        assert_eq!(transcript.index, 1);
        assert_eq!(transcript.round, 0);
        assert!(!transcript.elements.contains_key("input"));
        if mode == InspectionMode::Full {
            assert_eq!(*inspection.lock().unwrap_err().into_inner(), before);
            assert!(matches!(
                transcript.read_response::<i64>("input"),
                Err(NativeTranscriptError::Inspection(TranscriptError::InspectionStatePoisoned))
            ));
            assert_eq!(transcript.backend.calls, 1);
        } else {
            assert_eq!(*inspection.lock().unwrap(), before);
            transcript.backend.panic = false;
            assert!(transcript.read_response::<i64>("input").is_ok());
            assert_eq!(transcript.backend.calls, 2);
        }
    }
}

#[test]
fn native_initialization_panic_adds_no_context() {
    let transcript = TranscriptInspector::with_backend(());
    let inspection = Arc::clone(&transcript.inspection);
    let calls = Cell::new(0);
    assert!(catch_unwind(AssertUnwindSafe(|| {
        let _ = transcript.initialize("context", 5i64, |_| -> Result<(), usize> {
            calls.set(calls.get() + 1);
            panic!("native initialization panic fixture");
        });
    })).is_err());
    assert_eq!(calls.get(), 1);
    let journal = inspection.lock().unwrap_err().into_inner();
    assert_eq!(journal.len(), 0);
    assert!(journal.labels.is_empty());
}
