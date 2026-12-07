use super::*;
use num_traits::ToPrimitive;
use std::cell::{Cell, RefCell};
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::rc::Rc;

struct FixedHash;

impl FSHash for FixedHash {
    fn hash(_: &[u8]) -> Vec<u8> {
        vec![7]
    }
}

fn native(value: TaggedValue) -> TaggedValue<i64> {
    value.map(|value| match value {
        Value::Integer(value) => value.to_i64().unwrap(),
        _ => panic!("integer fixture expected")
    }).unwrap()
}

fn rounds(mode: InspectionMode) -> (TranscriptInspector, TaggedValue<i64>, TaggedValue<i64>, TaggedValue<i64>) {
    let mut transcript = TranscriptInspector::with_mode(b"inspector-access", mode);
    transcript.add_generator("g", Value::int(2)).unwrap();
    let earlier = transcript.add_message("earlier", Value::int(3)).unwrap();
    transcript.record_challenge::<FixedHash>("e0", &["g", "earlier"], &BigInt::from(97)).unwrap();
    let later = transcript.add_message("later", Value::int(11)).unwrap();
    let challenge = transcript.record_challenge::<FixedHash>(
        "e1", &["g", "earlier", "later"], &BigInt::from(97)
    ).unwrap();
    (transcript, native(earlier), native(later), native(challenge))
}

fn mapped<T, U>(
    inspector: &TranscriptInspector,
    input: &TaggedValue<T>,
    optimized: bool,
    compute: impl FnOnce(&T) -> U
) -> Result<TaggedValue<U>, TranscriptError> {
    if optimized { input.map_with_inspector(inspector, compute) } else { input.map(compute) }
}

fn binary(
    inspector: &TranscriptInspector,
    left: &TaggedValue<i64>,
    right: TaggedValue<i64>,
    optimized: bool,
    multiply: bool
) -> Result<TaggedValue<i64>, TranscriptError> {
    match (optimized, multiply) {
        (true, false) => left.add_with_inspector(inspector, right),
        (true, true) => left.mul_with_inspector(inspector, right),
        (false, false) => left + right,
        (false, true) => left * right,
    }
}

fn difference(
    inspector: &TranscriptInspector,
    left: &TaggedValue<i64>,
    right: &TaggedValue<i64>,
    factor: &TaggedValue<i64>,
    optimized: bool
) -> Result<TaggedValue<i64>, TranscriptError> {
    if optimized { left.sub_mul_with_inspector(inspector, right, factor) }
    else { left.sub_mul(right, factor) }
}

fn chain(mode: InspectionMode, optimized: bool, foreign_hint: bool) -> (Vec<i64>, OriginJournal, Vec<u8>) {
    let (transcript, earlier, later, challenge) = rounds(mode);
    let foreign = TranscriptInspector::with_mode(b"unused-hint", InspectionMode::Full);
    let inspector = if foreign_hint { &foreign } else { &transcript };
    if mode == InspectionMode::Full {
        while transcript.inspection.lock().unwrap().len() < JOURNAL_CHUNK_SIZE - 12 {
            transcript.track_constant(0i64).unwrap();
        }
    }
    let before = transcript.inspection.lock().unwrap().clone();
    let bytes = transcript.transcript_bytes().to_vec();
    let position = (transcript.index, transcript.round, transcript.elements.len());
    let rows = mapped(inspector, &earlier, optimized, |value| (0..8).map(|i| value + i).collect::<Vec<_>>()).unwrap();
    let inverse = mapped(inspector, &challenge, optimized, |_| (1..=8).collect::<Vec<i64>>()).unwrap();
    let weighted = binary(inspector, &challenge, later, optimized, true).unwrap();
    let mut accumulated: Vec<_> = (0..8).map(|_| transcript.track_constant(0i64).unwrap()).collect();
    for point in 0..3 {
        for (row, value) in accumulated.iter_mut().enumerate() {
            let item = mapped(inspector, &rows, optimized, |values| values[row]).unwrap();
            let item = if point == 0 { item } else {
                binary(inspector, &challenge, item, optimized, true).unwrap()
            };
            let scale = mapped(inspector, &inverse, optimized, |values| values[row]).unwrap();
            let contribution = difference(inspector, &weighted, &item, &scale, optimized).unwrap();
            *value = binary(inspector, value, contribution, optimized, false).unwrap();
        }
    }
    let journal = transcript.inspection.lock().unwrap().clone();
    assert!(journal.iter().take(before.len()).eq(before.iter()));
    assert_eq!(transcript.transcript_bytes(), bytes);
    assert_eq!((transcript.index, transcript.round, transcript.elements.len()), position);
    assert!(foreign.inspection.lock().unwrap().is_empty());
    if mode == InspectionMode::Disabled {
        assert!(journal.is_empty());
        assert!(accumulated.iter().all(|value| value.origin_id.is_none() && value.transcript_id.is_nil()));
    } else {
        assert!(journal.len() > JOURNAL_CHUNK_SIZE);
        assert!(accumulated.iter().all(|value| Weak::ptr_eq(&value.inspection, &earlier.inspection)));
    }
    (accumulated.iter().map(|value| *value.value()).collect(), journal, bytes)
}

