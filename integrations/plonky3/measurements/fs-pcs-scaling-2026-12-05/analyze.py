from pathlib import Path
import hashlib, json, os, shutil, subprocess
work=Path('/tmp/fs-pcs-performance-2026-12-05')
p3=Path('/home/vare/projets/plonky3-fs-inspection')
core=Path('/home/vare/projets/nir')
results=work/'results'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
assert (work/'run-provenance.json').is_file(), 'wait for all four completed sweeps'
for label, root in [('core',core),('plonky3',p3)]:
    snap=json.loads((work/(label+'-before.json')).read_text())
    assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip()==snap['head']
    for name,digest in snap['hashes'].items():
        assert (root/name).is_file() and sha(root/name)==digest, (label,name)
source=p3/'uni-stark/measurements/fs-scaling-2026-12-01/analyze_scaling.py'
shutil.copyfile(source, results/'analyze_scaling.py')
env=os.environ.copy()
env.update(MPLCONFIGDIR=str(work/'mplconfig'),PYTHONDONTWRITEBYTECODE='1')
command=['/home/vare/projets/ml/venv/bin/python',str(results/'analyze_scaling.py'),'--results',str(results)]
with (work/'analysis.log').open('w') as log:
    subprocess.run(command,env=env,cwd=p3,stdout=log,stderr=subprocess.STDOUT,check=True)
s=json.loads((results/'analysis/summary.json').read_text())
import csv
with (results/'analysis/combined_summary.csv').open() as f:
    rows=list(csv.DictReader(f))
heap_var=[{k:r[k] for k in ('field','scenario','phase','mode','log_height','max_log_arity','log_blowup','log_final_poly_len','num_queries')} for r in rows if any(r[k+'_min']!=r[k+'_max'] for k in ('peak_extra_bytes','phase_allocation_calls','phase_requested_bytes'))]
validation={
 'local_date':'2026-12-05','timezone':'Europe/Moscow',
 'scope':'current direct uni-STARK/non-hiding TwoAdicFriPcs/FRI including tracked PCS; serial only',
 'runtime_changes':False,'protocol_computations_unchanged':True,'new_patches':False,
 'build_provenance':json.loads((work/'build-provenance.json').read_text()),
 'run_provenance':json.loads((work/'run-provenance.json').read_text()),
 'clippy':'passed with preexisting clippy::nonminimal_bool exception',
 'allocator_checks':'passed','smoke_checks':12,
 'validation':s['validation'],'varying_heap_cases':heap_var,
 'analysis_command':command,'analyzer_sha256':sha(source),
 'boundaries':[
  'Fibonacci and one-column current-row preprocessing; multi-column next-row preprocessing is not measured',
  'PCS native kernels are recorded at explicit operand boundaries, not at every internal scalar operation',
  'AIR constraint evaluation and quotient polynomial construction/recomposition remain native',
  'requested Rust heap above phase-entry baseline is not RSS and excludes stack and allocator bookkeeping',
  'no parallel, hiding PCS, other PCS backends or production security parameter claim',
  'no isolated before/after build: changes from older snapshots cannot be attributed solely to PCS',
  'proof byte equality is asserted within each probe; cross-executable proof sizes agree but bytes are not exported',
  'all timing samples retained; descriptive statistics, no confidence intervals or causal attribution'
 ],
 'next_step':'profile observed Full/Disabled costs before selecting further optimizations'
}
(results/'provenance.json').write_text(json.dumps(validation,indent=2)+'\n')
for name in ['build-provenance.json','run-provenance.json','build.jsonl','build.log','clippy.log','allocator-check.log','smoke.json','smoke.log','analysis.log','size_arity.log','blowup.log','final_poly.log','queries.log']:
    shutil.copyfile(work/name,results/name)
for name in ['build.py','run.py','analyze.py']:
    shutil.copyfile(work/name, results/name)
print(json.dumps({'validation':s['validation'],'varying_heap_cases':len(heap_var),'ratios':s['important_results'],'timing_variation':s['timing_variation']},indent=2))
