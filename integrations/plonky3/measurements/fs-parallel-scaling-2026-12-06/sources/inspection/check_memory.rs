#[path = "memory.rs"]
mod memory;

use std::alloc::{GlobalAlloc, Layout};

#[global_allocator]
static ALLOCATOR: memory::CountingAllocator = memory::CountingAllocator;

fn layout(size: usize) -> Layout {
    Layout::from_size_align(size, 1).unwrap()
}

fn main() {
    // successful allocation, zeroed allocation and growing/shrinking reallocations
    let baseline = memory::begin();
    let pointer = unsafe { ALLOCATOR.alloc(layout(128)) };
    assert!(!pointer.is_null());
    unsafe { pointer.write_bytes(0xa5, 128) }
    let zeroed = unsafe { ALLOCATOR.alloc_zeroed(layout(64)) };
    assert!(!zeroed.is_null());
    for offset in 0..64 {
        assert_eq!(unsafe { *zeroed.add(offset) }, 0);
    }
    let pointer = unsafe { ALLOCATOR.realloc(pointer, layout(128), 256) };
    assert!(!pointer.is_null());
    let pointer = unsafe { ALLOCATOR.realloc(pointer, layout(256), 32) };
    assert!(!pointer.is_null());
    unsafe { ALLOCATOR.dealloc(zeroed, layout(64)) }
    let result = memory::finish(baseline);
    assert_eq!(result.baseline_live_bytes, baseline);
    assert_eq!(result.peak_live_bytes, baseline + 320);
    assert_eq!(result.peak_extra_bytes, 320);
    assert_eq!(result.end_live_bytes, baseline + 32);
    assert_eq!(result.phase_allocation_calls, 4);
    assert_eq!(result.phase_requested_bytes, 480);
    for offset in 0..32 {
        assert_eq!(unsafe { *pointer.add(offset) }, 0xa5);
    }
    unsafe { ALLOCATOR.dealloc(pointer, layout(32)) }

    // freeing a preexisting input can bring live bytes below the measurement baseline
    let existing = unsafe { ALLOCATOR.alloc(layout(64)) };
    assert!(!existing.is_null());
    let baseline = memory::begin();
    unsafe { ALLOCATOR.dealloc(existing, layout(64)) }
    let pointer = unsafe { ALLOCATOR.alloc(layout(16)) };
    assert!(!pointer.is_null());
    let result = memory::finish(baseline);
    assert_eq!(result.peak_live_bytes, baseline);
    assert_eq!(result.peak_extra_bytes, 0);
    assert_eq!(result.end_live_bytes, baseline - 48);
    assert_eq!(result.phase_allocation_calls, 1);
    assert_eq!(result.phase_requested_bytes, 16);
    unsafe { ALLOCATOR.dealloc(pointer, layout(16)) }

    // linux cannot reserve an allocation spanning the full signed address range
    let pointer = unsafe { ALLOCATOR.alloc(layout(64)) };
    assert!(!pointer.is_null());
    unsafe { pointer.write_bytes(0x5a, 64) }
    let impossible_size = std::hint::black_box(isize::MAX as usize);
    let baseline = memory::begin();
    assert!(std::hint::black_box(unsafe { ALLOCATOR.alloc(layout(impossible_size)) }).is_null());
    assert!(std::hint::black_box(unsafe { ALLOCATOR.alloc_zeroed(layout(impossible_size)) }).is_null());
    assert!(std::hint::black_box(unsafe { ALLOCATOR.realloc(pointer, layout(64), impossible_size) }).is_null());
    let result = memory::finish(baseline);
    assert_eq!(result.peak_live_bytes, baseline);
    assert_eq!(result.peak_extra_bytes, 0);
    assert_eq!(result.end_live_bytes, baseline);
    assert_eq!(result.phase_allocation_calls, 0);
    assert_eq!(result.phase_requested_bytes, 0);
    for offset in 0..64 {
        assert_eq!(unsafe { *pointer.add(offset) }, 0x5a);
    }
    unsafe { ALLOCATOR.dealloc(pointer, layout(64)) }

    // a fresh measurement starts from the actual live total and discards the prior peak
    let baseline = memory::begin();
    let pointer = unsafe { ALLOCATOR.alloc(layout(8)) };
    assert!(!pointer.is_null());
    unsafe { ALLOCATOR.dealloc(pointer, layout(8)) }
    let result = memory::finish(baseline);
    assert_eq!(result.peak_live_bytes, baseline + 8);
    assert_eq!(result.peak_extra_bytes, 8);
    assert_eq!(result.end_live_bytes, baseline);
    assert_eq!(result.phase_allocation_calls, 1);
    assert_eq!(result.phase_requested_bytes, 8);
    check_workers();
    println!("allocator checks passed: allocate/zero/realloc/free, preexisting free, failures, reset, concurrent workers");
}

fn check_workers() {
    use std::sync::{Arc, Barrier};

    let workers = 4;
    let barrier = Arc::new(Barrier::new(workers + 1));
    let mut handles = Vec::with_capacity(workers);
    for index in 0..workers {
        let barrier = barrier.clone();
        handles.push(std::thread::spawn(move || {
            // hold persistent workers across both measurements and exclude their startup and exit
            let warmup = unsafe { ALLOCATOR.alloc(layout(32)) };
            assert!(!warmup.is_null());
            unsafe { ALLOCATOR.dealloc(warmup, layout(32)) }
            barrier.wait();
            for phase in 0..2 {
                barrier.wait();
                let size = 64 * (index + 1);
                let mut pointer = unsafe { ALLOCATOR.alloc(layout(size)) };
                assert!(!pointer.is_null());
                if phase == 1 {
                    pointer = unsafe { ALLOCATOR.realloc(pointer, layout(size), 2 * size) };
                    assert!(!pointer.is_null());
                }
                // all live blocks coexist before any worker is allowed to free or shrink them
                barrier.wait();
                barrier.wait();
                if phase == 1 {
                    pointer = unsafe { ALLOCATOR.realloc(pointer, layout(2 * size), size / 2) };
                    assert!(!pointer.is_null());
                }
                unsafe { ALLOCATOR.dealloc(pointer, layout(if phase == 0 { size } else { size / 2 })) }
                barrier.wait();
                barrier.wait();
            }
        }));
    }
    barrier.wait();
    for phase in 0..2 {
        let baseline = memory::begin();
        barrier.wait();
        barrier.wait();
        barrier.wait();
        barrier.wait();
        let result = memory::finish(baseline);
        let expected_peak = if phase == 0 { 640 } else { 1280 };
        assert_eq!(result.baseline_live_bytes, baseline);
        assert_eq!(result.peak_live_bytes, baseline + expected_peak);
        assert_eq!(result.peak_extra_bytes, expected_peak);
        assert_eq!(result.end_live_bytes, baseline);
        assert_eq!(result.phase_allocation_calls, if phase == 0 { 4 } else { 12 });
        assert_eq!(result.phase_requested_bytes, if phase == 0 { 640 } else { 2240 });
        barrier.wait();
    }
    for handle in handles {
        handle.join().unwrap();
    }
}
