//! scoped native operations using one inspector throughout a composed protocol

pub use fs_vuln_detection::TaggedValue;
use alloc::string::{String, ToString};
use alloc::vec::Vec;
use core::marker::PhantomData;

use fs_vuln_detection::{
    ChallengeSource, InspectionMode, TranscriptError, TranscriptInput, TranscriptInspector,
};

/// omit one native input operation in contexts created by a test closure
///
/// fault injection skips both the real observation and its inspector registration
/// expected-input declarations remain intact and no journal entries are edited
/// the thread-local setting is restored when the closure returns or unwinds
#[cfg(feature = "test-utils")]
pub fn with_omitted_input_for_testing<R>(label: &str, run: impl FnOnce() -> R) -> R {
    faults::with_omitted_input(label, run)
}

/// skip a commitment's absorption and registration while retaining its native pattern step
///
/// the selected commitment must use a native prover or verifier observe_opaque callback
/// independent expected inputs and the operation journal are not changed
#[cfg(feature = "test-utils")]
pub fn with_unabsorbed_commitment_for_testing<R>(label: &str, run: impl FnOnce() -> R) -> R {
    faults::with_unabsorbed_commitment(label, run)
}

#[cfg(feature = "test-utils")]
pub(crate) fn take_opaque_omission_for_testing() -> bool {
    faults::take_opaque_omission()
}

#[cfg(feature = "test-utils")]
mod faults {
    extern crate std;

    use alloc::string::{String, ToString};
    use core::cell::{Cell, RefCell};

    std::thread_local! {
        static OMITTED_INPUT: RefCell<Option<String>> = const { RefCell::new(None) };
        static UNABSORBED_COMMITMENT: RefCell<Option<String>> = const { RefCell::new(None) };
        static OMIT_NEXT_OPAQUE: Cell<bool> = const { Cell::new(false) };
    }

    struct Restore(Option<String>);

    impl Drop for Restore {
        fn drop(&mut self) {
            OMITTED_INPUT.with(|slot| {
                slot.replace(self.0.take());
            });
        }
    }

    struct RestoreCommitment(Option<String>);

    impl Drop for RestoreCommitment {
        fn drop(&mut self) {
            UNABSORBED_COMMITMENT.with(|slot| {
                slot.replace(self.0.take());
            });
        }
    }

    struct RestoreOpaque(bool);

    impl Drop for RestoreOpaque {
        fn drop(&mut self) {
            OMIT_NEXT_OPAQUE.with(|slot| slot.set(self.0));
        }
    }

    pub(super) fn unabsorbed_commitment() -> Option<String> {
        UNABSORBED_COMMITMENT.with(|slot| slot.borrow().clone())
    }

    pub(super) fn with_unabsorbed_commitment<R>(label: &str, run: impl FnOnce() -> R) -> R {
        let previous = UNABSORBED_COMMITMENT.with(|slot| slot.replace(Some(label.to_string())));
        let _restore = RestoreCommitment(previous);
        run()
    }

    pub(super) fn without_opaque_absorption(run: impl FnOnce()) {
        let previous = OMIT_NEXT_OPAQUE.with(|slot| slot.replace(true));
        let _restore = RestoreOpaque(previous);
        run();
        assert!(!OMIT_NEXT_OPAQUE.with(Cell::get), "fault callback did not reach native observe_opaque");
    }

    pub(super) fn take_opaque_omission() -> bool {
        OMIT_NEXT_OPAQUE.with(|slot| slot.replace(false))
    }

    pub(super) fn snapshot() -> Option<String> {
        OMITTED_INPUT.with(|slot| slot.borrow().clone())
    }

    pub(super) fn with_omitted_input<R>(label: &str, run: impl FnOnce() -> R) -> R {
        let previous = OMITTED_INPUT.with(|slot| slot.replace(Some(label.to_string())));
        let _restore = Restore(previous);
        run()
    }
}

/// one inspector and independently declared inputs shared by protocol phases
///
/// the context carries no cryptographic transcript and creates no second journal
/// each operation temporarily attaches the actual native observation or sampler
/// names are diagnostic identities and are not passed to the native operation
/// after a native callback panics, discard this context and the native transcript
pub struct InspectionContext {
    inspector: Option<TranscriptInspector<()>>,
    required_inputs: Vec<String>,
    #[cfg(feature = "test-utils")]
    omitted_input: Option<String>,
    #[cfg(feature = "test-utils")]
    unabsorbed_commitment: Option<String>,
}

