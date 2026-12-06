use std::hint::black_box;
use std::sync::Arc;
use std::time::Instant;

#[cfg(count_alloc)]
mod allocation {
    use std::alloc::{GlobalAlloc, Layout, System};
    use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
    pub struct Counting;
    static ACTIVE: AtomicBool = AtomicBool::new(false);
    static LIVE: AtomicUsize = AtomicUsize::new(0);
    static PEAK: AtomicUsize = AtomicUsize::new(0);
    static CALLS: AtomicUsize = AtomicUsize::new(0);
    static BYTES: AtomicUsize = AtomicUsize::new(0);
    fn add(size: usize) {
        let live = LIVE.fetch_add(size, Ordering::Relaxed) + size;
        if ACTIVE.load(Ordering::Relaxed) {
            CALLS.fetch_add(1, Ordering::Relaxed);
            BYTES.fetch_add(size, Ordering::Relaxed);
            PEAK.fetch_max(live, Ordering::Relaxed);
        }
    }
    unsafe impl GlobalAlloc for Counting {
        unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
            let p = unsafe { System.alloc(layout) };
            if !p.is_null() { add(layout.size()); }
            p
        }
        unsafe fn alloc_zeroed(&self, layout: Layout) -> *mut u8 {
            let p = unsafe { System.alloc_zeroed(layout) };
            if !p.is_null() { add(layout.size()); }
            p
        }
        unsafe fn dealloc(&self, p: *mut u8, layout: Layout) {
            LIVE.fetch_sub(layout.size(), Ordering::Relaxed);
            unsafe { System.dealloc(p, layout); }
        }
        unsafe fn realloc(&self, p: *mut u8, layout: Layout, size: usize) -> *mut u8 {
            let q = unsafe { System.realloc(p, layout, size) };
            if !q.is_null() {
                LIVE.fetch_sub(layout.size(), Ordering::Relaxed);
                add(size);
            }
            q
        }
    }
    pub fn start() -> usize {
        let live = LIVE.load(Ordering::Relaxed);
        PEAK.store(live, Ordering::Relaxed);
        CALLS.store(0, Ordering::Relaxed);
        BYTES.store(0, Ordering::Relaxed);
        ACTIVE.store(true, Ordering::Relaxed);
        live
    }
    pub fn stop(base: usize) -> (usize, usize, usize, usize) {
        ACTIVE.store(false, Ordering::Relaxed);
        (PEAK.load(Ordering::Relaxed)-base, CALLS.load(Ordering::Relaxed),
            BYTES.load(Ordering::Relaxed), LIVE.load(Ordering::Relaxed)-base)
    }
}
#[cfg(count_alloc)]
#[global_allocator]
static ALLOCATOR: allocation::Counting = allocation::Counting;

type Set = Arc<[usize]>;
struct Entry { left: Set, right: Set, result: Set }
struct Cache { entries: Vec<Entry>, next: usize, capacity: usize, identity: bool }
impl Cache {
    fn new(capacity: usize, identity: bool) -> Self {
        Self { entries: Vec::with_capacity(capacity), next: 0, capacity, identity }
    }
    fn same(&self, left: &Set, right: &Set) -> bool {
        Arc::ptr_eq(left, right) || (!self.identity && left.as_ref() == right.as_ref())
    }
    fn get(&self, left: &Set, right: &Set) -> Option<Set> {
        self.entries.iter().find(|entry|
            (self.same(left, &entry.left) && self.same(right, &entry.right))
                || (self.same(left, &entry.right) && self.same(right, &entry.left)))
            .map(|entry| Arc::clone(&entry.result))
    }
    fn insert(&mut self, left: &Set, right: &Set, result: &Set) {
        let entry = Entry { left: Arc::clone(left), right: Arc::clone(right), result: Arc::clone(result) };
        if self.entries.len() < self.capacity { self.entries.push(entry); }
        else { self.entries[self.next] = entry; }
        self.next = (self.next + 1) % self.capacity;
    }
}

