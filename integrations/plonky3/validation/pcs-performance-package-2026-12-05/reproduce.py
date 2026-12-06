from pathlib import Path
import hashlib, json, os, re, subprocess
work=Path('/tmp/fs-pcs-performance-2026-12-05')
core=Path('/home/vare/projets/nir')
p3=Path('/home/vare/projets/plonky3-fs-inspection')
package=core/'integrations/plonky3'
run=work/'reproduction'
run.mkdir()
target=run/'plonky3'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
base=(package/'BASE_REVISION').read_text().strip()
with (run/'run.log').open('w') as log:
 def execute(cmd): subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True)
 execute(['git','clone','--shared','--no-checkout',str(p3),str(target)])
 execute(['git','-C',str(target),'checkout','--detach',base])
 execute(['python3',str(package/'prepare.py'),str(target)])
before=json.loads((work/'plonky3-before.json').read_text())
manifests=['challenger/Cargo.toml','fri/Cargo.toml','uni-stark/Cargo.toml']
updated_reports=['uni-stark/PERFORMANCE.md','uni-stark/SCALING.md']
for name, digest in before['hashes'].items():
 assert (target/name).is_file(),name
 if name in manifests:
  old='fs_vuln_detection = { path = "../../nir", optional = true }'
  rel=os.path.relpath(core,(target/name).parent).replace(os.sep,'/')
  expected=(p3/name).read_text().replace(old,'fs_vuln_detection = { path = '+json.dumps(rel)+', optional = true }')
  assert (target/name).read_text()==expected,name
 elif name in updated_reports:
  assert sha(target/name)==sha(package/Path(name).name),name
 else:
  assert sha(target/name)==digest,name
assets={}
for src in (package/'measurements').rglob('*'):
 if src.is_file():
  rel=str(src.relative_to(package))
  assert sha(target/'uni-stark'/rel)==sha(src),rel
  assets[rel]=sha(src)
assert sha(target/'uni-stark/PCS_PERFORMANCE.md')==sha(package/'PCS_PERFORMANCE.md')
# validate the copied new report's own relative links as well as edited package docs
for doc in list((work/'docs').rglob('*.md')):
 path=core/doc.relative_to(work/'docs')
 for link in re.findall(r'\]\(([^)]+)\)',path.read_text()):
  if '://' in link or link.startswith('#') or 'validation/pcs-performance-package-2026-12-05/' in link: continue
  assert (path.parent/link.split('#')[0]).exists(),(path,link)
path=target/'uni-stark/PCS_PERFORMANCE.md'
for link in re.findall(r'\]\(([^)]+)\)',path.read_text()):
 if '://' in link or link.startswith('#'): continue
 assert (path.parent/link.split('#')[0]).exists(),(path,link)
summary={'base':base,'patches':len((package/'series').read_text().splitlines()),'preexisting_working_files_checked':len(before['hashes']),'all_runtime_sources_unchanged_and_reproduced':True,'allowed_dependency_rebases':manifests,'updated_report_assets':updated_reports,'new_report_asset':'uni-stark/PCS_PERFORMANCE.md','measurement_assets_checked':len(assets),'all_measurement_assets_identical_to_package':True,'series_sha256':sha(package/'series'),'prepare_sha256':sha(package/'prepare.py'),'dataset_sha256sums_sha256':sha(package/'measurements/fs-pcs-scaling-2026-12-05/SHA256SUMS'),'no_commits_or_network':True}
(run/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
print(json.dumps(summary,indent=2))