impl InspectionContext {
    /// create a context for a protocol without a separate generator input
    pub fn new(mode: InspectionMode) -> Self {
        Self {
            inspector: Some(
                TranscriptInspector::with_backend_and_mode((), mode).require_generator(false)
            ),
            required_inputs: Vec::new(),
            #[cfg(feature = "test-utils")]
            omitted_input: faults::snapshot(),
            #[cfg(feature = "test-utils")]
            unabsorbed_commitment: faults::unabsorbed_commitment(),
        }
    }

    /// return the mode while the native inspection context remains available
    pub fn mode(&self) -> Result<InspectionMode, TranscriptError> {
        self.inspector.as_ref().map(TranscriptInspector::mode)
            .ok_or(TranscriptError::InspectionUnavailable)
    }

    /// borrow the existing inspector for repeated local arithmetic without a new owner or journal
    pub fn inspector(&self) -> Result<&TranscriptInspector<()>, TranscriptError> {
        self.inspector.as_ref().ok_or(TranscriptError::InspectionUnavailable)
    }

    /// declare an input from protocol structure before attempting its observation
    ///
    /// declarations are cumulative across phases and independent of observed events
    /// repeated declarations remain visible to the inspector's duplicate-input check
    pub fn expect_input(&mut self, label: &str) {
        self.required_inputs.push(label.to_string());
    }

    #[cfg(feature = "test-utils")]
    fn omit_input(&mut self, label: &str) -> bool {
        if self.omitted_input.as_deref() == Some(label) {
            self.omitted_input = None;
            true
        } else {
            false
        }
    }

    /// include a commitment through exactly one real native observation
    pub fn observe_commitment<T>(
        &mut self,
        label: &str,
        value: T,
        observe: impl FnOnce(&T)
    ) -> Result<(), TranscriptError> {
        #[cfg(feature = "test-utils")]
        if self.omit_input(label) {
            return Ok(());
        }
        #[cfg(feature = "test-utils")]
        if self.unabsorbed_commitment.as_deref() == Some(label) {
            self.unabsorbed_commitment = None;
            faults::without_opaque_absorption(|| observe(&value));
            return Ok(());
        }
        let mut inspector = self.inspector.take()
            .ok_or(TranscriptError::InspectionUnavailable)?
            .map_backend(|()| Observation::new(observe));
        let result = inspector.add_commitment(label, value).map(|_| ());
        self.inspector = Some(inspector.map_backend(|_| ()));
        result
    }

    /// include a message through exactly one real native observation
    pub fn observe_message<T>(
        &mut self,
        label: &str,
        value: T,
        observe: impl FnOnce(&T)
    ) -> Result<(), TranscriptError> {
        self.observe_message_tagged(label, value, observe).map(|_| ())
    }

    /// preserve an observed message's origin, or return none for a test omission
    pub fn observe_message_tagged<T>(
        &mut self,
        label: &str,
        value: T,
        observe: impl FnOnce(&T)
    ) -> Result<Option<TaggedValue<T>>, TranscriptError> {
        #[cfg(feature = "test-utils")]
        if self.omit_input(label) {
            return Ok(None);
        }
        let mut inspector = self.inspector.take()
            .ok_or(TranscriptError::InspectionUnavailable)?
            .map_backend(|()| Observation::new(observe));
        let result = inspector.add_message(label, value).map(Some);
        self.inspector = Some(inspector.map_backend(|_| ()));
        result
    }

    /// observe a computed response once while preserving its arithmetic provenance
    pub fn observe_response<T>(
        &mut self,
        label: &str,
        value: TaggedValue<T>,
        observe: impl FnOnce(&T)
    ) -> Result<(), TranscriptError> {
        self.observe_response_tagged(label, value, observe).map(|_| ())
    }

    /// retain the registered response for subsequent native arithmetic
    pub fn observe_response_tagged<T>(
        &mut self,
        label: &str,
        value: TaggedValue<T>,
        observe: impl FnOnce(&T)
    ) -> Result<Option<TaggedValue<T>>, TranscriptError> {
        #[cfg(feature = "test-utils")]
        if self.omit_input(label) {
            return Ok(None);
        }
        let mut inspector = self.inspector.take()
            .ok_or(TranscriptError::InspectionUnavailable)?
            .map_backend(|()| Observation::new(observe));
        let result = inspector.add_response(label, value).map(Some);
        self.inspector = Some(inspector.map_backend(|_| ()));
        result
    }

