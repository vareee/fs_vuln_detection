use super::*;
use num_traits::ToPrimitive;
use std::cell::{Cell, RefCell};
use std::panic::{AssertUnwindSafe, catch_unwind};
use std::rc::Rc;

struct FixedHash;

impl FSHash for FixedHash {
    fn hash(_: &[u8]) -> Vec<u8> { vec![7] }
}

fn integer(value: TaggedValue) -> TaggedValue<i64> {
    value.map(|value| match value {
        Value::Integer(value) => value.to_i64().unwrap(),
        _ => panic!("integer fixture expected")
    }).unwrap()
}

type RoundInputs = (TranscriptInspector, TaggedValue<i64>, TaggedValue<i64>, TaggedValue<i64>, TaggedValue<i64>);

fn rounds(mode: InspectionMode) -> RoundInputs {
    let mut transcript = TranscriptInspector::with_mode(b"fri-inspector-access", mode);
    transcript.add_generator("g", Value::int(2)).unwrap();
    let earlier = transcript.add_message("earlier", Value::int(3)).unwrap();
    let old_beta = transcript.record_challenge::<FixedHash>(
        "old_beta", &["g", "earlier"], &BigInt::from(97)
    ).unwrap();
    let later = transcript.add_message("later", Value::int(11)).unwrap();
    let beta = transcript.record_challenge::<FixedHash>(
        "beta", &["g", "earlier", "later"], &BigInt::from(97)
    ).unwrap();
    (transcript, integer(earlier), integer(later), integer(old_beta), integer(beta))
}

// preserve the original expression's temporaries, ownership and six separate journal records
fn fold(
    inspector: &TranscriptInspector,
    lo: &TaggedValue<i64>,
    hi: &TaggedValue<i64>,
    beta: &TaggedValue<i64>,
    factor: &TaggedValue<i64>,
    optimized: bool
) -> Result<TaggedValue<i64>, TranscriptError> {
    if optimized {
        let even = inspector.add_values(lo, hi)?.map_with_inspector(inspector, |value| value / 2)?;
        let odd = inspector.mul_values(inspector.mul_values(inspector.sub_values(lo, hi)?, beta)?, factor);
        inspector.add_values(even, odd?)
    } else {
        let even = (lo + hi)?.map(|value| value / 2)?;
        let odd = ((lo - hi)? * beta)? * factor;
        even + odd?
    }
}

#[test]
fn test_fri_inspector_history() {
    fn run(mode: InspectionMode, optimized: bool, foreign_hint: bool) -> (Vec<i64>, OriginJournal, Vec<u8>) {
        let (transcript, _, later, _, beta) = rounds(mode);
        let hint = TranscriptInspector::new(b"unused-fri-hint");
        let inspector = if foreign_hint { &hint } else { &transcript };
        let mut beta = beta.map(|_| 1i64).unwrap();
        let factor = transcript.track_constant(0i64).unwrap();
        let mut values = (0..16).map(|i| later.map(|value| value + i).unwrap()).collect::<Vec<_>>();
        if mode == InspectionMode::Full {
            while transcript.inspection.lock().unwrap().len() < JOURNAL_CHUNK_SIZE - 3 {
                transcript.track_constant(0i64).unwrap();
            }
        }
        let before = transcript.inspection.lock().unwrap().clone();
        let bytes = transcript.transcript_bytes().to_vec();
        let position = (transcript.index, transcript.round, transcript.elements.len());
        for round in 0..4 {
            values = values.chunks_exact(2).map(|pair| {
                let begin = transcript.inspection.lock().unwrap().len();
                let result = fold(inspector, &pair[0], &pair[1], &beta, &factor, optimized).unwrap();
                if mode == InspectionMode::Full {
                    let lo = pair[0].origin_id.unwrap();
                    let hi = pair[1].origin_id.unwrap();
                    let expected = [
                        OriginOperation::Add(lo, hi),
                        OriginOperation::NativeUnary(begin),
                        OriginOperation::Sub(lo, hi),
                        OriginOperation::Mul(begin + 2, beta.origin_id.unwrap()),
                        OriginOperation::Mul(begin + 3, factor.origin_id.unwrap()),
                        OriginOperation::Add(begin + 1, begin + 4)
                    ];
                    let journal = transcript.inspection.lock().unwrap();
                    assert_eq!(journal.len(), begin + expected.len());
                    for (offset, operation) in expected.iter().enumerate() {
                        assert_eq!(&journal[begin + offset].operation, operation);
                    }
                    assert_eq!(result.origin_id, Some(begin + 5));
                }
                result
            }).collect();
            if round < 3 {
                beta = if optimized { beta.map_with_inspector(inspector, |value| value * value) }
                    else { beta.map(|value| value * value) }.unwrap();
            }
        }
        let journal = transcript.inspection.lock().unwrap().clone();
        assert!(journal.iter().take(before.len()).eq(before.iter()));
        assert_eq!(transcript.transcript_bytes(), bytes);
        assert_eq!((transcript.index, transcript.round, transcript.elements.len()), position);
        assert!(hint.inspection.lock().unwrap().is_empty());
        if mode == InspectionMode::Full { assert!(journal.len() > JOURNAL_CHUNK_SIZE); }
        else { assert!(journal.is_empty()); }
        (values.iter().map(|value| *value.value()).collect(), journal, bytes)
    }
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        assert_eq!(run(mode, true, false), run(mode, false, false));
        assert_eq!(run(mode, true, true), run(mode, false, false));
    }
}

