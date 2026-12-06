from pathlib import Path
import hashlib, json, os, re, shutil, subprocess, time

work=Path(__file__).resolve().parent/'layout'
core=Path('/home/vare/projets/nir')
work.mkdir()
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
probe='''
#[cfg(test)]
mod union_cache_layout_probe {
    use super::*;
    use std::alloc::{GlobalAlloc, Layout, System};
    use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
    static ACTIVE: AtomicBool = AtomicBool::new(false);
    static CALLS: AtomicUsize = AtomicUsize::new(0);
    struct Counter;
    #[global_allocator]
    static ALLOCATOR: Counter = Counter;
    unsafe impl GlobalAlloc for Counter {
        unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
            if ACTIVE.load(Ordering::Relaxed) { CALLS.fetch_add(1, Ordering::Relaxed); }
            unsafe { System.alloc(layout) }
        }
        unsafe fn alloc_zeroed(&self, layout: Layout) -> *mut u8 {
            if ACTIVE.load(Ordering::Relaxed) { CALLS.fetch_add(1, Ordering::Relaxed); }
            unsafe { System.alloc_zeroed(layout) }
        }
        unsafe fn realloc(&self, ptr: *mut u8, layout: Layout, size: usize) -> *mut u8 {
            if ACTIVE.load(Ordering::Relaxed) { CALLS.fetch_add(1, Ordering::Relaxed); }
            unsafe { System.realloc(ptr, layout, size) }
        }
        unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout) {
            unsafe { System.dealloc(ptr, layout) }
        }
    }
    #[test]
    fn layout() {
        CALLS.store(0, Ordering::Relaxed);
        ACTIVE.store(true, Ordering::Relaxed);
        let journal = std::hint::black_box(OriginJournal::default());
        ACTIVE.store(false, Ordering::Relaxed);
        let allocations = CALLS.load(Ordering::Relaxed);
        assert_eq!(allocations, 0);
        assert_eq!(journal.current.capacity(), 0);
        assert_eq!(journal.chunks.capacity(), 0);
        assert_eq!(journal.labels.capacity(), 0);
        println!("LAYOUT origin={} journal={} tagged_value={} tagged_u64={} pointer={} default_allocations={} debug={}",
            std::mem::size_of::<ValueOrigin>(), std::mem::size_of::<OriginJournal>(),
            std::mem::size_of::<TaggedValue>(), std::mem::size_of::<TaggedValue<u64>>(),
            std::mem::size_of::<usize>(), allocations, cfg!(debug_assertions));
        EXTRA
    }
}
'''
meta={'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'checks':[],'actual_transcript_sha256':sha(core/'transcript.rs')}
for version in ['before','after']:
    copy=work/version
    copy.mkdir()
    for file in list(core.glob('*.rs'))+[core/'Cargo.toml',core/'Cargo.lock']:
        shutil.copyfile(file,copy/file.name)
    for name in ['tests','benches','examples']:
        shutil.copytree(core/name,copy/name)
    if version=='before':
        source=subprocess.check_output(['git','-C',str(core),'show','HEAD:transcript.rs'],text=True)
    else:
        source=(core/'transcript.rs').read_text()
    (work/('transcript.'+version+'.rs')).write_text(source)
    extra=''
    if version=='after':
        extra='''assert!(journal.round_union.is_none());
        println!("CACHE entry={} option={} max_inputs={}", std::mem::size_of::<RoundUnion>(),
            std::mem::size_of::<Option<RoundUnion>>(), ROUND_UNION_MAX_INPUTS);'''
    (copy/'transcript.rs').write_text(source+probe.replace('EXTRA',extra))
    for profile in ['debug','release']:
        env=os.environ.copy()
        for key in list(env):
            if key.startswith(('LLVM_', 'LD_', 'FS_')): env.pop(key)
        env.pop('RUSTFLAGS',None);env.pop('CARGO_ENCODED_RUSTFLAGS',None)
        settings={'CARGO_BUILD_JOBS':'4','CARGO_PROFILE_DEV_DEBUG':'0','CARGO_PROFILE_TEST_DEBUG':'0','CARGO_INCREMENTAL':'0','CARGO_TARGET_DIR':str(work/('target-'+version))}
        env.update(settings)
        command=['cargo','test','--offline','--locked','--lib']
        if profile=='release': command+=['--release']
        command+=['union_cache_layout_probe::layout','--','--nocapture','--test-threads=1']
        name=version+'-'+profile
        before_sha=sha(copy/'transcript.rs')
        print('starting layout',name,flush=True)
        with (work/(name+'.log')).open('w') as log:
            process=subprocess.run(command,cwd=copy,env=env,stdout=log,stderr=subprocess.STDOUT)
        assert process.returncode==0,name
        assert before_sha==sha(copy/'transcript.rs')
        output=(work/(name+'.log')).read_text()
        line=re.search(r'LAYOUT origin=(\d+) journal=(\d+) tagged_value=(\d+) tagged_u64=(\d+) pointer=(\d+) default_allocations=(\d+) debug=(true|false)',output)
        assert line,name
        values=dict(zip(['origin','journal','tagged_value','tagged_u64','pointer','default_allocations'],map(int,line.groups()[:6])))
        values['debug']=line.group(7)=='true'
        assert values['origin']==72 and values['journal']==(72 if version=='before' else 120)
        assert values['tagged_value']==(184 if profile=='debug' else 168)
        assert values['tagged_u64']==48 and values['default_allocations']==0
        if version=='after':
            cache=re.search(r'CACHE entry=(\d+) option=(\d+) max_inputs=(\d+)',output)
            assert cache and tuple(map(int,cache.groups()))==(48,48,16)
            values.update(cache_entry=48,cache_option=48,max_inputs=16)
        meta['checks'].append({'version':version,'profile':profile,'command':command,'cwd':str(copy),'environment':settings,'source_sha256':before_sha,'layout':values,'exit_code':process.returncode})
        (work/'layout-validation.json').write_text(json.dumps(meta,indent=2)+'\n')
        print(name,values,flush=True)
assert sha(core/'transcript.rs')==meta['actual_transcript_sha256']
meta['valid']=True
meta['finished_utc']=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())
(work/'layout-validation.json').write_text(json.dumps(meta,indent=2)+'\n')
print('all layout checks finished',flush=True)
