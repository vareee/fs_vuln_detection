from pathlib import Path
import hashlib,json,shutil,tarfile
W=Path(__file__).resolve().parent
out=W/'bundle';out.mkdir(exist_ok=False)
for scope in ['pilot-outline','pilot','main','heap']:
 root=W/'data'/scope
 assert json.load(open(root/'manifest.json'))['complete']
 paths=sorted(p for p in root.rglob('*') if p.is_file())
 with tarfile.open(out/(scope+'-raw.tar.gz'),'w:gz') as archive:
  for p in paths:archive.add(p,arcname=str(p.relative_to(root)),recursive=False)
 (out/(scope+'-sha256.json')).write_text(json.dumps({str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},indent=2)+'\n')
shutil.copytree(W/'analysis',out/'analysis')
for p in W.iterdir():
 if p.is_file() and p.suffix in ['.py','.json','.md','.patch','.log','.txt']:
  shutil.copy2(p,out/p.name)
for variant in ['before','after','outline']:
 for backend in ['serial','parallel']:
  src=W/'builds'/variant/backend;dst=out/'builds'/variant/backend;dst.mkdir(parents=True)
  for name in ['build.json','cargo.jsonl','stderr.log']:
   if (src/name).exists():shutil.copy2(src/name,dst/name)
for root,names in [('nir',['transcript.rs','tests/support/inspector_access.rs']),('plonky3',['challenger/src/fs/inspection.rs','fri/src/two_adic_pcs.rs'])]:
 for name in names:
  target=out/'final-sources'/root/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(W/'after'/root/name,target)
(out/'README.md').write_text('''# PCS borrowed-inspector measurements

The main comparison uses the final inline entry points. The outline-only pilot
is preserved as a separate experiment and is not pooled into main results.
Before executables are frozen original binaries with all recorded source hashes
validated; after executables use the same release flags and dependencies.
No benchmark executables or target caches are stored in this dataset.

Each raw archive has a per-file SHA-256 manifest. Extract into a fresh directory
with Python tarfile filter='data' and check every file before analysis.
Scripts retain original absolute paths and must use fresh roots/output paths
when reproduced. analyze.py computes process medians and adjacent paired ratios.
Final source files, binary/build fingerprints, commands, toolchain, logs and
validation results are retained. The Plonky3 source patch is applied after patches 1–19. The separate
core-inspector-access.patch reproduces the mechanism change against the saved
baseline. final-sources/ holds the tested final source bytes. implement.py is
retained only as the initial edit script; subsequent inlining and test cleanup
are present in the final sources and core patch, not in that initial script.
The ordinary proof checker and Native byte comparison run after every timed prove.

The first core lint run found two complex test helper types; aliases fixed them.
An intermediate misplaced derive attribute was corrected before final validation.
The first serial integration run lacked binary compatibility fixtures in the
scratch copy; original hash-verified files were copied and the suite rerun.
Final passing logs are core-tests-final.log, core-clippy.log,
plonky3-tests-serial.log and plonky3-tests-parallel.log. Earlier logs are retained
for provenance rather than counted as passing runs.

See PCS_INSPECTOR_ACCESS.md for method, scope, limitations and results.
''')
files=sorted(p for p in out.rglob('*') if p.is_file())
(out/'SHA256SUMS').write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(out)}\n' for p in files))
print({'files':len(files)+1,'bytes':sum(p.stat().st_size for p in files)})
