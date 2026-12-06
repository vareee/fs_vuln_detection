from pathlib import Path
import hashlib, json, os, re, shutil, subprocess, time

w=Path('/tmp/fs-label-table-2026-12-06');core=Path('/home/vare/projets/nir');p3=Path('/home/vare/projets/plonky3-fs-inspection');baseline=w/'test-baseline'
meta={'commands':{},'environment':{},'results':{},'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())}
def run(name,args,cwd,extra={}):
 env=os.environ.copy()
 for key in list(env):
  if key.startswith(('LLVM_','LD_','FS_CPU_','FS_INSPECTION_')):env.pop(key)
 env.pop('RUSTFLAGS',None);env.pop('CARGO_ENCODED_RUSTFLAGS',None)
 env.update(CARGO_TARGET_DIR=str(w/('baseline-target' if cwd==baseline else 'core-target')),CARGO_BUILD_JOBS='4',CARGO_PROFILE_DEV_DEBUG='0',CARGO_PROFILE_TEST_DEBUG='0',CARGO_INCREMENTAL='0')
 env.update(extra)
 meta['commands'][name]={'args':args,'cwd':str(cwd)}
 meta['environment'][name]={k:env.get(k) for k in ('CARGO_TARGET_DIR','CARGO_BUILD_JOBS','CARGO_PROFILE_DEV_DEBUG','CARGO_PROFILE_TEST_DEBUG','CARGO_INCREMENTAL','RUSTFLAGS','CARGO_ENCODED_RUSTFLAGS','FS_INSPECTION_EXPECT_PARALLEL','RAYON_NUM_THREADS')}
 (w/'test-validation.json').write_text(json.dumps(meta,indent=2)+'\n')
 print('starting',name,flush=True)
 with (w/(name+'.log')).open('w') as log:
  result=subprocess.run(args,cwd=cwd,env=env,stdout=log,stderr=subprocess.STDOUT)
 contents=(w/(name+'.log')).read_text()
 counts=re.findall(r'test result: ok\. (\d+) passed; (\d+) failed; (\d+) ignored;',contents)
 meta['results'][name]={'exit_code':result.returncode,'passed':sum(int(x[0]) for x in counts),'failed':sum(int(x[1]) for x in counts),'ignored':sum(int(x[2]) for x in counts),'suites':len(counts)}
 (w/'test-validation.json').write_text(json.dumps(meta,indent=2)+'\n')
 print(name,meta['results'][name],flush=True)
 if result.returncode:raise SystemExit(result.returncode)

baseline_source=(w/'transcript.before.rs').read_text()+'\n#[cfg(test)]\n#[path = "tests/support/origin_labels.rs"]\nmod origin_labels_tests;\n'
(baseline/'transcript.rs').write_text(baseline_source)
old_fixture=subprocess.check_output(['git','show','HEAD:tests/support/journal_storage.rs'],cwd=core)
assert hashlib.sha256(old_fixture).hexdigest()==json.loads((w/'core-before.json').read_text())['hashes']['tests/support/journal_storage.rs']
(baseline/'tests/support/journal_storage.rs').write_bytes(old_fixture)
prefix=(core/'tests/support/origin_labels.rs').read_text().split('// storage-specific assertions',1)[0]
(baseline/'tests/support/origin_labels.rs').write_text(prefix+'''\n#[test]
fn report_layout() {
    println!("LAYOUT ValueOrigin={} OriginJournal={} TaggedValue={} pointer={}",
        std::mem::size_of::<ValueOrigin>(), std::mem::size_of::<OriginJournal>(),
        std::mem::size_of::<TaggedValue>(), std::mem::size_of::<usize>());
}
''')
run('labels-baseline',['cargo','test','--offline','--locked','--lib','origin_labels_tests::test_'],baseline)
run('layout-before',['cargo','test','--offline','--locked','--lib','origin_labels_tests::report_layout','--','--nocapture'],baseline)
run('core-tests',['cargo','test','--offline','--locked'],core)
run('core-clippy',['cargo','clippy','--all-targets','--offline','--locked','--','-D','warnings'],core)
shutil.copyfile(core/'transcript.rs',baseline/'transcript.rs')
shutil.copyfile(core/'tests/support/journal_storage.rs',baseline/'tests/support/journal_storage.rs')
source=(core/'tests/support/origin_labels.rs').read_text()+'''\n#[test]
fn report_layout() {
    println!("LAYOUT ValueOrigin={} OriginJournal={} TaggedValue={} pointer={}",
        std::mem::size_of::<ValueOrigin>(), std::mem::size_of::<OriginJournal>(),
        std::mem::size_of::<TaggedValue>(), std::mem::size_of::<usize>());
}
'''
(baseline/'tests/support/origin_labels.rs').write_text(source)
run('layout-after',['cargo','test','--offline','--locked','--lib','origin_labels_tests::report_layout','--','--nocapture'],baseline)
for name,parallel,workers in [('p3-serial-tests','0','1'),('p3-parallel-tests','1','4')]:
 run(name,['cargo','test','--offline','--locked','-p','p3-uni-stark','-p','p3-fri','--features','fs-inspection'+(',parallel' if parallel=='1' else ''),'--','--test-threads=1'],p3,{'CARGO_TARGET_DIR':str(w/'p3-tests'),'FS_INSPECTION_EXPECT_PARALLEL':parallel,'RAYON_NUM_THREADS':workers})
meta['finished_utc']=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime())
meta['source_sha256']={name:hashlib.sha256((core/name).read_bytes()).hexdigest() for name in ['transcript.rs','tests/support/journal_storage.rs','tests/support/origin_labels.rs']}
for name in ['layout-before','layout-after']:
 meta['results'][name]['layout']=re.findall(r'LAYOUT .*',(w/(name+'.log')).read_text())[0]
(w/'test-validation.json').write_text(json.dumps(meta,indent=2)+'\n')
print('all correctness checks finished',flush=True)
