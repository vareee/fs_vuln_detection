use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};

pub struct CountingAllocator;

static LIVE: AtomicUsize = AtomicUsize::new(0);
static ACTIVE: AtomicBool = AtomicBool::new(false);
static PEAK: AtomicUsize = AtomicUsize::new(0);
static ALLOCATION_CALLS: AtomicUsize = AtomicUsize::new(0);
static REQUESTED_BYTES: AtomicUsize = AtomicUsize::new(0);

// requested heap sizes exclude stack memory, allocator bookkeeping and reserved arenas
pub struct HeapMeasurement {
    pub baseline_live_bytes: usize,
    pub peak_live_bytes: usize,
    pub peak_extra_bytes: usize,
    pub end_live_bytes: usize,
    // count successful allocations and reallocations, including full requested realloc sizes
    pub phase_allocation_calls: usize,
    pub phase_requested_bytes: usize
}

fn record_success(size: usize, current: usize) {
    if ACTIVE.load(Ordering::Relaxed) {
        PEAK.fetch_max(current, Ordering::Relaxed);
        ALLOCATION_CALLS.fetch_add(1, Ordering::Relaxed);
        REQUESTED_BYTES.fetch_add(size, Ordering::Relaxed);
    }
}

unsafe impl GlobalAlloc for CountingAllocator {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        // system receives the caller's valid layout and owns the returned allocation
        let pointer = unsafe { System.alloc(layout) };
        if !pointer.is_null() {
            let current = LIVE.fetch_add(layout.size(), Ordering::Relaxed) + layout.size();
            record_success(layout.size(), current);
        }
        pointer
    }

    unsafe fn alloc_zeroed(&self, layout: Layout) -> *mut u8 {
        let pointer = unsafe { System.alloc_zeroed(layout) };
        if !pointer.is_null() {
            let current = LIVE.fetch_add(layout.size(), Ordering::Relaxed) + layout.size();
            record_success(layout.size(), current);
        }
        pointer
    }

    unsafe fn dealloc(&self, pointer: *mut u8, layout: Layout) {
        unsafe { System.dealloc(pointer, layout) }
        LIVE.fetch_sub(layout.size(), Ordering::Relaxed);
    }

    unsafe fn realloc(
        &self,
        pointer: *mut u8,
        old_layout: Layout,
        new_size: usize
    ) -> *mut u8 {
        let new_pointer = unsafe { System.realloc(pointer, old_layout, new_size) };
        if !new_pointer.is_null() {
            // count the resulting logical allocation, not system's hidden temporary buffers
            let current = if new_size >= old_layout.size() {
                let growth = new_size - old_layout.size();
                LIVE.fetch_add(growth, Ordering::Relaxed) + growth
            } else {
                let shrinkage = old_layout.size() - new_size;
                LIVE.fetch_sub(shrinkage, Ordering::Relaxed) - shrinkage
            };
            record_success(new_size, current);
        }
        new_pointer
    }
}

// measurement boundaries require quiescent workers and no unrelated background allocations
// parallel jobs must finish before finish; worker startup and phase warmups precede begin
// live bytes are never reset, so freeing inputs allocated before begin remains correct
pub fn begin() -> usize {
    assert!(!ACTIVE.load(Ordering::Relaxed), "nested heap measurement");
    let baseline = LIVE.load(Ordering::Relaxed);
    PEAK.store(baseline, Ordering::Relaxed);
    ALLOCATION_CALLS.store(0, Ordering::Relaxed);
    REQUESTED_BYTES.store(0, Ordering::Relaxed);
    ACTIVE.store(true, Ordering::Relaxed);
    baseline
}

pub fn finish(baseline_live_bytes: usize) -> HeapMeasurement {
    assert!(ACTIVE.swap(false, Ordering::Relaxed), "heap measurement is not active");
    let peak_live_bytes = PEAK.load(Ordering::Relaxed);
    HeapMeasurement {
        baseline_live_bytes,
        peak_live_bytes,
        peak_extra_bytes: peak_live_bytes.saturating_sub(baseline_live_bytes),
        end_live_bytes: LIVE.load(Ordering::Relaxed),
        phase_allocation_calls: ALLOCATION_CALLS.load(Ordering::Relaxed),
        phase_requested_bytes: REQUESTED_BYTES.load(Ordering::Relaxed)
    }
}