    /// receive an opening response without asserting a prover computation history
    pub fn observe_received_response_tagged<T>(
        &mut self,
        label: &str,
        value: T,
        observe: impl FnOnce(&T)
    ) -> Result<Option<TaggedValue<T>>, TranscriptError> {
        #[cfg(feature = "test-utils")]
        if self.omit_input(label) {
            return Ok(None);
        }
        let mut inspector = self.inspector.take()
            .ok_or(TranscriptError::InspectionUnavailable)?
            .map_backend(|()| Observation::new(observe));
        let result = inspector.add_received_response(label, value).map(Some);
        self.inspector = Some(inspector.map_backend(|_| ()));
        result
    }

    /// validate declared inputs before performing exactly one native sampling request
    ///
    /// a native request can return a scalar, an extension element or a query batch
    /// the returned value is never absorbed or converted by the inspector
    pub fn sample<T>(
        &mut self,
        label: &str,
        sample: impl FnOnce() -> T
    ) -> Result<T, TranscriptError> {
        self.sample_tagged(label, sample).map(TaggedValue::into_value)
    }

    /// retain the provenance of the value returned by the native sampler
    pub fn sample_tagged<T>(
        &mut self,
        label: &str,
        sample: impl FnOnce() -> T
    ) -> Result<TaggedValue<T>, TranscriptError> {
        let mut inspector = self.inspector.take()
            .ok_or(TranscriptError::InspectionUnavailable)?
            .map_backend(|()| Sampling::new(sample));
        let required: Vec<_> = self.required_inputs.iter().map(String::as_str).collect();
        let result = inspector.sample_challenge::<T>(label, &required, &());
        self.inspector = Some(inspector.map_backend(|_| ()));
        result
    }

    /// tag a fixed arithmetic parameter without observing it or creating a synthetic label
    /// full inspection preserves each value's creation order in the inspector's journal
    pub fn constant<T>(&mut self, value: T) -> Result<TaggedValue<T>, TranscriptError> {
        self.inspector.as_ref().ok_or(TranscriptError::InspectionUnavailable)?
            .track_constant(value)
    }

    /// enter a local value whose computation before this boundary was not instrumented
    /// this records neither inclusion in a transcript nor a dependency on a challenge
    pub fn track_local_value<T>(&self, value: T) -> Result<TaggedValue<T>, TranscriptError> {
        self.inspector.as_ref().ok_or(TranscriptError::InspectionUnavailable)?
            .track_local_value(value)
    }

    /// associate native payload with its actual commitment, subject to native authentication
    pub fn bind_committed_value<T>(
        &self,
        label: &str,
        value: T
    ) -> Result<TaggedValue<T>, TranscriptError> {
        let inspector = self.inspector.as_ref().ok_or(TranscriptError::InspectionUnavailable)?;
        if inspector.mode() == InspectionMode::Disabled {
            return inspector.track_local_value(value);
        }
        inspector.bind_committed_value(label, value)
    }

    /// retain the computed source when its value is committed in a subsequent round
    pub fn bind_committed_response<T>(
        &self,
        label: &str,
        value: TaggedValue<T>
    ) -> Result<TaggedValue<T>, TranscriptError> {
        let inspector = self.inspector.as_ref().ok_or(TranscriptError::InspectionUnavailable)?;
        if inspector.mode() == InspectionMode::Disabled {
            return inspector.track_local_value(value.into_value());
        }
        inspector.bind_committed_response(label, value)
    }
}

struct Observation<T, O> {
    observe: Option<O>,
    _value: PhantomData<fn(T)>,
}

impl<T, O: FnOnce(&T)> Observation<T, O> {
    fn new(observe: O) -> Self {
        Self { observe: Some(observe), _value: PhantomData }
    }
}

impl<T, O: FnOnce(&T)> TranscriptInput<T> for Observation<T, O> {
    type Value = T;

    fn into_value(value: T) -> T {
        value
    }

    fn observe(&mut self, _: &str, value: &T) {
        self.observe.take().expect("one native observation per input")(value);
    }
}

struct Sampling<T, S> {
    sample: Option<S>,
    _value: PhantomData<fn() -> T>,
}