// the existing fast paths and allocating merge are retained verbatim in meaning
#[inline(never)]
fn merge_plain(left: &Set, right: &Set) -> Set {
    if Arc::ptr_eq(left, right) || left == right { return Arc::clone(left); }
    let (smaller, larger) = if left.len() < right.len() { (left, right) } else { (right, left) };
    if smaller.len() < larger.len() {
        let mut index = 0;
        for round in larger.iter() {
            if smaller.get(index) == Some(round) {
                index += 1;
                if index == smaller.len() { return Arc::clone(larger); }
            }
        }
    }
    let mut merged = Vec::with_capacity(left.len() + right.len());
    let (mut li, mut ri) = (0, 0);
    while li < left.len() && ri < right.len() {
        match left[li].cmp(&right[ri]) {
            std::cmp::Ordering::Less => { merged.push(left[li]); li += 1; }
            std::cmp::Ordering::Greater => { merged.push(right[ri]); ri += 1; }
            std::cmp::Ordering::Equal => { merged.push(left[li]); li += 1; ri += 1; }
        }
    }
    merged.extend_from_slice(&left[li..]);
    merged.extend_from_slice(&right[ri..]);
    let result: Set = merged.into();
    result
}

#[inline(never)]
fn merge(left: &Set, right: &Set, cache: &mut Cache) -> Set {
    if Arc::ptr_eq(left, right) || left == right { return Arc::clone(left); }
    let (smaller, larger) = if left.len() < right.len() { (left, right) } else { (right, left) };
    if smaller.len() < larger.len() {
        let mut index = 0;
        for round in larger.iter() {
            if smaller.get(index) == Some(round) {
                index += 1;
                if index == smaller.len() { return Arc::clone(larger); }
            }
        }
    }
    let eligible = cache.capacity != 0 && left.len() + right.len() <= 16;
    if eligible {
        if let Some(value) = cache.get(left, right) { return value; }
    }
    let mut merged = Vec::with_capacity(left.len() + right.len());
    let (mut li, mut ri) = (0, 0);
    while li < left.len() && ri < right.len() {
        match left[li].cmp(&right[ri]) {
            std::cmp::Ordering::Less => { merged.push(left[li]); li += 1; }
            std::cmp::Ordering::Greater => { merged.push(right[ri]); ri += 1; }
            std::cmp::Ordering::Equal => { merged.push(left[li]); li += 1; ri += 1; }
        }
    }
    merged.extend_from_slice(&left[li..]);
    merged.extend_from_slice(&right[ri..]);
    let result: Set = merged.into();
    if eligible { cache.insert(left, right, &result); }
    result
}

