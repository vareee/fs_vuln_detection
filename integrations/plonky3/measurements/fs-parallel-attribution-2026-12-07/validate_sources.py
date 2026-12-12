from pathlib import Path
import hashlib,json,subprocess
W=Path(__file__).resolve().parent
summary={}
for name in ['core','plonky3']:
 b=json.loads((W/(name+'-before.json')).read_text());root=Path(b['root'])
 for n,h in b['hashes'].items():assert hashlib.sha256((root/n).read_bytes()).hexdigest()==h,n
 assert subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()==b['head']
 summary[name]={'original_files_unchanged':len(b['hashes']),'head_unchanged':b['head']}
core_before=json.loads((W/'core-before.json').read_text())
for p in (W/'diagnostic/nir').rglob('*'):
 if p.is_file():
  n=str(p.relative_to(W/'diagnostic/nir'))
  assert hashlib.sha256(p.read_bytes()).hexdigest()==core_before['hashes'][n],n
p3_before=json.loads((W/'plonky3-before.json').read_text())
changes=[];new=[]
for p in (W/'diagnostic/plonky3').rglob('*'):
 if not p.is_file():continue
 n=str(p.relative_to(W/'diagnostic/plonky3'))
 if n not in p3_before['hashes']:new.append(n)
 elif hashlib.sha256(p.read_bytes()).hexdigest()!=p3_before['hashes'][n]:changes.append(n)
assert set(changes)=={'fri/src/prover.rs','fri/src/two_adic_pcs.rs','uni-stark/Cargo.toml'},changes
assert set(new)=={'uni-stark/benches/inspection_phase.rs','uni-stark/benches/inspection/phase_timeline.rs','uni-stark/benches/inspection_parallel_cpu.rs'},new
for n in ['fri/src/prover.rs','fri/src/two_adic_pcs.rs']:
 original=(Path(p3_before['root'])/n).read_text()
 diagnostic=(W/'diagnostic/plonky3'/n).read_text()
 stripped='\n'.join(line for line in diagnostic.splitlines() if not (line.strip().startswith(('let _fs_','let fs_')) and 'tracing::info_span!' in line) and not (line.strip().startswith('drop(fs_') and line.strip().endswith(');')))+'\n'
 assert stripped==original,n
summary['diagnostic']={'changed':changes,'new':new,'runtime_changes_only_tracing_guards':True,'mechanism_identical':True,'cargo_lock_unchanged':True}
(W/'source-validation.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary))
