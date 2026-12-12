from pathlib import Path
import hashlib,json,os,subprocess,time
root=Path(__file__).resolve().parent
out=root/'selfchecks/final128'
out.mkdir(exist_ok=False)
artifacts=['cpu_sampler_parallel.c','cpu_sampler_parallel.so','cpu_sampler_parallel_selfcheck.c','cpu_sampler_parallel_selfcheck','inspection_parallel_cpu.rs']
hashes={n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in artifacts}
cases=[('serial','0',1,0,{}),('one-worker','1',2,0,{}),('parallel','4',5,0,{}),('wrong-owner','wrong-owner',2,97,{}),('wrong-count','0',2,97,{}),('overflow','0',1,97,{'FS_CPU_MAX_SAMPLES':'1'}),('late-thread','late-thread',1,97,{}),('worker-exit','worker-exit',2,97,{}),('handler-nodefer','handler-nodefer',1,97,{}),('handler-reset','handler-reset',1,97,{}),('handler-noinfo','handler-noinfo',1,97,{}),('invalid-count','0',1,97,{'FS_CPU_EXPECT_THREADS':'1junk'})]
runs=[]
for name,arg,threads,expected,extra in cases:
 env=dict(os.environ)
 for key in list(env):
  if key.startswith(('LD_','FS_CPU_','LLVM_','FS_INSPECTION_')): env.pop(key)
 env.update(FS_CPU_OUTPUT=str(out/(name+'.jsonl')),FS_CPU_EXPECT_THREADS=str(threads),LD_PRELOAD=str(root/'cpu_sampler_parallel.so'))
 env.update(extra)
 command=[str(root/'cpu_sampler_parallel_selfcheck'),arg]
 started=time.time_ns()
 with (out/(name+'.stdout')).open('wb') as stdout,(out/(name+'.stderr')).open('wb') as stderr:
  result=subprocess.run(command,env=env,stdout=stdout,stderr=stderr,timeout=20)
 assert result.returncode==expected,(name,result.returncode)
 runs.append(dict(name=name,command=command,environment={k:v for k,v in env.items() if k.startswith(('LD_','FS_CPU_'))},expected_threads=threads,expected_exit=expected,exit_code=result.returncode,started_ns=started,finished_ns=time.time_ns()))
 (out/'runs.json').write_text(json.dumps({'artifacts_sha256':hashes,'runs':runs},indent=2)+'\n')
 print(name,result.returncode,flush=True)
assert {n:hashlib.sha256((root/n).read_bytes()).hexdigest() for n in artifacts}==hashes
flags=subprocess.check_output(['readelf','-d',str(root/'cpu_sampler_parallel.so')],text=True)
assert 'BIND_NOW' in flags
(out/'linker-flags.txt').write_text(flags)