impl<T, S: FnOnce() -> T> Sampling<T, S> {
    fn new(sample: S) -> Self {
        Self { sample: Some(sample), _value: PhantomData }
    }
}

impl<T, S: FnOnce() -> T> ChallengeSource<T> for Sampling<T, S> {
    type Parameters = ();

    fn sample(&mut self, _: &str, _: &()) -> T {
        self.sample.take().expect("one native sample per request")()
    }
}

#[cfg(test)]
mod tests {
    use core::cell::Cell;

    use super::*;

    #[test]
    fn native_operations_run_once_across_phases() {
        for mode in [InspectionMode::Full, InspectionMode::Disabled] {
            let mut context = InspectionContext::new(mode);
            let observations = Cell::new(0);
            let samples = Cell::new(0);
            let constant = context.constant(7u32).unwrap();
            context.expect_input("uni/public");
            context.observe_message("uni/public", 3u32, |value| {
                assert_eq!(*value, 3);
                observations.set(observations.get() + 1);
            }).unwrap();
            let alpha = context.sample("uni/alpha", || {
                samples.set(samples.get() + 1);
                11u32
            }).unwrap();
            assert_eq!(alpha, 11);
            let later_constant = context.constant(3u32).unwrap();
            assert_eq!((constant * later_constant).unwrap().into_value(), 21);

            context.expect_input("fri/commitment/0");
            context.observe_commitment("fri/commitment/0", [7u8; 8], |value| {
                assert_eq!(*value, [7; 8]);
                observations.set(observations.get() + 1);
            }).unwrap();
            let queries = context.sample("fri/queries", || {
                samples.set(samples.get() + 1);
                alloc::vec![1usize, 4, 9]
            }).unwrap();
            assert_eq!(queries, [1, 4, 9]);
            assert_eq!(observations.get(), 2);
            assert_eq!(samples.get(), 2);
        }
    }

    #[test]
    fn response_origins_distinguish_computation_from_receipt() {
        let mut context = InspectionContext::new(InspectionMode::Full);
        context.expect_input("public");
        context.observe_message("public", 1u32, |_| ()).unwrap();
        context.expect_input("commitment");
        context.observe_commitment("commitment", 2u32, |_| ()).unwrap();
        let row = context.bind_committed_value("commitment", 3u32).unwrap();
        let zeta = context.sample_tagged("zeta", || 7u32).unwrap();
        let computed = row.zip_map(&zeta, |row, zeta| row * zeta).unwrap();
        let observations = Cell::new(0);
        context.expect_input("computed");
        let computed = context.observe_response_tagged("computed", computed, |value| {
            assert_eq!(*value, 21);
            observations.set(observations.get() + 1);
        }).unwrap().unwrap();
        context.expect_input("received");
        let received = context.observe_received_response_tagged("received", 21u32, |value| {
            assert_eq!(*value, 21);
            observations.set(observations.get() + 1);
        }).unwrap().unwrap();
        assert_eq!(observations.get(), 2);
        assert_eq!((computed + &row).unwrap().into_value(), 24);
        assert!(matches!(received + &row, Err(TranscriptError::SuspiciousCrossRoundInteraction(_, _))));
        assert_eq!(context.sample("alpha", || 11u32).unwrap(), 11);
    }

    #[test]
    fn mode_is_preserved_across_native_operations() {
        for mode in [InspectionMode::Full, InspectionMode::Disabled] {
            let mut context = InspectionContext::new(mode);
            assert_eq!(context.mode().unwrap(), mode);
            context.expect_input("public");
            context.observe_message("public", 3u32, |_| ()).unwrap();
            assert_eq!(context.mode().unwrap(), mode);
            assert_eq!(context.sample("alpha", || 11u32).unwrap(), 11);
            assert_eq!(context.mode().unwrap(), mode);
            context.expect_input("commitment");
            context.observe_commitment("commitment", [7u8; 8], |_| ()).unwrap();
            assert_eq!(context.mode().unwrap(), mode);
            assert_eq!(context.sample("beta", || 13u32).unwrap(), 13);
            assert_eq!(context.mode().unwrap(), mode);
        }
    }

