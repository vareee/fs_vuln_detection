from pathlib import Path
import hashlib,json,shutil,tarfile
W=Path(__file__).resolve().parent;out=W/'bundle';out.mkdir(exist_ok=False)
for scope in ['pilot','main','heap','fold','confirm']:
 root=W/'data'/scope;assert json.load(open(root/'manifest.json'))['complete'];paths=sorted(p for p in root.rglob('*') if p.is_file())
 with tarfile.open(out/(scope+'-raw.tar.gz'),'w:gz') as archive:
  for p in paths:archive.add(p,arcname=str(p.relative_to(root)),recursive=False)
 (out/(scope+'-sha256.json')).write_text(json.dumps({str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths},indent=2)+'\n')
shutil.copytree(W/'analysis',out/'analysis')
for p in W.iterdir():
 if p.is_file() and p.suffix in ['.py','.json','.md','.patch','.log','.txt']:shutil.copy2(p,out/p.name)
for variant in ['before','after']:
 for backend in ['serial','parallel']:
  src=W/'builds'/variant/backend;dst=out/'builds'/variant/backend;dst.mkdir(parents=True)
  for p in src.iterdir():
   if p.suffix in ['.json','.jsonl','.log']:shutil.copy2(p,dst/p.name)
for root,names in [('nir',['transcript.rs','tests/support/fri_inspector_access.rs']),('plonky3',['fri/src/two_adic_pcs.rs'])]:
 for name in names:
  dst=out/'final-sources'/root/name;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(W/'after'/root/name,dst)
(out/'README.md').write_text('''# FRI borrowed-inspector measurements

The before version is the accepted PCS optimization, local core commit 5c49cd0
and the twenty-patch Plonky3 integration. Frozen before full-prove binaries were
reused only after verifying all recorded sources and binary hashes. The isolated
before folding executable was rebuilt with the same flags and dependencies.
After sources borrow the inspector only in Full matrix folding. Row folding,
Disabled, native values, operation history and checks keep their original path.

Each archive has a per-file SHA-256 manifest. The main and heap scopes validate
and fingerprint every proof; fold invokes the ordinary folding API and validates
the numeric output against Native. The isolated inputs have local opaque origins,
so isolated results must be interpreted together with complete prove timings.
The pilot and follow-up confirmation are separate and are not pooled into main
statistics. Confirmation was added to investigate the initial Native parallel
control slowdown, which did not recur in the longer follow-up. Both are retained.

Extract raw archives to fresh directories using Python tarfile filter='data'.
Scripts retain their original absolute paths and need fresh roots/output paths
when reproduced. No executable or target cache is stored here. Final source
snapshots and patches are authoritative. Patch 0021 applies after 0001–0020.
core-fri-inspector-access.patch applies to core commit 5c49cd0.

Final correctness logs are core-tests.log, core-clippy.log,
plonky3-tests-serial.log, plonky3-tests-parallel.log and both corresponding
library Clippy logs. core-tests-initial.log predates two added regressions and
is retained as provenance, not included in the final totals.
See FRI_INSPECTOR_ACCESS.md for methods, results and limitations.
''')
files=sorted(p for p in out.rglob('*') if p.is_file());(out/'SHA256SUMS').write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(out)}\n' for p in files))
print({'files':len(files)+1,'bytes':sum(p.stat().st_size for p in files)})
