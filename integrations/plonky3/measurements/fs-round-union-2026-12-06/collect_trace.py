from pathlib import Path
import subprocess,os,json,hashlib,itertools,time,csv
import argparse
parser=argparse.ArgumentParser()
parser.add_argument('--workspace',type=Path,default=Path('/tmp/fs-round-union-2026-12-06'))
args=parser.parse_args();w=args.workspace.resolve();binary=w/'inspection_union_trace';out=w/'traces';out.mkdir(exist_ok=False)
meta=json.loads((w/'trace-build-provenance.json').read_text());assert hashlib.sha256(binary.read_bytes()).hexdigest()==meta['sha256']
artifacts=[json.loads(line) for line in (w/'trace-build.jsonl').read_text().splitlines()]
rayon=[row for row in artifacts if row.get('reason')=='compiler-artifact' and row['target']['name']=='p3_maybe_rayon'];assert rayon and all('parallel' not in row['features'] for row in rayon)
cases=[dict(field=f,scenario=s,log_height=h,mode='full',repeat=0) for f,s,h in itertools.product(('baby-bear','goldilocks','koala-bear'),('fibonacci','preprocessing'),(12,14))]
cases += [dict(field='baby-bear',scenario='fibonacci',log_height=h,mode=m,repeat=0) for m,h in itertools.product(('native','disabled'),(12,14))]
cases += [dict(field='baby-bear',scenario='fibonacci',log_height=14,mode='full',repeat=1)]
env=os.environ.copy()
for key in list(env):
 if key.startswith(('FS_','LLVM_','LD_')):env.pop(key)
env['RAYON_NUM_THREADS']='1'
manifest={'started_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'binary_sha256':meta['sha256'],'cases':[],'note':'diagnostic capture only; retention pins and tracing overhead preclude heap/time claims'}
proof_sizes={}
for i,case in enumerate(cases):
 name=f"{i:02d}-{case['field']}-{case['scenario']}-{case['log_height']}-{case['mode']}-r{case['repeat']}";directory=out/name;env['FS_UNION_TRACE_DIR']=str(directory)
 cmd=['taskset','-c','0',str(binary),'--field',case['field'],'--scenario',case['scenario'],'--mode',case['mode'],'--phase','prove','--log-height',str(case['log_height']),'--max-log-arity','1','--log-blowup','2','--log-final-poly-len','0','--num-queries','16','--iterations','1','--warmup','0']
 process=subprocess.run(cmd,env=env,capture_output=True,text=True,check=True)
 (directory/'stdout.jsonl').write_text(process.stdout);(directory/'stderr.log').write_text(process.stderr)
 lines=process.stdout.splitlines();assert len(lines)==1;row=json.loads(lines[0]);assert row['metric']=='union_trace' and row['diagnostic_only'] and row['phase']=='prove' and row['iterations']==1 and row['warmup']==0 and not row['parallel'] and not row['debug_assertions']
 for key in ('field','scenario','log_height','mode'):assert row[key]==case[key]
 key=(case['field'],case['scenario'],case['log_height']);assert proof_sizes.setdefault(key,row['proof_bytes'])==row['proof_bytes']
 counters={r['path']:int(r['count']) for r in csv.DictReader((directory/'counters.csv').open())}
 assert counters['allocated']==row['captured_unions']
 if case['mode']!='full':assert all(v==0 for v in counters.values())
 hashes={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in directory.iterdir() if f.is_file()}
 manifest['cases'].append(dict(case,name=name,command=cmd,row=row,counters=counters,files_sha256=hashes))
 (out/'manifest.json').write_text(json.dumps(manifest,indent=2));print(name,counters,flush=True)
first=manifest['cases'][1];again=manifest['cases'][-1]
for name in ('union_events.csv','allocation_table.csv','content_table.csv','counters.csv'):
 assert first['files_sha256'][name]==again['files_sha256'][name],name
manifest['repeat_exact']=True;manifest['finished_utc']=time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime());(out/'manifest.json').write_text(json.dumps(manifest,indent=2))
print('all trace captures passed; controls zero and repeated Full capture identical',flush=True)
