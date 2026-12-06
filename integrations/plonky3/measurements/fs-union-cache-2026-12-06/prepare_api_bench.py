from pathlib import Path
import shutil
w=Path(__file__).resolve().parent; d=w/'core/examples/union_api';d.mkdir()
shutil.copyfile(w/'plonky3/uni-stark/benches/inspection/memory.rs',d/'memory.rs')
(d/'common.rs').write_text(r'''use fs_vuln_detection::{ChallengeSource, InspectionMode, TaggedValue, TranscriptInput, TranscriptInspector};
use std::hint::black_box;

// deterministic native fixture, not a cryptographic challenge generator
#[derive(Default)]
struct Backend { state: u64 }
impl TranscriptInput<u64> for Backend {
    type Value = u64;
    fn into_value(value: u64) -> u64 { value }
    fn observe(&mut self, _: &str, value: &u64) {
        self.state = self.state.wrapping_mul(257).wrapping_add(*value);
    }
}
impl ChallengeSource<u64> for Backend {
    type Parameters = ();
    fn sample(&mut self, _: &str, _: &()) -> u64 {
        self.state = self.state.wrapping_mul(65537).wrapping_add(7);
        7
    }
}

pub trait Probe {
    type State;
    fn start() -> Self::State;
    fn stop(state: Self::State) -> String;
    const KIND: &'static str;
}

fn sample<P: Probe>(fixture: &str, mode: InspectionMode, count: usize) -> (String, u64, u64) {
    let pair_count = if fixture == "repeat" { 1 } else { count };
    let rounds = if fixture == "unique_rounds" { 32 } else { 2 };
    let mut transcript = TranscriptInspector::with_backend_and_mode(Backend::default(), mode)
        .require_generator(false);
    let mut left: Vec<Option<TaggedValue<u64>>> = (0..pair_count).map(|_| None).collect();
    let mut right: Vec<Option<TaggedValue<u64>>> = (0..pair_count).map(|_| None).collect();
    let mut names = Vec::with_capacity(pair_count * 2);
    let mut challenge = None;
    for round in 0..rounds {
        for index in 0..pair_count {
            let start_round = index % (rounds - 1);
            if start_round == round {
                let name = format!("l{index}");
                left[index] = Some(transcript.add_message(&name, index as u64 % 97 + 1).unwrap());
                names.push(name);
            }
            if start_round + 1 == round {
                let name = format!("r{index}");
                right[index] = Some(transcript.add_message(&name, index as u64 % 89 + 2).unwrap());
                names.push(name);
            }
        }
        let inputs: Vec<_> = names.iter().map(String::as_str).collect();
        challenge = Some(transcript.sample_challenge::<u64>(&format!("e{round}"), &inputs, &()).unwrap());
    }
    let challenge = challenge.unwrap();
    let weighted: Vec<_> = left.into_iter().map(|value| (&challenge * value.unwrap()).unwrap()).collect();
    let right: Vec<_> = right.into_iter().map(Option::unwrap).collect();
    drop(names);
    let native_state = transcript.backend().state;
    let mut outputs = Vec::with_capacity(count);
    let measurement = P::start();
    for index in 0..count {
        let pair = if fixture == "repeat" { 0 } else { index };
        outputs.push((&weighted[pair] + &right[pair]).unwrap());
    }
    let measured = P::stop(measurement);
    assert_eq!(transcript.backend().state, native_state);
    let mut checksum = 0;
    for (index, output) in outputs.iter().enumerate() {
        let pair = if fixture == "repeat" { 0 } else { index as u64 };
        let expected = 7 * (pair % 97 + 1) + pair % 89 + 2;
        assert_eq!(*output.value(), expected);
        checksum += expected;
    }
    black_box((&transcript, &weighted, &right, &outputs));
    (measured, checksum, native_state)
}

pub fn run<P: Probe>() {
    let args: Vec<_> = std::env::args().skip(1).collect();
    assert_eq!(args.len(), 5);
    let fixture = args[0].as_str();
    assert!(["repeat", "unique_identity", "unique_rounds"].contains(&fixture));
    let mode = match args[1].as_str() { "full" => InspectionMode::Full, "disabled" => InspectionMode::Disabled, _ => panic!("mode") };
    let count: usize = args[2].parse().unwrap();
    let iterations: usize = args[3].parse().unwrap();
    let warmup: usize = args[4].parse().unwrap();
    assert!(count >= 31 && iterations > 0);
    if P::KIND == "heap" { assert_eq!(iterations, 1); }
    for _ in 0..warmup { black_box(sample::<P>(fixture, mode, count)); }
    for iteration in 0..iterations {
        let (measured, checksum, native_state) = sample::<P>(fixture, mode, count);
        println!("{{\"fixture\":\"{fixture}\",\"mode\":\"{}\",\"metric\":\"{}\",\"operations\":{count},\"iteration\":{iteration},\"iterations\":{iterations},\"warmup\":{warmup},\"checksum\":{checksum},\"backend_state\":{native_state},{measured}}}", args[1], P::KIND);
    }
}
''')
(w/'core/examples/union_api_time.rs').write_text(r'''#[path = "union_api/common.rs"]
mod common;
struct Time;
impl common::Probe for Time {
    type State = std::time::Instant;
    const KIND: &'static str = "time";
    fn start() -> Self::State { std::time::Instant::now() }
    fn stop(start: Self::State) -> String { format!("\"elapsed_ns\":{}", start.elapsed().as_nanos()) }
}
fn main() { common::run::<Time>(); }
''')
(w/'core/examples/union_api_memory.rs').write_text(r'''#[path = "union_api/common.rs"]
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
''')
print('public API benchmark sources prepared')