#[test]
fn test_inspector_history() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let expected = chain(mode, false, false);
        assert_eq!(chain(mode, true, false), expected);
        assert_eq!(chain(mode, true, true), expected);
    }
}

#[test]
fn test_inspector_errors() {
    let (transcript, earlier, later, challenge) = rounds(InspectionMode::Full);
    let before = transcript.inspection.lock().unwrap().clone();
    for multiply in [false, true] {
        let expected = binary(&transcript, &earlier, later.clone(), false, multiply).unwrap_err();
        assert!(matches!(expected, TranscriptError::SuspiciousCrossRoundInteraction(_, _)));
        assert_eq!(binary(&transcript, &earlier, later.clone(), true, multiply).unwrap_err(), expected);
    }
    let expected = difference(&transcript, &earlier, &later, &earlier, false).unwrap_err();
    assert_eq!(difference(&transcript, &earlier, &later, &earlier, true).unwrap_err(), expected);
    assert_eq!(*transcript.inspection.lock().unwrap(), before);

    let foreign = TranscriptInspector::new(b"foreign-access");
    for invalid in 0..4 {
        let mut wrong = if invalid < 2 { foreign.track_constant(5i64).unwrap() } else { earlier.clone() };
        match invalid {
            1 => wrong.transcript_id = earlier.transcript_id,
            2 => wrong.origin_id = None,
            3 => wrong.origin_id = Some(usize::MAX),
            _ => {}
        }
        let before = transcript.inspection.lock().unwrap().clone();
        let foreign_before = foreign.inspection.lock().unwrap().clone();
        for multiply in [false, true] {
            let expected = binary(&transcript, &earlier, wrong.clone(), false, multiply).unwrap_err();
            assert_eq!(binary(&transcript, &earlier, wrong.clone(), true, multiply).unwrap_err(), expected);
        }
        for (left, second, factor) in [(&wrong, &earlier, &challenge), (&earlier, &wrong, &challenge), (&earlier, &challenge, &wrong)] {
            let expected = difference(&transcript, left, second, factor, false).unwrap_err();
            assert_eq!(difference(&transcript, left, second, factor, true).unwrap_err(), expected);
        }
        if invalid >= 2 {
            let calls = Cell::new(0);
            let expected = mapped(&transcript, &wrong, false, |value| { calls.set(1); *value }).unwrap_err();
            assert_eq!(mapped(&transcript, &wrong, true, |value| { calls.set(1); *value }).unwrap_err(), expected);
            assert_eq!(calls.get(), 0);
        }
        assert_eq!(*transcript.inspection.lock().unwrap(), before);
        assert_eq!(*foreign.inspection.lock().unwrap(), foreign_before);
    }
}

#[test]
fn test_inspector_error_prefix() {
    fn run(optimized: bool) -> (TranscriptError, OriginJournal, Vec<u8>) {
        let (transcript, earlier, later, _) = rounds(InspectionMode::Full);
        let first = mapped(&transcript, &earlier, optimized, |value| value + 1).unwrap();
        let second = mapped(&transcript, &later, optimized, |value| value + 2).unwrap();
        let before = transcript.inspection.lock().unwrap().clone();
        let error = binary(&transcript, &first, second, optimized, false).unwrap_err();
        let journal = transcript.inspection.lock().unwrap().clone();
        assert_eq!(journal, before);
        (error, journal, transcript.transcript_bytes().to_vec())
    }
    assert_eq!(run(true), run(false));
}

