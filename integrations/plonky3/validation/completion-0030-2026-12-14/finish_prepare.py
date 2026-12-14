import hashlib,json
from pathlib import Path
w=Path(__file__).resolve().parent
roots={'nir':Path('/home/vare/projets/nir'),'plonky3':Path('/home/vare/projets/plonky3-fs-inspection')}
out=w/'sources';package=out/'nir/integrations/plonky3'
state=json.loads((w/'before-state.json').read_text());steps=json.loads((w/'prepare-progress.json').read_text())
base=(package/'BASE_REVISION').read_text().strip()
asset=w/'prepare-assets';asset.mkdir(exist_ok=True)
lock=roots['nir']/'Cargo.lock'
assert not (out/'nir/Cargo.lock').exists()
(asset/'mechanism-Cargo.lock.snapshot').write_bytes(lock.read_bytes())
(out/'nir/Cargo.lock').write_bytes(lock.read_bytes())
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
report={'date':'2026-12-14','core_revision':state['nir']['head'],'upstream_revision':base,'patches':(package/'series').read_text().splitlines(),'commands':steps,'runtime_files_matched':len(expected),'source_sha256':expected,'asset_count':len(assets),'assets':assets,'dependency_paths':paths,'mechanism_lockfile_note':'Cargo.lock is ignored in the mechanism Git repository; supplied separately from the already-tested local snapshot for standalone core tests', 'mechanism_lockfile_sha256':hashlib.sha256(lock.read_bytes()).hexdigest(), 'initial_validation_issue':'the first runtime comparison stopped at absent nir/Cargo.lock after prepare.py had succeeded; no protocol or dependency resolution changed', 'full_prepare_py_executed':True,'network_operations':0,'commits_created':0}
(w/'prepare-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'prepared':True,'patches':len(report['patches']),'runtime_files_matched':len(expected),'assets_matched':len(assets),'dependency_paths':len(paths)}))
