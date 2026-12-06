use super::*;
use std::cell::{Cell, RefCell};
use std::rc::Rc;
use std::panic::{AssertUnwindSafe, catch_unwind};
use num_traits::ToPrimitive;

struct FixedHash;

impl FSHash for FixedHash {
    fn hash(_: &[u8]) -> Vec<u8> {
        vec![7]
    }
}

macro_rules! evaluate {
    ($left:expr, $right:expr, $operation:expr) => {
        match $operation {
            0 => $left + $right,
            1 => $left - $right,
            2 => $left * $right,
            _ => panic!("unknown test operation")
        }
    };
}

fn operate(
    left: TaggedValue<i64>,
    right: TaggedValue<i64>,
    ownership: usize,
    operation: usize
) -> Result<TaggedValue<i64>, TranscriptError> {
    match ownership {
        0 => evaluate!(&left, &right, operation),
        1 => evaluate!(left, &right, operation),
        2 => evaluate!(&left, right, operation),
        3 => evaluate!(left, right, operation),
        _ => panic!("unknown ownership form")
    }
}

fn native(value: TaggedValue) -> TaggedValue<i64> {
    value.map(|value| match value {
        Value::Integer(value) => value.to_i64().unwrap(),
        _ => panic!("integer fixture expected")
    }).unwrap()
}

fn rounds(mode: InspectionMode) -> (TranscriptInspector, TaggedValue<i64>, TaggedValue<i64>, TaggedValue<i64>) {
    let mut transcript = TranscriptInspector::with_mode(b"owned-rounds", mode);
    transcript.add_generator("g", Value::int(2)).unwrap();
    let earlier = transcript.add_message("earlier", Value::int(3)).unwrap();
    transcript.record_challenge::<FixedHash>("e0", &["g", "earlier"], &BigInt::from(97)).unwrap();
    let later = transcript.add_message("later", Value::int(11)).unwrap();
    let challenge = transcript.record_challenge::<FixedHash>(
        "e1", &["g", "earlier", "later"], &BigInt::from(97)
    ).unwrap();
    (transcript, native(earlier), native(later), native(challenge))
}

#[test]
fn test_owned_operation_history() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        for ownership in 0..4 {
            for operation in 0..3 {
                let (transcript, earlier, right, challenge) = rounds(mode);
                let left = (&challenge * &earlier).unwrap();
                let left_id = left.origin_id;
                let right_id = right.origin_id;
                let before = transcript.inspection.lock().unwrap().clone();
                let bytes = transcript.transcript_bytes().to_vec();
                let result = operate(left, right, ownership, operation).unwrap();
                assert_eq!(*result.value(), [32, 10, 231][operation]);
                assert_eq!(transcript.transcript_bytes(), bytes);
                let origins = transcript.inspection.lock().unwrap();
                assert!(origins.iter().take(before.len()).eq(before.iter()));
                if mode == InspectionMode::Full {
                    assert_eq!(origins.len(), before.len() + 1);
                    assert_eq!(result.origin_id, Some(before.len()));
                    let origin = &origins[before.len()];
                    let expected = match operation {
                        0 => OriginOperation::Add(left_id.unwrap(), right_id.unwrap()),
                        1 => OriginOperation::Sub(left_id.unwrap(), right_id.unwrap()),
                        _ => OriginOperation::Mul(left_id.unwrap(), right_id.unwrap())
                    };
                    assert_eq!(origin.operation, expected);
                    assert_eq!(origin.submitted_rounds.as_deref(), Some([0, 1].as_slice()));
                    assert_eq!(origin.latest_challenge, Some(1));
                    assert_eq!(origin.required_challenge_round, 1);
                    assert!(Weak::ptr_eq(&result.inspection, &earlier.inspection));
                } else {
                    assert!(origins.is_empty());
                    assert_eq!(result.origin_id, None);
                    assert_eq!(result.transcript_id, Uuid::nil());
                    assert!(result.inspection.upgrade().is_none());
                }
            }
        }
    }
}

