from pathlib import Path
import hashlib,json,shutil
W=Path(__file__).resolve().parent;STAGE=W/'package-stage'
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 assert not STAGE.exists()
 for name in ['coverage-audit.json','patch-0022-audit.json']:
  assert json.loads((W/'validation'/name).read_text())['valid']
 for scope in ['core','plonky3-serial','plonky3-parallel']:
  source=W/scope;env=json.loads((source/'environment.json').read_text())
  assert env['source_files_unchanged'] and env['finished_utc']
  assert all(s['exit_code']==0 for s in env['steps'])
  dst=STAGE/scope;dst.mkdir(parents=True)
  for p in source.iterdir():
   if p.is_file() and p.name not in ['coverage.json','coverage.lcov','.collection.lock']:
    shutil.copy2(p,dst/p.name)
 for name in ['run_coverage.py','run_plonky3.py','summarize.py','finalize_manifest.py','planned-integration-targets.json','target-scope-validation.json','stage_package.py']:
  shutil.copy2(W/name,STAGE/name)
 shutil.copytree(W/'validation',STAGE/'validation',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
 for name in ['verify_coverage.py','audit_0022.py']:shutil.copy2(W/name,STAGE/'validation'/name)
 shutil.copy2(W/'coverage-report.md',STAGE/'README.md')
 index={'date':'2026-12-09','accepted_scopes':['core','plonky3-serial','plonky3-parallel'],'patch_series':'0001-0022','changed_runtime_or_tests_in_this_refresh':False,'new_test_executions':'fresh full suites include all four pre-existing patch 0022 regressions','performance_measurements':False,'expanded_exports':'coverage.json and coverage.lcov are gzip-compressed; scope hashes include both expanded and compressed bytes','coverage_limitations':['native and inline test code are included in file totals','serial and parallel are repeated executions, not a sum of unique tests','branch and MC/DC coverage are not collected','integration test files are excluded from default coverage mapping']}
 (STAGE/'package-index.json').write_text(json.dumps(index,indent=2)+'\n')
 manifest={str(p.relative_to(STAGE)):{'sha256':sha(p),'bytes':p.stat().st_size} for p in sorted(STAGE.rglob('*')) if p.is_file()}
 (STAGE/'package_sha256.json').write_text(json.dumps({'algorithm':'sha256','files':manifest},indent=2)+'\n')
 manifest['package_sha256.json']={'sha256':sha(STAGE/'package_sha256.json')}
 (STAGE/'SHA256SUMS').write_text(''.join(f'{v["sha256"]}  {n}\n' for n,v in sorted(manifest.items())))
 print(json.dumps({'files':len(manifest),'bytes':sum(p.stat().st_size for p in STAGE.rglob('*') if p.is_file())}))
if __name__=='__main__':main()
