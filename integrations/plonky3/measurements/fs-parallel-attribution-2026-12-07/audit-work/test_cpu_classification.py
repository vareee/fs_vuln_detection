"""regression fixtures for first-PC ownership and native callback attribution"""
import unittest
from cpu_classification import classify, inclusive_paths

B='/frozen/benchmark'

def frame(fn, address='0x1', module=B, location='/src/file.rs:1'):
    return dict(function=fn,address=address,module=module,location=location)


class ClassificationTests(unittest.TestCase):
    def test_native_callback_before_outer_inspector(self):
        frames=[frame('p3_monty_31::MontyField31::mul'),frame('fs_vuln_detection::transcript::TaggedValue<T>::record_origin')]
        self.assertEqual(classify(frames,B)['owner'],'native')
        self.assertTrue(inclusive_paths(frames)['record_origin'])

    def test_native_arithmetic_trait(self):
        self.assertEqual(classify([frame('<p3_goldilocks::Goldilocks as fs_vuln_detection::transcript::CheckedAdd>::checked_add')],B)['owner'],'native')

    def test_metadata_weak(self):
        frames=[frame('core::sync::atomic::atomic_add'),frame('alloc::sync::Weak<std::sync::poison::mutex::Mutex<fs_vuln_detection::transcript::OriginJournal>>::upgrade')]
        result=classify(frames,B)
        self.assertEqual(result['bucket'],'inspector.arc_weak')

    def test_rayon_arc(self):
        frames=[frame('alloc::sync::Arc<rayon_core::registry::Registry>::clone'),frame('rayon_core::registry::Registry::current',address='0x2')]
        self.assertEqual(classify(frames,B)['bucket'],'rayon.arc_weak')

    def test_native_allocator_callback(self):
        frames=[frame('alloc::alloc::alloc'),frame('p3_matrix::dense::RowMajorMatrix::clone',address='0x2'),frame('fs_vuln_detection::transcript::TaggedValue<T>::record_origin',address='0x3')]
        self.assertEqual(classify(frames,B)['bucket'],'native.allocator')

    def test_inspector_mutex(self):
        frames=[frame('std::sys::sync::mutex::futex::Mutex::lock'),frame('fs_vuln_detection::transcript::TaggedValue<T>::record_origin',address='0x2')]
        self.assertEqual(classify(frames,B)['bucket'],'inspector.mutex')

    def test_library_nearest_symbol_ignored(self):
        self.assertEqual(classify([frame('malloc',module='/lib/libc.so',location='??:0'),frame('fs_vuln_detection::transcript::OriginJournal::push',address='0x2')],B)['bucket'],'unresolved_or_library')

    def test_journal_and_summary(self):
        self.assertEqual(classify([frame('fs_vuln_detection::transcript::OriginJournal::push')],B)['operation'],'journal_append')
        self.assertEqual(classify([frame('fs_vuln_detection::transcript::ValueOrigin::from_operation')],B)['operation'],'origin_summary')

    def test_inclusive_phases_overlap(self):
        frames=[frame('p3_fri::prover::commit_phase_tracked'),frame('p3_fri::two_adic_pcs::FriPcsOperations::open_tracked',address='0x2')]
        result=inclusive_paths(frames)
        self.assertTrue(result['fri_prove']); self.assertTrue(result['pcs_open'])

    def test_unrelated_native_arc_type(self):
        frames=[frame('alloc::sync::Arc<alloc::vec::Vec<p3_goldilocks::Goldilocks>>::clone'),frame('p3_fri::two_adic_pcs::open_tracked',address='0x2')]
        self.assertEqual(classify(frames,B)['bucket'],'native.arc_weak')

    def test_integration_context_is_separate(self):
        frames=[frame('p3_challenger::fs::inspection::InspectionContext::constant')]
        self.assertEqual(classify(frames,B)['owner'],'inspection_integration')

    def test_integration_native_callback_stays_native(self):
        frames=[frame('p3_keccak::Keccak256Hash::hash_iter'),frame('p3_challenger::fs::inspection::Observation::observe')]
        self.assertEqual(classify(frames,B)['owner'],'native')

    def test_out_of_line_weak_drop_uses_concrete_caller_type(self):
        frames=[frame('<alloc::sync::Weak<T,A> as core::ops::drop::Drop>::drop'),
                frame('core::ptr::drop_in_place<alloc::sync::Weak<std::sync::Mutex<fs_vuln_detection::transcript::OriginJournal>>>',address='0x2'),
                frame('p3_fri::two_adic_pcs::open_tracked',address='0x3')]
        self.assertEqual(classify(frames,B)['bucket'],'inspector.arc_weak')

    def test_native_callback_precedes_outer_drop_type(self):
        frames=[frame('alloc::sync::Arc<T>::clone'),frame('p3_matrix::kernel',address='0x2'),
                frame('core::ptr::drop_in_place<fs_vuln_detection::transcript::OriginJournal>',address='0x3')]
        self.assertEqual(classify(frames,B)['bucket'],'native.arc_weak')

    def test_unknown_pc(self):
        self.assertEqual(classify([frame('maybe_name',location='??:0')],B)['bucket'],'unresolved_executable')

    def test_outer_metadata_does_not_override_native_inline(self):
        frames=[frame('alloc::sync::Arc<Vec<u64>>::clone'),frame('p3_matrix::native_callback'),frame('fs_vuln_detection::transcript::TaggedValue<T>::record_origin')]
        self.assertEqual(classify(frames,B)['bucket'],'native.arc_weak')

if __name__=='__main__':
    unittest.main()
