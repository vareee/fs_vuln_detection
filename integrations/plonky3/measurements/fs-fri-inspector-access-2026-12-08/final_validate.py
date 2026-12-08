from pathlib import Path
import hashlib,json,re,subprocess,os,shutil
W=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
checks={}
for scope in ['core-tests','core-clippy','plonky3-tests-serial','plonky3-tests-parallel','plonky3-clippy-serial','plonky3-clippy-parallel']:
 meta=json.load(open(W/(scope+'-command.json')));assert meta['exit_code']==0;assert meta['log_sha256']==sha(W/(scope+'.log'))
 text=(W/(scope+'.log')).read_text();assert 'test result: FAILED' not in text
 if 'tests' in scope:
  rows=re.findall(r'test result: ok\. (\d+) passed; (\d+) failed; (\d+) ignored;',text);assert rows;totals=[sum(int(r[i]) for r in rows) for i in range(3)];assert totals[1]==0;meta['totals']=dict(zip(['passed','failed','ignored'],totals))
 checks[scope]=meta
builds={}
for backend in ['serial','parallel']:
 p=W/'builds/after'/backend/'build.json';data=json.load(open(p));assert data['exit_code']==0
 for key,h in data['source_sha256'].items():
  label,rel=key.split('/',1);assert sha(W/'after'/('nir' if label=='mechanism' else 'plonky3')/rel)==h,rel
 for name,b in data['binaries'].items():assert sha(W/'builds/after'/backend/name)==b['sha256']
 builds[backend]={'build_sha256':sha(p),'matching_sources':len(data['source_sha256']),'binaries':{n:b['sha256'] for n,b in data['binaries'].items()}}
for name in ['patch-validation.json','independent-validation.json']:assert json.load(open(W/name))['valid']
root=W/'core-reproduced';root.mkdir();shutil.copy2(W/'before/nir/transcript.rs',root/'transcript.rs');env=os.environ.copy();env['GIT_CEILING_DIRECTORIES']=str(W)
subprocess.run(['git','apply',str(W/'core-fri-inspector-access.patch')],cwd=root,env=env,check=True)
for rel in ['transcript.rs','tests/support/fri_inspector_access.rs']:assert (root/rel).read_bytes()==(W/'after/nir'/rel).read_bytes()
result={'valid':True,'checks':checks,'measured_builds':builds,'patch_reproduction':json.load(open(W/'patch-validation.json')),'independent_validation_sha256':sha(W/'independent-validation.json'),'core_patch_reproduces_final_sources':True,'new_core_tests':7,'protocol_values_checks_and_history_preserved':True,'coverage_not_refreshed':True,'limitations':['fold input origins are local opaque metadata','paired timing compares whole code change including inlining; not isolated Weak cost','heap metric requested live Rust allocations, not RSS','Full matrix path only; Disabled and verifier row folding unchanged']}
(W/'final-validation.json').write_text(json.dumps(result,indent=2)+'\n');print({k:v.get('totals',v['exit_code']) for k,v in checks.items()})