#[test]
fn test_owned_operation_errors() {
    for ownership in 0..4 {
        for operation in 0..3 {
            let (transcript, earlier, later, _) = rounds(InspectionMode::Full);
            let expected = match operation {
                0 => (&earlier + &later).unwrap_err(),
                1 => (&earlier - &later).unwrap_err(),
                _ => (&earlier * &later).unwrap_err()
            };
            assert!(matches!(expected, TranscriptError::SuspiciousCrossRoundInteraction(_, _)));
            let before = transcript.inspection.lock().unwrap().clone();
            let bytes = transcript.transcript_bytes().to_vec();
            assert_eq!(operate(earlier, later, ownership, operation).unwrap_err(), expected);
            assert_eq!(*transcript.inspection.lock().unwrap(), before);
            assert_eq!(transcript.transcript_bytes(), bytes);

            for invalid in 0..4 {
                let first = TranscriptInspector::new(b"owned-context");
                let second = TranscriptInspector::new(b"owned-context");
                let left = first.track_constant(7i64).unwrap();
                let mut right = if invalid <= 1 {
                    second.track_constant(3i64).unwrap()
                } else {
                    first.track_constant(3i64).unwrap()
                };
                let expected = if invalid <= 1 {
                    if invalid == 1 {
                        right.transcript_id = left.transcript_id;
                    }
                    TranscriptError::DifferentTranscripts
                } else {
                    right.origin_id = if invalid == 2 { None } else { Some(usize::MAX) };
                    TranscriptError::InspectionUnavailable
                };
                let before = first.inspection.lock().unwrap().clone();
                assert_eq!(operate(left, right, ownership, operation).unwrap_err(), expected);
                assert_eq!(*first.inspection.lock().unwrap(), before);
            }
        }
    }
}

#[test]
fn test_owned_operation_lifetime() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        for ownership in 0..4 {
            for operation in 0..3 {
                let transcript = TranscriptInspector::with_mode(b"owned-lifetime", mode);
                let left = transcript.track_constant(7i64).unwrap();
                let right = transcript.track_constant(3i64).unwrap();
                drop(transcript);
                let result = operate(left, right, ownership, operation);
                if mode == InspectionMode::Full {
                    assert_eq!(result.unwrap_err(), TranscriptError::InspectionUnavailable);
                } else {
                    assert_eq!(*result.unwrap().value(), [10, 4, 21][operation]);
                }
            }
        }
    }
}

