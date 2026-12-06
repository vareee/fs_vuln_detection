// temporary diagnostic only: weak pins identify allocations without increasing strong counts
use std::collections::{BTreeMap, HashMap};
use std::fs::{File, OpenOptions};
use std::io::{BufWriter, Write};
use std::path::PathBuf;
use std::sync::{Arc, Mutex, OnceLock, Weak};
use std::sync::atomic::{AtomicBool, Ordering};

static ACTIVE: AtomicBool = AtomicBool::new(false);
static STATE: OnceLock<Mutex<Option<State>>> = OnceLock::new();
const PATHS: [&str; 5] = ["empty", "pointer_equal", "content_equal", "subset", "allocated"];

struct State {
    directory: PathBuf,
    events: BufWriter<File>,
    pointers: HashMap<usize, usize>,
    allocations: Vec<(Weak<[usize]>, usize)>,
    contents: BTreeMap<Vec<usize>, usize>,
    counters: [u64; 5],
}

fn file(directory: &std::path::Path, name: &str) -> BufWriter<File> {
    BufWriter::new(OpenOptions::new().write(true).create_new(true).open(directory.join(name)).unwrap())
}

impl State {
    fn identity(&mut self, value: &Arc<[usize]>) -> (usize, usize) {
        let address = Arc::as_ptr(value) as *const usize as usize;
        if let Some(&id) = self.pointers.get(&address) {
            let (weak, content) = &self.allocations[id];
            // a weak pin retains the allocation, so its address cannot be recycled during capture
            assert_eq!(weak.as_ptr() as *const usize as usize, address);
            return (id, *content);
        }
        let next_content = self.contents.len();
        let content = *self.contents.entry(value.to_vec()).or_insert(next_content);
        let id = self.allocations.len();
        self.allocations.push((Arc::downgrade(value), content));
        self.pointers.insert(address, id);
        (id, content)
    }
}

pub fn start_at(directory: PathBuf) {
    assert!(!ACTIVE.swap(true, Ordering::SeqCst));
    std::fs::create_dir_all(&directory).unwrap();
    let mut events = file(&directory, "union_events.csv");
    writeln!(events, "sequence,left_allocation,right_allocation,output_allocation,left_content,right_content,output_content").unwrap();
    let mut state = STATE.get_or_init(|| Mutex::new(None)).lock().unwrap();
    assert!(state.is_none());
    *state = Some(State { directory, events, pointers: HashMap::new(), allocations: Vec::new(), contents: BTreeMap::new(), counters: [0; 5] });
}

pub fn start() { start_at(std::env::var_os("FS_UNION_TRACE_DIR").expect("trace output required").into()); }

pub fn path(index: usize) {
    if !ACTIVE.load(Ordering::Relaxed) { return; }
    let mut state = STATE.get().unwrap().lock().unwrap();
    state.as_mut().unwrap().counters[index] += 1;
}

pub fn allocated(left: &Arc<[usize]>, right: &Arc<[usize]>, output: &Arc<[usize]>) {
    if !ACTIVE.load(Ordering::Relaxed) { return; }
    let mut state = STATE.get().unwrap().lock().unwrap();
    let state = state.as_mut().unwrap();
    let (left_id, left_content) = state.identity(left);
    let (right_id, right_content) = state.identity(right);
    let (output_id, output_content) = state.identity(output);
    let sequence = state.counters[4];
    state.counters[4] += 1;
    writeln!(state.events, "{sequence},{left_id},{right_id},{output_id},{left_content},{right_content},{output_content}").unwrap();
}

pub fn stop() -> u64 {
    assert!(ACTIVE.swap(false, Ordering::SeqCst));
    let mut state = STATE.get().unwrap().lock().unwrap().take().unwrap();
    state.events.flush().unwrap();
    let mut allocations = file(&state.directory, "allocation_table.csv");
    writeln!(allocations, "allocation_id,content_id").unwrap();
    for (id, (_, content)) in state.allocations.iter().enumerate() {
        writeln!(allocations, "{id},{content}").unwrap();
    }
    let mut contents = file(&state.directory, "content_table.csv");
    writeln!(contents, "content_id,rounds").unwrap();
    for (rounds, id) in &state.contents {
        let text = rounds.iter().map(usize::to_string).collect::<Vec<_>>().join(";");
        writeln!(contents, "{id},{text}").unwrap();
    }
    let mut counters = file(&state.directory, "counters.csv");
    writeln!(counters, "path,count").unwrap();
    for (name, count) in PATHS.iter().zip(state.counters) { writeln!(counters, "{name},{count}").unwrap(); }
    state.counters[4]
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_union_trace_weak_identity() {
        let directory = std::env::temp_dir().join(format!("union-weak-selfcheck-{}", std::process::id()));
        std::fs::create_dir(&directory).unwrap();
        let mut state = State {
            events: file(&directory, "events.csv"), directory,
            pointers: HashMap::new(), allocations: Vec::new(), contents: BTreeMap::new(), counters: [0; 5]
        };
        let first = Arc::<[usize]>::from([2, 4]);
        let (first_id, first_content) = state.identity(&first);
        assert_eq!(Arc::strong_count(&first), 1);
        drop(first);
        assert!(state.allocations[first_id].0.upgrade().is_none());
        let next = Arc::<[usize]>::from([2, 4]);
        let (next_id, next_content) = state.identity(&next);
        assert_ne!(first_id, next_id);
        assert_eq!(first_content, next_content);
        assert_eq!(Arc::strong_count(&next), 1);
    }
}
