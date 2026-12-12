use std::cell::RefCell;
use std::ffi::c_long;
use std::sync::OnceLock;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::thread::ThreadId;
use std::time::Instant;

use serde_json::{Value, json};
use tracing::span::{Attributes, Id, Record};
use tracing::{Event, Metadata, Subscriber};

#[path = "inspection/common.rs"]
mod common;
#[path = "inspection/phase_timeline.rs"]
mod phase_timeline;

use phase_timeline::{PHASE_NAMES, Timeline};

#[repr(C)]
struct Timespec {
    seconds: c_long,
    nanos: c_long,
}

unsafe extern "C" {
    fn clock_gettime(clock: i32, time: *mut Timespec) -> i32;
}

static EPOCH: OnceLock<Instant> = OnceLock::new();
static OWNER: OnceLock<ThreadId> = OnceLock::new();
static COLLECT: AtomicBool = AtomicBool::new(false);
static ACTIVE: AtomicBool = AtomicBool::new(false);
static NEXT_ID: AtomicU64 = AtomicU64::new(1);

thread_local! {
    static TIMELINE: RefCell<Timeline> = RefCell::new(Timeline::default());
}

fn now() -> (u64, u64) {
    let wall = EPOCH.get().expect("phase epoch is initialized").elapsed().as_nanos();
    let mut time = Timespec { seconds: 0, nanos: 0 };
    // process CPU time counts all threads through CLOCK_PROCESS_CPUTIME_ID on Linux
    let result = unsafe { clock_gettime(2, &mut time) };
    assert_eq!(result, 0, "cannot read process CPU clock");
    assert!(time.seconds >= 0 && (0..1_000_000_000).contains(&time.nanos));
    (u64::try_from(wall).unwrap(), time.seconds as u64 * 1_000_000_000 + time.nanos as u64)
}

fn phase(metadata: &Metadata<'_>) -> Option<usize> {
    match (metadata.target(), metadata.name()) {
        ("p3_uni_stark::prover", "commit to trace data") => Some(0),
        ("p3_uni_stark::prover", "commit to quotient poly chunks") => Some(1),
        ("p3_uni_stark::prover", "quotient_values") => Some(2),
        ("fs_phase", "fs_pcs_open") => Some(3),
        ("fs_phase", "fs_pcs_evaluate") => Some(4),
        ("fs_phase", "fs_pcs_reduce") => Some(5),
        ("fs_phase", "fs_fri") => Some(6),
        ("fs_phase", "fs_fri_commit") => Some(7),
        ("fs_phase", "fs_fri_bind") => Some(8),
        ("fs_phase", "fs_fri_fold") => Some(9),
        ("fs_phase", "fs_fri_rollin") => Some(10),
        ("p3_fri::prover", "query phase") => Some(11),
        _ => None,
    }
}

struct PhaseSubscriber;

impl Subscriber for PhaseSubscriber {
    fn enabled(&self, metadata: &Metadata<'_>) -> bool {
        metadata.is_span() && phase(metadata).is_some()
    }

    fn new_span(&self, attributes: &Attributes<'_>) -> Id {
        let phase = phase(attributes.metadata()).expect("unexpected phase metadata");
        let serial = NEXT_ID.fetch_add(1, Ordering::Relaxed);
        assert!(serial < (u64::MAX >> 8), "phase id space exhausted");
        Id::from_u64((serial << 8) | phase as u64)
    }

    fn record(&self, _span: &Id, _values: &Record<'_>) {}
    fn record_follows_from(&self, _span: &Id, _follows: &Id) {}
    fn event(&self, _event: &Event<'_>) {}

    fn enter(&self, span: &Id) {
        if !ACTIVE.load(Ordering::Relaxed) {
            return;
        }
        assert_eq!(&std::thread::current().id(), OWNER.get().unwrap(), "phase entered on a worker");
        let (wall, cpu) = now();
        let id = span.into_u64();
        TIMELINE.with(|timeline| timeline.borrow_mut().enter(id, (id & 255) as usize, wall, cpu));
    }

    fn exit(&self, span: &Id) {
        if !ACTIVE.load(Ordering::Relaxed) {
            return;
        }
        assert_eq!(&std::thread::current().id(), OWNER.get().unwrap(), "phase exited on a worker");
        let (wall, cpu) = now();
        TIMELINE.with(|timeline| timeline.borrow_mut().exit(span.into_u64(), wall, cpu));
    }
}

struct PhaseProbe;

impl common::Probe for PhaseProbe {
    type State = ();
    const KIND: &'static str = "phase_profile";

    fn start() {
        let (wall, cpu) = now();
        TIMELINE.with(|timeline| timeline.borrow_mut().begin(wall, cpu));
        assert!(!ACTIVE.swap(true, Ordering::Relaxed));
    }

    fn stop((): ()) -> Value {
        let (wall, cpu) = now();
        assert!(ACTIVE.swap(false, Ordering::Relaxed));
        TIMELINE.with(|timeline| {
            let mut timeline = timeline.borrow_mut();
            let total = timeline.finish(wall, cpu);
            let phases: Vec<_> = PHASE_NAMES.iter().zip(&timeline.counts).map(|(name, count)| json!({
                "name": name,
                "calls": count.calls,
                "inclusive_wall_ns": count.inclusive_wall_ns,
                "exclusive_wall_ns": count.exclusive_wall_ns,
                "inclusive_cpu_ns": count.inclusive_cpu_ns,
                "exclusive_cpu_ns": count.exclusive_cpu_ns
            })).collect();
            if COLLECT.load(Ordering::Relaxed) {
                for name in ["trace_commit", "quotient_commit", "air_quotient", "pcs_open", "pcs_evaluate", "pcs_reduce", "fri", "fri_queries"] {
                    let index = PHASE_NAMES.iter().position(|candidate| *candidate == name).unwrap();
                    assert_eq!(timeline.counts[index].calls, 1, "missing or duplicate phase {name}");
                }
                assert!(timeline.counts[9].calls > 0, "expected a nontrivial FRI fold schedule");
                assert_eq!(timeline.counts[7].calls, timeline.counts[9].calls, "FRI commit/fold counts disagree");
            }
            json!({
                "collect_phases": COLLECT.load(Ordering::Relaxed),
                "wall_ns": total.wall_ns,
                "process_cpu_ns": total.process_cpu_ns,
                "unattributed_wall_ns": total.unattributed_wall_ns,
                "unattributed_cpu_ns": total.unattributed_cpu_ns,
                "phases": phases
            })
        })
    }
}

#[allow(clippy::assertions_on_constants)]
fn main() {
    assert!(cfg!(all(target_os = "linux", target_env = "gnu", target_arch = "x86_64")),
        "phase profiling requires Linux x86_64 glibc");
    assert!(!cfg!(debug_assertions), "phase profiling requires an optimized build");
    let collect = match std::env::var("FS_PHASE_COLLECT").as_deref() {
        Ok("0") => false,
        Ok("1") | Err(_) => true,
        Ok(_) => panic!("FS_PHASE_COLLECT must be 0 or 1"),
    };
    EPOCH.set(Instant::now()).unwrap();
    OWNER.set(std::thread::current().id()).unwrap();
    COLLECT.store(collect, Ordering::Relaxed);
    TIMELINE.with(|timeline| { let _ = timeline.borrow(); });
    if collect {
        tracing::subscriber::set_global_default(PhaseSubscriber).expect("phase subscriber already installed");
    }
    let options = common::Options::parse(10);
    assert!(matches!(options.phase, common::Phase::Prove), "phase profiling currently supports prove only");
    common::run::<PhaseProbe>(&options);
}