#[test]
fn test_owned_operation_poisoning() {
    for ownership in 0..4 {
        for operation in 0..3 {
            let transcript = TranscriptInspector::new(b"owned-poisoning");
            let left = transcript.track_constant(7i64).unwrap();
            let right = transcript.track_constant(3i64).unwrap();
            let before = transcript.inspection.lock().unwrap().clone();
            assert!(catch_unwind(AssertUnwindSafe(|| {
                let _guard = transcript.inspection.lock().unwrap();
                panic!("test poisoned journal");
            })).is_err());
            assert_eq!(operate(left, right, ownership, operation).unwrap_err(), TranscriptError::InspectionStatePoisoned);
            assert_eq!(*transcript.inspection.lock().unwrap_err().into_inner(), before);
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
enum Event {
    Clone(u8),
    Compute,
    Drop { side: u8, original: bool, links: usize },
}

struct ProbeState {
    transcript: Arc<TranscriptInspector>,
    events: RefCell<Vec<Event>>,
    reenter: Cell<bool>,
    panic: Cell<bool>,
}

struct Probe {
    side: u8,
    value: i64,
    original: bool,
    state: Rc<ProbeState>,
}

impl Clone for Probe {
    fn clone(&self) -> Self {
        self.state.events.borrow_mut().push(Event::Clone(self.side));
        Self { side: self.side, value: self.value, original: false, state: self.state.clone() }
    }
}

impl Drop for Probe {
    fn drop(&mut self) {
        self.state.events.borrow_mut().push(Event::Drop {
            side: self.side,
            original: self.original,
            links: Arc::weak_count(&self.state.transcript.inspection)
        });
    }
}

impl Probe {
    fn compute(self, other: Self, operation: usize) -> i64 {
        self.state.events.borrow_mut().push(Event::Compute);
        // a native operation can reenter the public inspector without holding its journal lock
        assert!(self.state.transcript.inspection.try_lock().is_ok());
        if self.state.reenter.replace(false) {
            self.state.transcript.track_constant(17i64).unwrap();
        }
        assert!(!self.state.panic.get(), "test native panic");
        match operation {
            0 => self.value + other.value,
            1 => self.value - other.value,
            _ => self.value * other.value
        }
    }
}

impl std::ops::Add for Probe {
    type Output = i64;
    fn add(self, other: Self) -> i64 { self.compute(other, 0) }
}
impl std::ops::Sub for Probe {
    type Output = i64;
    fn sub(self, other: Self) -> i64 { self.compute(other, 1) }
}
impl std::ops::Mul for Probe {
    type Output = i64;
    fn mul(self, other: Self) -> i64 { self.compute(other, 2) }
}

fn probes(mode: InspectionMode) -> (Rc<ProbeState>, TaggedValue<Probe>, TaggedValue<Probe>) {
    let state = Rc::new(ProbeState {
        transcript: Arc::new(TranscriptInspector::with_mode(b"owned-native", mode)),
        events: RefCell::new(Vec::new()),
        reenter: Cell::new(false),
        panic: Cell::new(false),
    });
    let left = state.transcript.track_constant(Probe {
        side: 0, value: 7, original: true, state: state.clone()
    }).unwrap();
    let right = state.transcript.track_constant(Probe {
        side: 1, value: 3, original: true, state: state.clone()
    }).unwrap();
    (state, left, right)
}

// these helpers reproduce the old borrowed implementation with the same argument ownership
fn reference_left(left: TaggedValue<Probe>, right: &TaggedValue<Probe>, operation: usize) -> Result<TaggedValue<i64>, TranscriptError> {
    evaluate!(&left, right, operation)
}
fn reference_right(left: &TaggedValue<Probe>, right: TaggedValue<Probe>, operation: usize) -> Result<TaggedValue<i64>, TranscriptError> {
    evaluate!(left, &right, operation)
}
fn reference_both(left: TaggedValue<Probe>, right: TaggedValue<Probe>, operation: usize) -> Result<TaggedValue<i64>, TranscriptError> {
    evaluate!(&left, &right, operation)
}

fn probe_operation(
    left: TaggedValue<Probe>,
    right: TaggedValue<Probe>,
    ownership: usize,
    operation: usize,
    reference: bool
) -> Result<TaggedValue<i64>, TranscriptError> {
    match (reference, ownership) {
        (true, 1) => reference_left(left, &right, operation),
        (true, 2) => reference_right(&left, right, operation),
        (true, 3) => reference_both(left, right, operation),
        (_, 0) => evaluate!(&left, &right, operation),
        (_, 1) => evaluate!(left, &right, operation),
        (_, 2) => evaluate!(&left, right, operation),
        (_, 3) => evaluate!(left, right, operation),
        _ => panic!("unknown ownership form")
    }
}

fn without_link_counts(events: &[Event]) -> Vec<Event> {
    events.iter().cloned().map(|event| match event {
        Event::Drop { side, original, .. } => Event::Drop { side, original, links: 0 },
        event => event
    }).collect()
}

#[test]
fn test_owned_native_evaluation() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        for ownership in 0..4 {
            for operation in 0..3 {
                let (reference, left, right) = probes(mode);
                let expected = probe_operation(left, right, ownership, operation, true).unwrap();
                let (actual, left, right) = probes(mode);
                let result = probe_operation(left, right, ownership, operation, false).unwrap();
                assert_eq!(result.value(), expected.value());
                assert_eq!(without_link_counts(&actual.events.borrow()), without_link_counts(&reference.events.borrow()));
                assert_eq!(*actual.transcript.inspection.lock().unwrap(), *reference.transcript.inspection.lock().unwrap());
                let events = actual.events.borrow();
                assert_eq!(&events[..3], &[Event::Clone(0), Event::Clone(1), Event::Compute]);
                assert_eq!(events.iter().filter(|event| matches!(event, Event::Clone(_))).count(), 2);
            }
        }
    }
}

#[test]
fn test_owned_link_transfer() {
    for ownership in 1..4 {
        for operation in 0..3 {
            let (state, left, right) = probes(InspectionMode::Full);
            assert_eq!(Arc::weak_count(&state.transcript.inspection), 2);
            let result = probe_operation(left, right, ownership, operation, false).unwrap();
            let original_drops: Vec<_> = state.events.borrow().iter().filter_map(|event| match event {
                Event::Drop { original: true, links, .. } => Some(*links),
                _ => None
            }).collect();
            assert_eq!(original_drops.len(), 2);
            // moving the owned service link avoids a transient third weak reference
            assert!(original_drops.iter().all(|count| *count <= 2), "ownership {ownership}: {original_drops:?}");
            assert_eq!(Arc::weak_count(&state.transcript.inspection), 1);
            assert!(Weak::ptr_eq(&result.inspection, &Arc::downgrade(&state.transcript.inspection)));
            drop(result);
            assert_eq!(Arc::weak_count(&state.transcript.inspection), 0);
        }
    }
}

#[test]
fn test_owned_native_reentrancy() {
    for ownership in 0..4 {
        let (state, left, right) = probes(InspectionMode::Full);
        let before = state.transcript.inspection.lock().unwrap().len();
        state.reenter.set(true);
        let result = probe_operation(left, right, ownership, 0, false).unwrap();
        let origins = state.transcript.inspection.lock().unwrap();
        assert_eq!(origins.len(), before + 2);
        assert_eq!(origins[before].operation, OriginOperation::Constant);
        assert_eq!(result.origin_id, Some(before + 1));
        assert_eq!(origins[before + 1].operation, OriginOperation::Add(0, 1));
    }
}

#[test]
fn test_owned_native_panic() {
    for ownership in 0..4 {
        for operation in 0..3 {
            let (state, left, right) = probes(InspectionMode::Full);
            let before = state.transcript.inspection.lock().unwrap().clone();
            state.panic.set(true);
            assert!(catch_unwind(AssertUnwindSafe(|| {
                probe_operation(left, right, ownership, operation, false)
            })).is_err());
            assert_eq!(*state.transcript.inspection.lock().unwrap(), before);
            let left = state.transcript.track_constant(7i64).unwrap();
            let right = state.transcript.track_constant(3i64).unwrap();
            assert_eq!(*operate(left, right, ownership, operation).unwrap().value(), [10, 4, 21][operation]);
        }
    }
}

#[test]
fn test_owned_native_rejection() {
    for ownership in 0..4 {
        for operation in 0..3 {
            for missing_origin in [false, true] {
                let (state, left, mut right) = probes(InspectionMode::Full);
                let expected = if missing_origin {
                    right.origin_id = None;
                    TranscriptError::InspectionUnavailable
                } else {
                    right.transcript_id = Uuid::new_v4();
                    TranscriptError::DifferentTranscripts
                };
                let before = state.transcript.inspection.lock().unwrap().clone();
                let bytes = state.transcript.transcript_bytes().to_vec();
                assert_eq!(probe_operation(left, right, ownership, operation, false).unwrap_err(), expected);
                assert_eq!(*state.transcript.inspection.lock().unwrap(), before);
                assert_eq!(state.transcript.transcript_bytes(), bytes);
                let events = state.events.borrow();
                assert_eq!(events.len(), 2);
                assert!(events.iter().all(|event| matches!(event, Event::Drop { original: true, .. })));
            }
        }
    }
}

#[derive(Clone)]
struct ReleaseInspector {
    value: i64,
    owner: Rc<RefCell<Option<TranscriptInspector>>>,
    calls: Rc<Cell<usize>>,
}

impl ReleaseInspector {
    fn compute(self, other: Self, operation: usize) -> i64 {
        self.calls.set(self.calls.get() + 1);
        assert!(Rc::ptr_eq(&self.owner, &other.owner));
        // the operation's temporary strong reference must keep its journal alive through append
        assert!(self.owner.as_ref().borrow().is_some());
        drop(self.owner.as_ref().borrow_mut().take());
        match operation {
            0 => self.value + other.value,
            1 => self.value - other.value,
            _ => self.value * other.value
        }
    }
}

impl std::ops::Add for ReleaseInspector {
    type Output = i64;
    fn add(self, other: Self) -> i64 { self.compute(other, 0) }
}
impl std::ops::Sub for ReleaseInspector {
    type Output = i64;
    fn sub(self, other: Self) -> i64 { self.compute(other, 1) }
}
impl std::ops::Mul for ReleaseInspector {
    type Output = i64;
    fn mul(self, other: Self) -> i64 { self.compute(other, 2) }
}

#[test]
fn test_owned_native_releases_inspector() {
    for ownership in 0..4 {
        for operation in 0..3 {
            let owner = Rc::new(RefCell::new(Some(TranscriptInspector::new(b"released-in-native"))));
            let calls = Rc::new(Cell::new(0));
            let (left, right) = {
                let borrowed = owner.as_ref().borrow();
                let transcript = borrowed.as_ref().unwrap();
                let left = transcript.track_constant(ReleaseInspector {
                    value: 7, owner: owner.clone(), calls: calls.clone()
                }).unwrap();
                let right = transcript.track_constant(ReleaseInspector {
                    value: 3, owner: owner.clone(), calls: calls.clone()
                }).unwrap();
                (left, right)
            };
            let result = match ownership {
                0 => evaluate!(&left, &right, operation),
                1 => evaluate!(left, &right, operation),
                2 => evaluate!(&left, right, operation),
                _ => evaluate!(left, right, operation)
            }.unwrap();
            assert_eq!(calls.get(), 1);
            assert!(owner.as_ref().borrow().is_none());
            assert_eq!(*result.value(), [10, 4, 21][operation]);
            assert_eq!(result.origin_id, Some(2));
            assert!(result.inspection.upgrade().is_none());
            assert_eq!((&result + &result).unwrap_err(), TranscriptError::InspectionUnavailable);
        }
    }
}

#[test]
fn test_native_callback_poisoning() {
    let transcript = TranscriptInspector::new(b"native-callback-poisoning");
    let left = transcript.track_constant(7_i64).unwrap();
    let right = transcript.track_constant(3_i64).unwrap();
    let before = transcript.inspection.lock().unwrap().clone();
    let bytes = transcript.transcript_bytes().to_vec();
    let calls = Cell::new(0);
    let result = left.zip_map(&right, |a, b| {
        calls.set(calls.get() + 1);
        assert!(catch_unwind(AssertUnwindSafe(|| {
            let _guard = transcript.inspection.lock().unwrap();
            panic!("poison journal during native callback");
        })).is_err());
        a + b
    });
    assert_eq!(calls.get(), 1);
    assert_eq!(result.unwrap_err(), TranscriptError::InspectionStatePoisoned);
    let journal = transcript.inspection.lock().unwrap_err().into_inner();
    assert_eq!(*journal, before);
    assert_eq!(transcript.transcript_bytes(), bytes);
}