#[test]
fn test_fri_inspector_error_prefix() {
    fn run(optimized: bool, fault: usize, foreign_hint: bool) -> (TranscriptError, OriginJournal, Vec<u8>) {
        let (transcript, earlier, later, old_beta, beta) = rounds(InspectionMode::Full);
        let foreign = TranscriptInspector::new(b"foreign-fri");
        let mut lo = earlier.clone();
        let mut hi = earlier.map(|value| value + 2).unwrap();
        let mut beta = beta;
        let mut factor = transcript.track_constant(2i64).unwrap();
        let expected_prefix = match fault {
            0 => { hi = later.clone(); 0 },
            1 => { beta = foreign.track_constant(7i64).unwrap(); 3 },
            2 => { factor = foreign.track_constant(2i64).unwrap(); 4 },
            3 => { beta = later.clone(); 3 },
            4 => { beta = old_beta; factor = later.clone(); 4 },
            5 => { lo.origin_id = None; 0 },
            6 => { beta.origin_id = None; 3 },
            7 => { factor.origin_id = Some(usize::MAX); 4 },
            8 => { hi = foreign.track_constant(5i64).unwrap(); hi.transcript_id = lo.transcript_id; 0 },
            _ => panic!("unknown fault")
        };
        let before = transcript.inspection.lock().unwrap().clone();
        let foreign_before = foreign.inspection.lock().unwrap().clone();
        let hint = if foreign_hint { &foreign } else { &transcript };
        let error = fold(hint, &lo, &hi, &beta, &factor, optimized).unwrap_err();
        let journal = transcript.inspection.lock().unwrap().clone();
        assert_eq!(journal.len(), before.len() + expected_prefix, "fault {fault}");
        assert!(journal.iter().take(before.len()).eq(before.iter()));
        assert_eq!(*foreign.inspection.lock().unwrap(), foreign_before);
        (error, journal, transcript.transcript_bytes().to_vec())
    }
    for fault in 0..9 {
        assert_eq!(run(true, fault, false), run(false, fault, false), "fault {fault}");
        assert_eq!(run(true, fault, true), run(false, fault, false), "foreign hint, fault {fault}");
    }
}

macro_rules! evaluate {
    ($inspector:expr, $left:expr, $right:expr, $operation:expr, $optimized:expr) => {
        match ($optimized, $operation) {
            (true, 0) => $inspector.add_values($left, $right),
            (true, 1) => $inspector.sub_values($left, $right),
            (true, _) => $inspector.mul_values($left, $right),
            (false, 0) => $left + $right,
            (false, 1) => $left - $right,
            (false, _) => $left * $right,
        }
    };
}

macro_rules! ownership {
    ($inspector:expr, $left:expr, $right:expr, $operation:expr, $optimized:expr, $ownership:expr) => {
        match $ownership {
            0 => evaluate!($inspector, &$left, &$right, $operation, $optimized),
            1 => evaluate!($inspector, $left, &$right, $operation, $optimized),
            2 => evaluate!($inspector, &$left, $right, $operation, $optimized),
            3 => evaluate!($inspector, $left, $right, $operation, $optimized),
            _ => panic!("unknown ownership")
        }
    };
}

