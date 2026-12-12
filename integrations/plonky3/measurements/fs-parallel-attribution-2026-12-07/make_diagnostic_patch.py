from pathlib import Path
import difflib,hashlib,json
W=Path(__file__).resolve().parent
P=Path('/home/vare/projets/plonky3-fs-inspection')
files=['fri/src/prover.rs','fri/src/two_adic_pcs.rs','uni-stark/Cargo.toml','uni-stark/benches/inspection_phase.rs','uni-stark/benches/inspection/phase_timeline.rs','uni-stark/benches/inspection_parallel_cpu.rs']
parts=[];hashes={}
for n in files:
 old=P/n;new=W/'diagnostic/plonky3'/n
 oldtext=old.read_text() if old.exists() else ''
 parts.append(f'diff --git a/{n} b/{n}\n')
 if not old.exists():parts.append('new file mode 100644\n')
 parts.extend(difflib.unified_diff(oldtext.splitlines(True),new.read_text().splitlines(True),fromfile='a/'+n if old.exists() else '/dev/null',tofile='b/'+n))
 hashes[n]={'before':hashlib.sha256(old.read_bytes()).hexdigest() if old.exists() else None,'after':hashlib.sha256(new.read_bytes()).hexdigest()}
(W/'diagnostic.patch').write_text(''.join(parts))
(W/'diagnostic-patch-hashes.json').write_text(json.dumps(hashes,indent=2)+'\n')
print('diagnostic patch:',len(files),'files')
