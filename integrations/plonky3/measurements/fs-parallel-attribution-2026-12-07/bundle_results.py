from pathlib import Path
import hashlib,json,shutil,tarfile
W=Path(__file__).resolve().parent
OUT=W/'bundle'
OUT.mkdir(exist_ok=False)
for name in ['phase-independent-validation.json','proof-validation.json','source-validation.json','cpu-archive-validation.json']:
 assert json.loads((W/name).read_text()).get('valid',True),name
for scope in ['phase','cpu','plain-controls','prior-controls']:
 root=W/'data'/scope
 assert json.loads((root/'manifest.json').read_text())['complete']
 files=sorted(p for p in root.rglob('*') if p.is_file())
 with tarfile.open(OUT/(scope+'-raw.tar.gz'),'w:gz') as tar:
  for p in files:tar.add(p,arcname=str(p.relative_to(root)),recursive=False)
 (OUT/(scope+'-raw-sha256.json')).write_text(json.dumps({str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files},indent=2)+'\n')
shutil.copytree(W/'analysis',OUT/'analysis')
shutil.copy2(W/'PARALLEL_ATTRIBUTION.md',OUT/'PARALLEL_ATTRIBUTION.md')
shutil.copytree(W/'interrupted-phase',OUT/'interrupted-phase')
shutil.copy2(W/'accepted-prefix-sha256.json',OUT/'accepted-prefix-sha256.json')
for folder in ['phase-work','audit-work','cpu-work']:
 dst=OUT/folder;dst.mkdir()
 for p in (W/folder).iterdir():
  if p.is_file() and p.suffix in ['.py','.rs','.c','.md','.json','.patch','.log']:
   shutil.copy2(p,dst/p.name)
 if folder=='cpu-work':
  with tarfile.open(dst/'selfchecks.tar.gz','w:gz') as tar:
   for p in sorted((W/folder/'selfchecks').rglob('*')):
    if p.is_file():
     with p.open('rb') as source:
      if source.read(4)==b'\x7fELF':continue
     tar.add(p,arcname=str(p.relative_to(W/folder)),recursive=False)
  for version in (W/folder/'versions').iterdir():
   dest=dst/'versions'/version.name;dest.mkdir(parents=True)
   for p in version.iterdir():
    if p.is_file() and p.suffix in ['.c','.json','.md']:shutil.copy2(p,dest/p.name)
for name in ['core-before.json','plonky3-before.json','source-validation.json','source-validation.log','proof-validation.json','phase-independent-validation.json','cpu-archive-validation.json','accepted-prefix-validation.json','frozen-builds.json','diagnostic.patch','diagnostic-patch-hashes.json','clippy-serial.log','clippy-parallel.log','clippy-serial-initial.log','pilot-run.log','pilot128-run.log']:
 shutil.copy2(W/name,OUT/name)
for p in W.glob('*.py'):shutil.copy2(p,OUT/p.name)
for p in W.glob('*chunk*.log'):shutil.copy2(p,OUT/p.name)
for name in ['plain-controls.log','prior-controls.log','controls-analysis.log','cpu-analysis.log','cpu-archive-validation.log','cpu-report.log','phase-analysis.log','proof-validation.log','plot-phase.log']:
 p=W/name
 if p.exists():shutil.copy2(p,OUT/name)
with tarfile.open(OUT/'pilots.tar.gz','w:gz') as tar:
 for p in sorted((W/'pilot').rglob('*')):
  if p.is_file():tar.add(p,arcname=str(p.relative_to(W/'pilot')),recursive=False)
for kind in ['phase','cpu']:
 for backend in ['serial','parallel']:
  dest=OUT/'builds'/kind/backend;dest.mkdir(parents=True)
  for name in ['build.json','cargo.jsonl','stderr.log']:shutil.copy2(W/'builds'/kind/backend/name,dest/name)
for n in json.loads((W/'diagnostic-patch-hashes.json').read_text()):
 dest=OUT/'diagnostic-files'/n;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(W/'diagnostic/plonky3'/n,dest)
(OUT/'README.md').write_text('''# PCS, FRI and inspector attribution — 2026-12-07

The diagnostic patch applies on top of the accepted nineteen-patch integration.
It is an optional measurement patch, not an added production integration step.
Original core and Plonky3 working sources were unchanged during collection.
The original library/protocol computations and inspection rules are preserved.

Raw phase, CPU and plain-control runs are retained in separate gzip tar archives,
with per-file SHA-256 manifests. Extract each into a new data directory using
Python tarfile's filter='data' and verify every file against the matching manifest.
Do not overwrite historical outputs. Original absolute paths identify the run;
adapt roots and use fresh output directories for new builds/collection.

The raw CPU profiles include maps and all interrupted PCs. Saved symbols and
resolved inline frames permit independent numerical verification without binary
artifacts via audit-work/verify_cpu_archive.py. Resolving raw addresses again
requires the exact recorded executable/shared-library builds. Binaries and
build caches are not included. Final build commands, flags, source hashes and
executable fingerprints are in builds/. Helper build commands and controls are
in cpu-work/README.md and cpu-work/selfchecks.tar.gz.

The repository package omits the two compiled ELF helpers from the historical
`selfchecks/hardened/` directory. All self-check sources, logs, maps, results and
historical binary fingerprints are retained unchanged. Rebuild the helper using
the commands in `cpu-work/README.md` for a new run; a new compiler/build need not
produce the historical binary hash. Raw-address symbolization of an old control
still requires its exact recorded executable, whereas retained validation results
and the main resolved CPU dataset do not require shipping that executable.

Recompute phase summaries with analyze_phase.py and independently check them with
phase-work/validate_phase_data.py. Scripts refer to the original workspace layout;
use a new workspace or adapt roots for reproduction. CPU analysis and classification
scripts and their tests are under audit-work/. Plots use Matplotlib; raw numerical
validation otherwise uses the Python standard library and native symbol tools.

CPU estimates are diagnostic sampled processor work, not parallel wall-time
components. Phase wall intervals already include inspector work. Inclusive paths
must not be added to their descendants. Every accepted sample is retained.
The first 64-frame pilot reached its depth limit twice; that pilot is excluded
from main results and archived with its rejection evidence. Main CPU collection
uses 128 frames and a frozen separately validated helper. A client interruption
also stopped phase process 0390 after 390 completed processes. Its partial stdout
is preserved under interrupted-phase/ and excluded; all 390 accepted process
records remained byte-identical and collection resumed at 0390. Preliminary controls and
compilation diagnostics remain evidence, not additional performance samples.
''')
files=sorted(p for p in OUT.rglob('*') if p.is_file())
(OUT/'SHA256SUMS').write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.relative_to(OUT)}\n' for p in files))
print(json.dumps({'files':len(files)+1,'bytes':sum(p.stat().st_size for p in files)}))