#[test]
fn test_inspector_disabled_fallback() {
    for hint_mode in [InspectionMode::Full, InspectionMode::Disabled] {
        let hint = TranscriptInspector::with_mode(b"hint", hint_mode);
        let full = TranscriptInspector::new(b"source-full");
        let disabled = TranscriptInspector::with_mode(b"source-disabled", InspectionMode::Disabled);
        let full_left = full.track_constant(3i64).unwrap();
        let full_right = full.track_constant(5i64).unwrap();
        let disabled_left = disabled.track_constant(7i64).unwrap();
        let disabled_right = disabled.track_constant(11i64).unwrap();
        for (left, right) in [(&full_left, &disabled_right), (&disabled_left, &full_right)] {
            for multiply in [false, true] {
                assert_eq!(binary(&hint, left, right.clone(), true, multiply).unwrap_err(), TranscriptError::DifferentTranscripts);
            }
            assert_eq!(difference(&hint, left, right, left, true).unwrap_err(), TranscriptError::DifferentTranscripts);
        }
        // a hint never authorizes or replaces the actual operand journal
        let before = hint.inspection.lock().unwrap().clone();
        let foreign = mapped(&hint, &full_left, true, |value| value + 1).unwrap();
        assert_eq!(*foreign.value(), 4);
        assert!(Weak::ptr_eq(&foreign.inspection, &full_left.inspection));
        assert_eq!(*hint.inspection.lock().unwrap(), before);
        drop(full);
        assert_eq!(mapped(&hint, &full_left, true, |_| panic!("expired input ran callback")).unwrap_err(), TranscriptError::InspectionUnavailable);
        assert_eq!(binary(&hint, &full_left, full_right, true, false).unwrap_err(), TranscriptError::InspectionUnavailable);
        drop(disabled);
        assert_eq!(*binary(&hint, &disabled_left, disabled_right, true, false).unwrap().value(), 18);
    }
}

#[test]
fn test_inspector_reentrancy() {
    for optimized in [false, true] {
        let transcript = TranscriptInspector::new(b"access-reentry");
        let value = transcript.track_constant(3i64).unwrap();
        let before = transcript.inspection.lock().unwrap().len();
        let owners = Arc::strong_count(&transcript.inspection);
        let result = mapped(&transcript, &value, optimized, |value| {
            assert_eq!(Arc::strong_count(&transcript.inspection), owners + usize::from(!optimized));
            transcript.track_constant(5i64).unwrap();
            value + 1
        }).unwrap();
        assert_eq!(Arc::strong_count(&transcript.inspection), owners);
        let journal = transcript.inspection.lock().unwrap();
        assert_eq!(journal.len(), before + 2);
        assert_eq!(journal[before].operation, OriginOperation::Constant);
        assert_eq!(result.origin_id, Some(before + 1));
        assert_eq!(journal[before + 1].operation, OriginOperation::NativeUnary(value.origin_id.unwrap()));
    }
}

#[test]
fn test_inspector_panic() {
    for optimized in [false, true] {
        let transcript = TranscriptInspector::new(b"access-panic");
        let value = transcript.track_constant(3i64).unwrap();
        let before = transcript.inspection.lock().unwrap().clone();
        assert!(catch_unwind(AssertUnwindSafe(|| {
            mapped::<_, ()>(&transcript, &value, optimized, |_| panic!("native callback failed"))
        })).is_err());
        assert_eq!(*transcript.inspection.lock().unwrap(), before);
        assert_eq!(*mapped(&transcript, &value, optimized, |value| value + 1).unwrap().value(), 4);
    }
}

#[test]
fn test_inspector_poisoning() {
    for optimized in [false, true] {
        for during_callback in [false, true] {
            let transcript = TranscriptInspector::new(b"access-poison");
            let value = transcript.track_constant(3i64).unwrap();
            let before = transcript.inspection.lock().unwrap().clone();
            let poison = || {
                assert!(catch_unwind(AssertUnwindSafe(|| {
                    let _guard = transcript.inspection.lock().unwrap();
                    panic!("poison journal")
                })).is_err());
            };
            let calls = Cell::new(0);
            if !during_callback { poison(); }
            let result = mapped(&transcript, &value, optimized, |value| {
                calls.set(calls.get() + 1);
                poison();
                value + 1
            });
            assert_eq!(result.unwrap_err(), TranscriptError::InspectionStatePoisoned);
            assert_eq!(calls.get(), usize::from(during_callback));
            assert_eq!(*transcript.inspection.lock().unwrap_err().into_inner(), before);
            for multiply in [false, true] {
                assert_eq!(binary(&transcript, &value, value.clone(), optimized, multiply).unwrap_err(), TranscriptError::InspectionStatePoisoned);
            }
            assert_eq!(difference(&transcript, &value, &value, &value, optimized).unwrap_err(), TranscriptError::InspectionStatePoisoned);
        }
    }
}

