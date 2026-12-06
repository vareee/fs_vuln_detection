#[path = "union_api/common.rs"]
mod common;
struct Time;
impl common::Probe for Time {
    type State = std::time::Instant;
    const KIND: &'static str = "time";
    fn start() -> Self::State { std::time::Instant::now() }
    fn stop(start: Self::State) -> String { format!("\"elapsed_ns\":{}", start.elapsed().as_nanos()) }
}
fn main() { common::run::<Time>(); }