fn fixture(name: &str, count: usize) -> Vec<(Set, Set)> {
    let pool_count = match name { "working8" => 8, "working65" => 65, _ => 1 };
    let pool: Vec<_> = (0..pool_count).map(|i| (Arc::from([i*2]), Arc::from([i*2+1]))).collect();
    (0..count).map(|i| match name {
        "repeat_shared" | "working8" | "working65" => pool[i%pool_count].clone(),
        "repeat_distinct" => (Arc::from([0]), Arc::from([1])),
        "unique" => (Arc::from([i*2]), Arc::from([i*2+1])),
        "large_repeat" => (Arc::from((0..9).map(|j|j*2).collect::<Vec<_>>()), Arc::from((0..9).map(|j|j*2+1).collect::<Vec<_>>())),
        "subset" => (Arc::from([0]), Arc::from([0,1])),
        _ => panic!("unknown fixture")
    }).collect()
}
struct Trace { slots: Vec<Option<Set>>, events: Vec<(usize,usize,usize)>, expected: Vec<Vec<usize>> }
fn trace_fixture(directory: &str) -> Trace {
    use std::collections::{HashMap, HashSet};
    let directory = std::path::Path::new(directory);
    let text = std::fs::read_to_string(directory.join("content_table.csv")).unwrap();
    let contents: HashMap<usize, Vec<usize>> = text.lines().skip(1).map(|line| {
        let (id, rounds) = line.split_once(',').unwrap();
        let rounds = rounds.trim_matches('"');
        (id.parse().unwrap(), rounds.split(';').filter(|s|!s.is_empty()).map(|s|s.parse().unwrap()).collect())
    }).collect();
    let text = std::fs::read_to_string(directory.join("union_events.csv")).unwrap();
    let records: Vec<Vec<usize>> = text.lines().skip(1).map(|line|line.split(',').map(|s|s.parse().unwrap()).collect()).collect();
    let events: Vec<_> = records.iter().map(|r|(r[1],r[2],r[3])).collect();
    let generated: HashSet<_> = events.iter().map(|r|r.2).collect();
    let expected = records.iter().map(|r|contents[&r[6]].clone()).collect();
    let text = std::fs::read_to_string(directory.join("allocation_table.csv")).unwrap();
    let allocations: Vec<(usize,usize)> = text.lines().skip(1).map(|line| {
        let (a,c)=line.split_once(',').unwrap(); (a.parse().unwrap(),c.parse().unwrap())
    }).collect();
    let mut slots = vec![None; allocations.iter().map(|r|r.0).max().unwrap()+1];
    for (a,c) in allocations { if !generated.contains(&a) { slots[a]=Some(Arc::from(contents[&c].clone())); } }
    Trace { slots, events, expected }
}
fn main() {
    let args: Vec<_> = std::env::args().collect();
    let name = &args[1];
    let capacity: usize = args[2].parse().unwrap();
    let identity = args[3] == "identity";
    let count: usize = args[4].parse().unwrap();
    let mut trace = name.strip_prefix("trace:").map(trace_fixture);
    let inputs = if trace.is_some() { Vec::new() } else { fixture(name, count) };
    let count = trace.as_ref().map_or(count, |t|t.events.len());
    let mut outputs = Vec::with_capacity(if trace.is_some() {0} else {count});
    #[cfg(count_alloc)]
    let base = allocation::start();
    let start = Instant::now();
    let mut cache = Cache::new(capacity, identity);
    if let Some(trace) = &mut trace {
        for &(li, ri, oi) in &trace.events {
            let left = trace.slots[li].as_ref().unwrap();
            let right = trace.slots[ri].as_ref().unwrap();
            let result = if capacity == 0 { merge_plain(black_box(left), black_box(right)) }
                else { merge(black_box(left), black_box(right), &mut cache) };
            assert!(trace.slots[oi].is_none());
            trace.slots[oi] = Some(black_box(result));
        }
    } else if capacity == 0 {
        for (left, right) in &inputs { outputs.push(black_box(merge_plain(black_box(left), black_box(right)))); }
    } else {
        for (left, right) in &inputs { outputs.push(black_box(merge(black_box(left), black_box(right), &mut cache))); }
    }
    let elapsed = start.elapsed().as_nanos();
    #[cfg(count_alloc)]
    let stats = allocation::stop(base);
    #[cfg(not(count_alloc))]
    let stats = (0,0,0,0);
    let mut checksum: usize = outputs.iter().map(|value|value.iter().sum::<usize>()).sum();
    if let Some(trace) = &trace {
        for ((_,_,oi), expected) in trace.events.iter().zip(&trace.expected) {
            let value = trace.slots[*oi].as_ref().unwrap();
            assert_eq!(value.as_ref(), expected);
            checksum += value.iter().sum::<usize>();
        }
    }
    for ((left, right), result) in inputs.iter().zip(&outputs) {
        let mut expected = left.to_vec(); expected.extend_from_slice(right);
        expected.sort_unstable(); expected.dedup();
        assert_eq!(result.as_ref(), expected);
    }
    println!("{{\"fixture\":\"{}\",\"capacity\":{},\"key\":\"{}\",\"operations\":{},\"elapsed_ns\":{},\"peak_extra_bytes\":{},\"allocation_calls\":{},\"requested_bytes\":{},\"end_extra_bytes\":{},\"checksum\":{},\"entry_bytes\":{},\"header_bytes\":{}}}",
        name,capacity,if identity {"identity"} else {"semantic"},count,elapsed,stats.0,stats.1,stats.2,stats.3,checksum,std::mem::size_of::<Entry>(),std::mem::size_of::<Cache>());
    black_box(trace);
    black_box(outputs);
    black_box(cache);
}
