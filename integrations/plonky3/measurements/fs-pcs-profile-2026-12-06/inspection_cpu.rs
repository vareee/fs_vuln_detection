use std::ffi::{CStr, c_char, c_void};
use std::sync::OnceLock;

use serde_json::{Value, json};

#[path = "inspection/common.rs"]
mod common;

#[link(name = "dl")]
unsafe extern "C" {
    fn dlsym(handle: *mut c_void, symbol: *const c_char) -> *mut c_void;
}

type Control = unsafe extern "C" fn();

struct CollectorControls {
    pause: Control,
    resume: Control,
}

static CONTROLS: OnceLock<CollectorControls> = OnceLock::new();

impl CollectorControls {
    fn load() -> Self {
        fn resolve(name: &CStr) -> Control {
            // a null handle is RTLD_DEFAULT on the supported Linux/glibc target
            let address = unsafe { dlsym(std::ptr::null_mut(), name.as_ptr()) };
            assert!(
                !address.is_null(),
                "CPU collector is missing; preload the diagnostic cpu_sampler library"
            );
            // the preloaded collector exports these controls with the void(void) C signature
            // its library remains loaded for this process's lifetime
            unsafe { std::mem::transmute::<*mut c_void, Control>(address) }
        }
        Self {
            pause: resolve(c"collector_pause"),
            resume: resolve(c"collector_resume"),
        }
    }
}

struct CpuProbe;

impl common::Probe for CpuProbe {
    type State = Control;
    const KIND: &'static str = "cpu_profile";

    fn start() -> Control {
        let collector = CONTROLS.get().expect("collector controls were not initialized");
        // resolve controls before setup so the sampled phase performs no symbol lookup
        unsafe { (collector.resume)() }
        collector.pause
    }

    fn stop(pause: Control) -> Value {
        // pause before JSON creation, proof comparison, verification or output cleanup
        unsafe { pause() }
        json!({ "collector_window_completed": true })
    }
}

// the existing harness excludes setup, warmups and external checks from probe windows
// the diagnostic sampler starts paused before main and checks single-thread ownership
#[allow(clippy::assertions_on_constants)]
fn main() {
    assert!(
        cfg!(all(target_os = "linux", target_env = "gnu", target_arch = "x86_64")),
        "CPU profiling requires Linux x86_64 glibc"
    );
    assert!(!cfg!(feature = "parallel"), "CPU profiling requires serial execution");
    assert!(!p3_maybe_rayon::PARALLEL_ENABLED, "CPU profiling requires the serial backend");
    assert!(!cfg!(debug_assertions), "CPU profiling requires an optimized build");
    let collector = CONTROLS.get_or_init(CollectorControls::load);
    unsafe { (collector.pause)() }
    common::run::<CpuProbe>(&common::Options::parse(30));
}
