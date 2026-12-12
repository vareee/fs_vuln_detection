// exclusive phase accounting for the diagnostic benchmark only

pub const PHASE_NAMES: [&str; 12] = [
    "trace_commit", "quotient_commit", "air_quotient", "pcs_open", "pcs_evaluate",
    "pcs_reduce", "fri", "fri_commit", "fri_bind", "fri_fold", "fri_rollin", "fri_queries"
];

#[derive(Clone, Copy, Debug, Default)]
pub struct Counts {
    pub calls: u64,
    pub inclusive_wall_ns: u64,
    pub exclusive_wall_ns: u64,
    pub inclusive_cpu_ns: u64,
    pub exclusive_cpu_ns: u64,
}

struct Frame {
    id: u64,
    phase: usize,
    wall: u64,
    cpu: u64,
    child_wall: u64,
    child_cpu: u64,
}

pub struct Timeline {
    active: bool,
    start_wall: u64,
    start_cpu: u64,
    stack: Vec<Frame>,
    pub counts: [Counts; PHASE_NAMES.len()],
}

pub struct Totals {
    pub wall_ns: u64,
    pub process_cpu_ns: u64,
    pub unattributed_wall_ns: u64,
    pub unattributed_cpu_ns: u64,
}

impl Default for Timeline {
    fn default() -> Self {
        Self {
            active: false,
            start_wall: 0,
            start_cpu: 0,
            stack: Vec::with_capacity(16),
            counts: [Counts::default(); PHASE_NAMES.len()],
        }
    }
}

impl Timeline {
    pub fn begin(&mut self, wall: u64, cpu: u64) {
        assert!(!self.active && self.stack.is_empty(), "overlapping phase windows");
        self.counts.fill(Counts::default());
        self.start_wall = wall;
        self.start_cpu = cpu;
        self.active = true;
    }

    pub fn enter(&mut self, id: u64, phase: usize, wall: u64, cpu: u64) {
        assert!(self.active && phase < PHASE_NAMES.len(), "inactive or unknown phase");
        assert!(self.stack.len() < 16, "phase nesting exceeds preallocated capacity");
        self.stack.push(Frame { id, phase, wall, cpu, child_wall: 0, child_cpu: 0 });
    }

    pub fn exit(&mut self, id: u64, wall: u64, cpu: u64) {
        let frame = self.stack.pop().expect("phase exit without entry");
        assert_eq!(frame.id, id, "out-of-order phase exit");
        let elapsed_wall = wall.checked_sub(frame.wall).expect("wall clock went backwards");
        let elapsed_cpu = cpu.checked_sub(frame.cpu).expect("process CPU clock went backwards");
        let count = &mut self.counts[frame.phase];
        count.calls += 1;
        count.inclusive_wall_ns += elapsed_wall;
        count.inclusive_cpu_ns += elapsed_cpu;
        count.exclusive_wall_ns += elapsed_wall.checked_sub(frame.child_wall).expect("child wall exceeds parent");
        count.exclusive_cpu_ns += elapsed_cpu.checked_sub(frame.child_cpu).expect("child CPU exceeds parent");
        if let Some(parent) = self.stack.last_mut() {
            parent.child_wall += elapsed_wall;
            parent.child_cpu += elapsed_cpu;
        }
    }

    pub fn finish(&mut self, wall: u64, cpu: u64) -> Totals {
        assert!(self.active && self.stack.is_empty(), "unclosed phase at end of window");
        self.active = false;
        let wall_ns = wall.checked_sub(self.start_wall).expect("wall clock went backwards");
        let process_cpu_ns = cpu.checked_sub(self.start_cpu).expect("process CPU clock went backwards");
        let recorded_wall: u64 = self.counts.iter().map(|count| count.exclusive_wall_ns).sum();
        let recorded_cpu: u64 = self.counts.iter().map(|count| count.exclusive_cpu_ns).sum();
        Totals {
            wall_ns,
            process_cpu_ns,
            unattributed_wall_ns: wall_ns.checked_sub(recorded_wall).expect("phase wall exceeds window"),
            unattributed_cpu_ns: process_cpu_ns.checked_sub(recorded_cpu).expect("phase CPU exceeds window"),
        }
    }
}

#[cfg(test)]
mod tests {
    // cargo checks the harness-free bench without registering these standalone tests
    #[allow(unused_imports)]
    use super::*;

    #[test]
    fn nested_phases_are_not_counted_twice() {
        let mut timeline = Timeline::default();
        timeline.begin(0, 0);
        timeline.enter(1, 3, 10, 20);
        timeline.enter(2, 6, 30, 60);
        timeline.enter(3, 9, 40, 100);
        timeline.exit(3, 50, 140);
        timeline.exit(2, 70, 180);
        timeline.exit(1, 90, 200);
        let total = timeline.finish(100, 220);
        assert_eq!(timeline.counts[3].inclusive_wall_ns, 80);
        assert_eq!(timeline.counts[3].exclusive_wall_ns, 40);
        assert_eq!(timeline.counts[6].exclusive_wall_ns, 30);
        assert_eq!(timeline.counts[9].exclusive_wall_ns, 10);
        assert_eq!(total.unattributed_wall_ns, 20);
        assert_eq!(total.unattributed_cpu_ns, 40);
        assert_eq!(total.wall_ns, 100);
        assert_eq!(total.process_cpu_ns, 220);
    }

    #[test]
    fn repeated_siblings_accumulate_and_windows_reset() {
        let mut timeline = Timeline::default();
        timeline.begin(10, 100);
        timeline.enter(1, 9, 20, 110);
        timeline.exit(1, 30, 120);
        timeline.enter(2, 9, 40, 130);
        timeline.exit(2, 50, 160);
        let total = timeline.finish(60, 170);
        assert_eq!(timeline.counts[9].calls, 2);
        assert_eq!(timeline.counts[9].exclusive_wall_ns, 20);
        assert_eq!(timeline.counts[9].exclusive_cpu_ns, 40);
        assert_eq!(total.unattributed_wall_ns, 30);
        timeline.begin(100, 200);
        let total = timeline.finish(120, 240);
        assert_eq!(timeline.counts[9].calls, 0);
        assert_eq!(total.unattributed_wall_ns, 20);
        assert_eq!(total.unattributed_cpu_ns, 40);
    }

    #[test]
    #[should_panic(expected = "out-of-order phase exit")]
    fn out_of_order_exit_is_rejected() {
        let mut timeline = Timeline::default();
        timeline.begin(0, 0);
        timeline.enter(1, 3, 1, 1);
        timeline.enter(2, 6, 2, 2);
        timeline.exit(1, 3, 3);
    }

    #[test]
    #[should_panic(expected = "unclosed phase")]
    fn incomplete_window_is_rejected() {
        let mut timeline = Timeline::default();
        timeline.begin(0, 0);
        timeline.enter(1, 3, 1, 1);
        timeline.finish(10, 10);
    }

    #[test]
    #[should_panic(expected = "overlapping phase windows")]
    fn overlapping_windows_are_rejected() {
        let mut timeline = Timeline::default();
        timeline.begin(0, 0);
        timeline.begin(1, 1);
    }

    #[test]
    #[should_panic(expected = "process CPU clock went backwards")]
    fn backwards_cpu_clock_is_rejected() {
        let mut timeline = Timeline::default();
        timeline.begin(0, 0);
        timeline.enter(1, 3, 1, 10);
        timeline.exit(1, 2, 9);
    }
}
