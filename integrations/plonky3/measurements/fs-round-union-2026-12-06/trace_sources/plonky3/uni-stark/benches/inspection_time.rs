use serde_json::{Value, json};
#[path = "inspection/common.rs"]
mod common;
struct UnionProbe;
impl common::Probe for UnionProbe {
    type State = ();
    const KIND: &'static str = "union_trace";
    fn start() { fs_vuln_detection::round_union_probe::start(); }
    fn stop(_: ()) -> Value {
        let count = fs_vuln_detection::round_union_probe::stop();
        json!({ "captured_unions": count, "diagnostic_only": true })
    }
}
fn main() { common::run::<UnionProbe>(&common::Options::parse(1)); }