#[test]
fn test_inspector_release() {
    for optimized in [false, true] {
        let hint = TranscriptInspector::new(b"release-hint");
        let owner = RefCell::new(Some(TranscriptInspector::new(b"release-owner")));
        let input = owner.borrow().as_ref().unwrap().track_constant(3i64).unwrap();
        let result = mapped(&hint, &input, optimized, |value| {
            drop(owner.borrow_mut().take());
            value + 1
        }).unwrap();
        assert_eq!(*result.value(), 4);
        assert_eq!(result.origin_id, Some(1));
        assert!(result.inspection.upgrade().is_none());
        assert_eq!(mapped(&hint, &result, optimized, |_| panic!("expired result ran callback")).unwrap_err(), TranscriptError::InspectionUnavailable);
    }
}

type Events = Vec<(&'static str, &'static str, bool)>;
type NativeResult = (Result<i64, TranscriptError>, Events, OriginJournal);

#[derive(Debug)]
struct Probe {
    value: i64,
    name: &'static str,
    original: bool,
    events: Rc<RefCell<Events>>,
}

impl Clone for Probe {
    fn clone(&self) -> Self {
        self.events.borrow_mut().push(("clone", self.name, self.original));
        Self { value: self.value, name: self.name, original: false, events: self.events.clone() }
    }
}

impl Drop for Probe {
    fn drop(&mut self) {
        self.events.borrow_mut().push(("drop", self.name, self.original));
    }
}

impl Probe {
    fn compute(self, other: Self, operation: &'static str) -> Self {
        self.events.borrow_mut().push((operation, self.name, false));
        let value = match operation {
            "add" => self.value + other.value,
            "sub" => self.value - other.value,
            _ => self.value * other.value,
        };
        Self { value, name: "result", original: false, events: self.events.clone() }
    }
}

impl std::ops::Add for Probe {
    type Output = Self;
    fn add(self, other: Self) -> Self { self.compute(other, "add") }
}
impl std::ops::Sub for Probe {
    type Output = Self;
    fn sub(self, other: Self) -> Self { self.compute(other, "sub") }
}
impl std::ops::Mul for Probe {
    type Output = Self;
    fn mul(self, other: Self) -> Self { self.compute(other, "mul") }
}

#[test]
fn test_inspector_native_evaluation() {
    fn run(mode: InspectionMode, optimized: bool, operation: usize, foreign: bool) -> NativeResult {
        let transcript = TranscriptInspector::with_mode(b"native-order", mode);
        let other = TranscriptInspector::new(b"foreign-native-order");
        let events = Rc::new(RefCell::new(Vec::new()));
        let make = |name, value| Probe { value, name, original: true, events: events.clone() };
        let left = transcript.track_constant(make("left", 7)).unwrap();
        let right = if foreign { other.track_constant(make("right", 3)).unwrap() }
            else { transcript.track_constant(make("right", 3)).unwrap() };
        let factor = transcript.track_constant(make("factor", 2)).unwrap();
        let result = match (optimized, operation) {
            (true, 0) => left.add_with_inspector(&transcript, right),
            (true, 1) => left.mul_with_inspector(&transcript, right),
            (true, _) => left.sub_mul_with_inspector(&transcript, &right, &factor),
            (false, 0) => &left + right,
            (false, 1) => &left * right,
            (false, _) => left.sub_mul(&right, &factor),
        };
        let result = result.map(|value| value.value().value);
        let journal = transcript.inspection.lock().unwrap().clone();
        let recorded = events.as_ref().borrow().clone();
        (result, recorded, journal)
    }
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        for operation in 0..3 {
            for foreign in [false, true] {
                assert_eq!(run(mode, true, operation, foreign), run(mode, false, operation, foreign));
            }
        }
    }
}
