import hashlib,json,os,subprocess,time
from pathlib import Path
w=Path(__file__).resolve().parent
roots={'nir':Path('/home/vare/projets/nir'),'plonky3':Path('/home/vare/projets/plonky3-fs-inspection')}
out=w/'sources';out.mkdir(exist_ok=True)
env={**os.environ,'GIT_OPTIONAL_LOCKS':'0'}
def run(cmd,cwd=None):
 p=subprocess.run(cmd,cwd=cwd,env=env,capture_output=True,text=True)
 steps.append({'command':cmd,'cwd':str(cwd) if cwd else None,'exit_code':p.returncode,'stdout':p.stdout,'stderr':p.stderr})
 (w/'prepare-progress.json').write_text(json.dumps(steps,ensure_ascii=False,indent=2)+'\n')
 if p.returncode:raise RuntimeError(p.stderr)
 return p.stdout
steps=[]
state={}
for name,root in roots.items():
 tracked=subprocess.check_output(['git','-C',str(root),'ls-files','-z','--cached','--others','--exclude-standard'],env=env).decode().split('\0')
 state[name]={'head':subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],env=env,text=True).strip(),'index':subprocess.check_output(['git','-C',str(root),'diff','--cached','--name-status'],env=env,text=True),'refs':subprocess.check_output(['git','-C',str(root),'for-each-ref','--format=%(refname) %(objectname)','refs/remotes'],env=env,text=True),'files':{p:hashlib.sha256((root/p).read_bytes()).hexdigest() for p in tracked if p and (root/p).is_file()}}
(w/'before-state.json').write_text(json.dumps(state,ensure_ascii=False,indent=2)+'\n')
base=(roots['nir']/'integrations/plonky3/BASE_REVISION').read_text().strip()
for name,revision in [('nir',state['nir']['head']),('plonky3',base)]:
 assert not (out/name).exists()
 run(['git','clone','--no-hardlinks','--no-checkout',str(roots[name]),str(out/name)])
 run(['git','checkout','--detach',revision],out/name)
print('clean local clones ready',flush=True)
run(['python3',str(out/'nir/integrations/plonky3/prepare.py'),str(out/'plonky3')])
expected=json.loads((roots['nir']/'integrations/plonky3/validation/pcs-arithmetic-access-2026-12-14/candidate-source-sha256.json').read_text())
for key,digest in expected.items():
 name,relative=key.split('/',1);p=out/name/relative
 assert p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==digest,key
assets=[]
package=out/'nir/integrations/plonky3'
for directory in ['measurements']:
 for p in (package/directory).rglob('*'):
  if p.is_file():
   dest=out/'plonky3/uni-stark'/p.relative_to(package)
   assert dest.is_file() and dest.read_bytes()==p.read_bytes(),str(dest)
   assets.append({'source':str(p.relative_to(out/'nir')),'target':str(dest.relative_to(out/'plonky3')),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
reports=['PERFORMANCE.md','PROFILING.md','OPTIMIZATION.md','JOURNAL.md','JOURNAL_SPEED.md','DISABLED.md','FULL.md','SCALING.md','PCS_PERFORMANCE.md','PCS_PROFILING.md','OWNED_ARITHMETIC.md','JOURNAL_LABELS.md','ROUND_UNIONS.md','UNION_CACHE.md','PARALLEL_PERFORMANCE.md','FINAL_PERFORMANCE.md','PCS_INSPECTOR_ACCESS.md','FRI_INSPECTOR_ACCESS.md']
for report in reports:
 p=package/report;dest=out/'plonky3/uni-stark'/report;assert dest.read_bytes()==p.read_bytes()
 assets.append({'source':str(p.relative_to(out/'nir')),'target':str(dest.relative_to(out/'plonky3')),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
p=package/'Cargo.lock.snapshot';assert (out/'plonky3/Cargo.lock').read_bytes()==p.read_bytes()
assets.append({'source':str(p.relative_to(out/'nir')),'target':'Cargo.lock','sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
paths=[]
for name in ['challenger','dft','fri','uni-stark']:
 p=out/'plonky3'/name/'Cargo.toml';assert p.read_text().count('fs_vuln_detection = { path = "../../nir", optional = true }')==1
 assert (p.parent/'../../nir').resolve()==(out/'nir').resolve();paths.append(str(p.relative_to(out/'plonky3')))
report={'date':'2026-12-14','core_revision':state['nir']['head'],'upstream_revision':base,'patches':(package/'series').read_text().splitlines(),'commands':steps,'runtime_files_matched':len(expected),'source_sha256':expected,'asset_count':len(assets),'assets':assets,'dependency_paths':paths,'full_prepare_py_executed':True,'network_operations':0,'commits_created':0}
(w/'prepare-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'prepared':True,'patches':len(report['patches']),'runtime_files_matched':len(expected),'assets_matched':len(assets),'dependency_paths':len(paths)}))
