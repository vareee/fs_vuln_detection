use std::time::Instant;
use serde_json::{Value, json};

#[path = "inspection/common.rs"]
mod common;

struct TimeProbe;
impl common::Probe for TimeProbe {
    type State = Instant;
    const KIND: &'static str = "time";
    fn start() -> Instant { Instant::now() }
    fn stop(start: Instant) -> Value {
        let elapsed_ns = u64::try_from(start.elapsed().as_nanos()).expect("elapsed time overflow");
        json!({ "elapsed_ns": elapsed_ns })
    }
}

fn main() {
    common::run::<TimeProbe>(&common::Options::parse(30));
}
