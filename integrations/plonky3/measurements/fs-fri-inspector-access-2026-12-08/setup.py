from pathlib import Path
import hashlib,json,shutil,subprocess
W=Path(__file__).resolve().parent
previous=W.parent/'pcs-inspector-access-2026-12-07'
roots={'nir':Path('/home/vare/projets/nir'),'plonky3':Path('/home/vare/projets/plonky3-fs-inspection')}
def hashes(root):
 return {str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob('*') if p.is_file() and not any(part in ['.git','target','venv','__pycache__'] for part in p.relative_to(root).parts)}
for name,root in roots.items():
 state={'head':subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip(),'status':subprocess.check_output(['git','-C',str(root),'status','--porcelain=v1'],text=True),'hashes':hashes(root)}
 (W/(name+'-before.json')).write_text(json.dumps(state,indent=2)+'\n')
 for version in ['before','after']:
  shutil.copytree(root,W/version/name,ignore=shutil.ignore_patterns('.git','target','venv','__pycache__','measurements','coverage','validation','weak_fiat_shamir_test-main'))
for backend in ['serial','parallel']:
 src=previous/'builds/after'/backend;dst=W/'builds/before'/backend;dst.mkdir(parents=True)
 build=json.loads((src/'build.json').read_text())
 for key,h in build['source_sha256'].items():
  label,rel=key.split('/',1);p=W/'before'/('nir' if label=='mechanism' else 'plonky3')/rel
  assert hashlib.sha256(p.read_bytes()).hexdigest()==h,key
 for name in ['inspection_time','inspection_memory','build.json']:
  shutil.copy2(src/name,dst/name)
 for name,data in build['binaries'].items():assert hashlib.sha256((dst/name).read_bytes()).hexdigest()==data['sha256']
print('copied snapshots and validated post-0020 baselines')