    #[test]
    fn disabled_binding_skips_commitment_metadata_checks() {
        for mode in [InspectionMode::Full, InspectionMode::Disabled] {
            let mut context = InspectionContext::new(mode);
            let observations = Cell::new(0);
            let samples = Cell::new(0);
            context.expect_input("public");
            context.observe_message("public", 1u32, |_| observations.set(observations.get() + 1)).unwrap();
            context.sample("alpha", || { samples.set(samples.get() + 1); 11u32 }).unwrap();

            let missing_raw = context.bind_committed_value("missing", 7u32);
            let computed = context.constant(7u32).unwrap();
            let missing_computed = context.bind_committed_response("missing", computed);
            if mode == InspectionMode::Full {
                assert!(matches!(missing_raw, Err(TranscriptError::UnknownElement(label)) if label == "missing"));
                assert!(matches!(missing_computed, Err(TranscriptError::UnknownElement(label)) if label == "missing"));
            } else {
                assert_eq!(missing_raw.unwrap().into_value(), 7);
                assert_eq!(missing_computed.unwrap().into_value(), 7);
            }
            assert_eq!(observations.get(), 1);
            assert_eq!(samples.get(), 1);

            let earlier = context.constant(7u32).unwrap();
            context.expect_input("commitment");
            context.observe_commitment("commitment", 7u32, |_| observations.set(observations.get() + 1)).unwrap();
            assert_eq!(context.bind_committed_response("commitment", earlier).unwrap().into_value(), 7);
            let later = context.constant(7u32).unwrap();
            let retroactive = context.bind_committed_response("commitment", later);
            if mode == InspectionMode::Full {
                assert!(matches!(retroactive, Err(TranscriptError::TypeError(_))));
            } else {
                assert_eq!(retroactive.unwrap().into_value(), 7);
            }
            assert_eq!(observations.get(), 2);
            assert_eq!(samples.get(), 1);
            assert_eq!(context.sample("beta", || { samples.set(samples.get() + 1); 13u32 }).unwrap(), 13);
            assert_eq!(samples.get(), 2);
        }
    }

    #[test]
    fn missing_declared_input_is_rejected_before_sampling() {
        let mut context = InspectionContext::new(InspectionMode::Full);
        let observed = Cell::new(0);
        context.expect_input("uni/public");
        context.observe_message("uni/public", 3u32, |value| observed.set(*value)).unwrap();
        context.sample("uni/alpha", || 11u32).unwrap();

        context.expect_input("fri/commitment/0");
        context.constant([7u8; 8]).unwrap();
        let samples = Cell::new(0);
        let result = context.sample("fri/beta/0", || {
            samples.set(samples.get() + 1);
            13u32
        });
        assert!(matches!(result, Err(TranscriptError::UnknownElementInChallenge(_, _))));
        assert_eq!(samples.get(), 0);

        context.observe_commitment("fri/commitment/0", [7u8; 8], |value| {
            observed.set(observed.get() + u32::from(value[0]));
        }).unwrap();
        assert_eq!(context.sample("fri/beta/0", || 13u32).unwrap(), 13);
        assert_eq!(observed.get(), 10);
    }

    #[test]
    fn repeated_input_declarations_are_not_silently_removed() {
        let mut context = InspectionContext::new(InspectionMode::Full);
        let observed = Cell::new(0);
        context.expect_input("public");
        context.expect_input("public");
        context.observe_message("public", 3u32, |value| observed.set(*value)).unwrap();
        assert!(matches!(
            context.sample("alpha", || 11u32),
            Err(TranscriptError::DuplicateElementsInChallenge)
        ));
        assert_eq!(observed.get(), 3);
    }

    #[cfg(panic = "unwind")]
    #[test]
    fn panicking_native_callback_makes_context_unavailable() {
        use std::panic::{AssertUnwindSafe, catch_unwind};

        for mode in [InspectionMode::Full, InspectionMode::Disabled] {
            for panic_in_sample in [false, true] {
                let mut context = InspectionContext::new(mode);
                assert_eq!(context.mode().unwrap(), mode);
                context.expect_input("public");
                let observed = Cell::new(0);
                let panic = catch_unwind(AssertUnwindSafe(|| {
                    context.observe_message("public", 3u32, |value| {
                        observed.set(*value);
                        if !panic_in_sample {
                            panic!("native observation failed after mutation");
                        }
                    }).unwrap();
                    let _ = context.sample::<u32>("alpha", || {
                        panic!("native sampling failed");
                    });
                }));
                assert!(panic.is_err());
                assert_eq!(observed.get(), 3);
                assert!(matches!(context.mode(), Err(TranscriptError::InspectionUnavailable)));

                let sampled = Cell::new(false);
                assert!(matches!(
                    context.sample("later", || { sampled.set(true); 11u32 }),
                    Err(TranscriptError::InspectionUnavailable)
                ));
                assert!(!sampled.get());
                assert!(matches!(
                    context.constant(7u32),
                    Err(TranscriptError::InspectionUnavailable)
                ));
            }
        }
    }

