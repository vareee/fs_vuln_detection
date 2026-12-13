use serde_json::{Value, json};

#[path = "inspection/common.rs"]
mod common;
#[path = "inspection/memory.rs"]
mod memory;

#[global_allocator]
static ALLOCATOR: memory::CountingAllocator = memory::CountingAllocator;

struct MemoryProbe;
impl common::Probe for MemoryProbe {
    type State = usize;
    const KIND: &'static str = "heap";
    fn start() -> usize { memory::begin() }
    fn stop(baseline: usize) -> Value {
        let measured = memory::finish(baseline);
        json!({
            "baseline_live_bytes": measured.baseline_live_bytes,
            "peak_live_bytes": measured.peak_live_bytes,
            "peak_extra_bytes": measured.peak_extra_bytes,
            "end_live_bytes": measured.end_live_bytes,
            "phase_allocation_calls": measured.phase_allocation_calls,
            "phase_requested_bytes": measured.phase_requested_bytes
        })
    }
}

fn main() {
    let options = common::Options::parse(1);
    assert_eq!(options.iterations, 1, "run each memory sample in a fresh process");
    common::run::<MemoryProbe>(&options);
}
