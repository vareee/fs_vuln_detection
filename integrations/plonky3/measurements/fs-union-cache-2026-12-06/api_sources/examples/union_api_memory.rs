#[path = "union_api/common.rs"]
mod common;
#[path = "union_api/memory.rs"]
mod memory;
#[global_allocator]
static ALLOCATOR: memory::CountingAllocator = memory::CountingAllocator;
struct Heap;
impl common::Probe for Heap {
    type State = usize;
    const KIND: &'static str = "heap";
    fn start() -> usize { memory::begin() }
    fn stop(start: usize) -> String {
        let r = memory::finish(start);
        format!("\"baseline_live_bytes\":{},\"peak_live_bytes\":{},\"peak_extra_bytes\":{},\"end_live_bytes\":{},\"phase_allocation_calls\":{},\"phase_requested_bytes\":{}",
            r.baseline_live_bytes, r.peak_live_bytes, r.peak_extra_bytes,
            r.end_live_bytes, r.phase_allocation_calls, r.phase_requested_bytes)
    }
}
fn main() { common::run::<Heap>(); }