    #[cfg(feature = "test-utils")]
    #[test]
    fn fault_injection_skips_the_whole_observation_once() {
        with_omitted_input_for_testing("fri/commitment/0", || {
            let mut context = InspectionContext::new(InspectionMode::Full);
            let observations = Cell::new(0);
            context.expect_input("uni/public");
            context.observe_message("uni/public", 3u32, |_| {
                observations.set(observations.get() + 1);
            }).unwrap();
            context.sample("uni/alpha", || 11u32).unwrap();

            context.expect_input("fri/commitment/0");
            context.observe_commitment("fri/commitment/0", [7u8; 8], |_| {
                observations.set(observations.get() + 1);
            }).unwrap();
            assert_eq!(observations.get(), 1);
            let sampled = Cell::new(false);
            assert!(matches!(
                context.sample("fri/beta/0", || { sampled.set(true); 13u32 }),
                Err(TranscriptError::UnknownElementInChallenge(_, _))
            ));
            assert!(!sampled.get());

            // retrying the actual operation succeeds because the one omission was consumed
            context.observe_commitment("fri/commitment/0", [7u8; 8], |_| {
                observations.set(observations.get() + 1);
            }).unwrap();
            assert_eq!(context.sample("fri/beta/0", || 13u32).unwrap(), 13);
            assert_eq!(observations.get(), 2);
        });
    }

    #[cfg(all(feature = "test-utils", panic = "unwind"))]
    #[test]
    fn unabsorbed_commitment_fault_is_scoped() {
        use std::panic::{AssertUnwindSafe, catch_unwind};

        assert_eq!(faults::unabsorbed_commitment(), None);
        assert!(!take_opaque_omission_for_testing());
        with_unabsorbed_commitment_for_testing("outer", || {
            assert_eq!(faults::unabsorbed_commitment().as_deref(), Some("outer"));
            assert_eq!(std::thread::spawn(faults::unabsorbed_commitment).join().unwrap(), None);
            faults::without_opaque_absorption(|| {
                assert!(!std::thread::spawn(take_opaque_omission_for_testing).join().unwrap());
                assert!(take_opaque_omission_for_testing());
                assert!(!take_opaque_omission_for_testing());
            });
            let panic = catch_unwind(AssertUnwindSafe(|| {
                with_unabsorbed_commitment_for_testing("inner", || {
                    assert_eq!(faults::unabsorbed_commitment().as_deref(), Some("inner"));
                    faults::without_opaque_absorption(|| panic!("native callback failed"));
                });
            }));
            assert!(panic.is_err());
            assert_eq!(faults::unabsorbed_commitment().as_deref(), Some("outer"));
            assert!(!take_opaque_omission_for_testing());

            // a callback that never reaches the native observation must not silently consume the fault
            let unused = catch_unwind(|| faults::without_opaque_absorption(|| {}));
            assert!(unused.is_err());
            assert!(!take_opaque_omission_for_testing());
        });
        assert_eq!(faults::unabsorbed_commitment(), None);
        assert!(!take_opaque_omission_for_testing());
    }

    #[cfg(all(feature = "test-utils", panic = "unwind"))]
    #[test]
    fn fault_scope_is_thread_local_and_restored_after_unwind() {
        use std::panic::{AssertUnwindSafe, catch_unwind};

        assert_eq!(faults::snapshot(), None);
        with_omitted_input_for_testing("outer", || {
            assert_eq!(faults::snapshot().as_deref(), Some("outer"));
            assert_eq!(std::thread::spawn(faults::snapshot).join().unwrap(), None);
            let panic = catch_unwind(AssertUnwindSafe(|| {
                with_omitted_input_for_testing("inner", || {
                    assert_eq!(faults::snapshot().as_deref(), Some("inner"));
                    panic!("test the fault-scope guard");
                });
            }));
            assert!(panic.is_err());
            assert_eq!(faults::snapshot().as_deref(), Some("outer"));
        });
        assert_eq!(faults::snapshot(), None);
    }
}