#[derive(Debug, Clone, PartialEq, Eq)]
enum Event {
    Clone(u8),
    Compute(&'static str),
    Drop { side: u8, original: bool, links: usize },
}

struct State {
    transcript: TranscriptInspector,
    events: RefCell<Vec<Event>>,
    action: Cell<usize>,
    expected_owners: usize,
}

struct Probe {
    state: Rc<State>,
    side: u8,
    original: bool,
    value: i64,
}

impl Clone for Probe {
    fn clone(&self) -> Self {
        self.state.events.borrow_mut().push(Event::Clone(self.side));
        Self { state: self.state.clone(), side: self.side, original: false, value: self.value }
    }
}

impl Drop for Probe {
    fn drop(&mut self) {
        self.state.events.borrow_mut().push(Event::Drop {
            side: self.side, original: self.original,
            links: Arc::weak_count(&self.state.transcript.inspection)
        });
    }
}

impl Probe {
    fn compute(self, other: Self, operation: &'static str) -> i64 {
        self.state.events.borrow_mut().push(Event::Compute(operation));
        assert!(self.state.transcript.inspection.try_lock().is_ok());
        assert_eq!(Arc::strong_count(&self.state.transcript.inspection), self.state.expected_owners);
        match self.state.action.replace(0) {
            1 => { self.state.transcript.track_constant(17i64).unwrap(); },
            2 => panic!("native arithmetic panic"),
            3 => {
                assert!(catch_unwind(AssertUnwindSafe(|| {
                    let _guard = self.state.transcript.inspection.lock().unwrap();
                    panic!("poison during native arithmetic");
                })).is_err());
            }
            _ => {}
        }
        match operation { "add" => self.value + other.value, "sub" => self.value - other.value, _ => self.value * other.value }
    }
}

impl std::ops::Add for Probe {
    type Output = i64;
    fn add(self, other: Self) -> i64 { self.compute(other, "add") }
}
impl std::ops::Sub for Probe {
    type Output = i64;
    fn sub(self, other: Self) -> i64 { self.compute(other, "sub") }
}
impl std::ops::Mul for Probe {
    type Output = i64;
    fn mul(self, other: Self) -> i64 { self.compute(other, "mul") }
}

type NativeRun = (Result<i64, TranscriptError>, Vec<Event>, OriginJournal);

fn run_native(
    optimized: bool,
    mode: InspectionMode,
    operation: usize,
    ownership: usize,
    foreign_hint: bool,
    action: usize
) -> NativeRun {
    let state = Rc::new(State {
        transcript: TranscriptInspector::with_mode(b"fri-native-order", mode),
        events: RefCell::new(Vec::new()), action: Cell::new(action),
        expected_owners: 1 + usize::from(mode == InspectionMode::Full && (!optimized || foreign_hint)),
    });
    let foreign = TranscriptInspector::new(b"fri-native-hint");
    let make = |side, value| Probe { state: state.clone(), side, original: true, value };
    let left = state.transcript.track_constant(make(0, 7)).unwrap();
    let right = state.transcript.track_constant(make(1, 3)).unwrap();
    let inspector = if foreign_hint { &foreign } else { &state.transcript };
    let result = catch_unwind(AssertUnwindSafe(|| {
        ownership!(inspector, left, right, operation, optimized, ownership)
    }));
    let result = match result {
        Ok(result) => result.map(|value| *value.value()),
        Err(payload) => {
            assert_eq!(action, 2);
            let message = payload.downcast_ref::<&str>().copied()
                .or_else(|| payload.downcast_ref::<String>().map(String::as_str));
            assert_eq!(message, Some("native arithmetic panic"));
            Err(TranscriptError::TypeError("caught native panic".into()))
        }
    };
    let journal = state.transcript.inspection.lock().unwrap_or_else(|error| error.into_inner()).clone();
    if mode == InspectionMode::Full {
        assert_eq!(journal.len(), if action == 1 { 4 } else if action == 2 || action == 3 { 2 } else { 3 });
    } else { assert!(journal.is_empty()); }
    assert!(foreign.inspection.lock().unwrap().is_empty());
    let events = state.events.borrow().clone();
    (result, events, journal)
}

#[test]
fn test_fri_inspector_native_ownership() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        for operation in 0..3 {
            for ownership in 0..4 {
                for foreign_hint in [false, true] {
                    assert_eq!(run_native(true, mode, operation, ownership, foreign_hint, 0),
                        run_native(false, mode, operation, ownership, foreign_hint, 0));
                }
            }
        }
    }
}

#[test]
fn test_fri_inspector_native_callbacks() {
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        for operation in 0..3 {
            for ownership in 0..4 {
                for action in 1..=3 {
                    assert_eq!(run_native(true, mode, operation, ownership, false, action),
                        run_native(false, mode, operation, ownership, false, action));
                }
            }
        }
    }
}

#[test]
fn test_fri_inspector_legacy_ownership() {
    fn run(mode: InspectionMode, optimized: bool, operation: usize, ownership: usize, invalid: bool) -> (Result<Value, TranscriptError>, OriginJournal) {
        let transcript = TranscriptInspector::with_mode(b"fri-legacy", mode);
        let left = transcript.track_constant(Value::int(7)).unwrap();
        let right = transcript.track_constant(if invalid {
            Value::Point(ProjectivePoint::GENERATOR)
        } else { Value::int(3) }).unwrap();
        let result = ownership!(&transcript, left, right, operation, optimized, ownership)
            .map(TaggedValue::into_value);
        let journal = transcript.inspection.lock().unwrap().clone();
        (result, journal)
    }
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        for operation in 0..3 {
            for ownership in 0..4 {
                for invalid in [false, true] {
                    assert_eq!(run(mode, true, operation, ownership, invalid), run(mode, false, operation, ownership, invalid));
                }
            }
        }
    }
}


#[test]
fn test_fri_inspector_lifetime() {
    fn run(mode: InspectionMode, optimized: bool, operation: usize, ownership: usize) -> Result<i64, TranscriptError> {
        let owner = TranscriptInspector::with_mode(b"fri-expired", mode);
        let left = owner.track_constant(7i64).unwrap();
        let right = owner.track_constant(3i64).unwrap();
        let hint = TranscriptInspector::new(b"fri-live-hint");
        drop(owner);
        let result = ownership!(&hint, left, right, operation, optimized, ownership)
            .map(TaggedValue::into_value);
        assert!(hint.inspection.lock().unwrap().is_empty());
        if mode == InspectionMode::Full {
            assert_eq!(result, Err(TranscriptError::InspectionUnavailable));
        } else {
            assert_eq!(result, Ok(match operation { 0 => 10, 1 => 4, _ => 21 }));
        }
        result
    }
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        for operation in 0..3 {
            for ownership in 0..4 {
                assert_eq!(run(mode, true, operation, ownership), run(mode, false, operation, ownership));
            }
        }
    }
}

#[test]
fn test_fri_inspector_final_error() {
    fn run(mode: InspectionMode, optimized: bool) -> (TranscriptError, OriginJournal) {
        let inspector = TranscriptInspector::with_mode(b"fri-final-error", mode);
        let lo = inspector.track_constant(Value::int(7)).unwrap();
        let hi = inspector.track_constant(Value::int(3)).unwrap();
        let beta = inspector.track_constant(Value::Point(ProjectivePoint::GENERATOR)).unwrap();
        let factor = inspector.track_constant(Value::int(2)).unwrap();
        let halve = |value: &Value| match value {
            Value::Integer(value) => Value::Integer(value / 2),
            _ => panic!("integer even term expected")
        };
        let result = if optimized {
            let even = inspector.add_values(&lo, &hi).unwrap().map_with_inspector(&inspector, halve).unwrap();
            let odd = inspector.mul_values(inspector.mul_values(inspector.sub_values(&lo, &hi).unwrap(), &beta).unwrap(), &factor);
            inspector.add_values(even, odd.unwrap())
        } else {
            let even = (&lo + &hi).unwrap().map(halve).unwrap();
            let odd = ((&lo - &hi).unwrap() * &beta).unwrap() * &factor;
            even + odd.unwrap()
        };
        let error = result.unwrap_err();
        assert!(matches!(error, TranscriptError::TypeError(_)));
        let journal = inspector.inspection.lock().unwrap().clone();
        assert_eq!(journal.len(), if mode == InspectionMode::Full { 9 } else { 0 });
        (error, journal)
    }
    for mode in [InspectionMode::Full, InspectionMode::Disabled] {
        assert_eq!(run(mode, true), run(mode, false));
    }
}
