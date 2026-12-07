from pathlib import Path
import hashlib,json,shutil,subprocess
W=Path(__file__).resolve().parent
CORE=Path('/home/vare/projets/nir');P3=Path('/home/vare/projets/plonky3-fs-inspection')
package=CORE/'integrations/plonky3'
for name,root in [('nir',CORE),('plonky3',P3)]:
 before=json.load(open(W/(name+'-before.json')))
 assert subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()==before['head']
 for rel,h in before['hashes'].items():
  assert (root/rel).is_file() and hashlib.sha256((root/rel).read_bytes()).hexdigest()==h,rel
assert json.load(open(W/'bundle-validation.json'))['valid']
assert json.load(open(W/'final-validation.json'))['valid']
dataset=package/'measurements/fs-pcs-inspector-access-2026-12-08'
validation=package/'validation/pcs-inspector-access-2026-12-08'
for p in [dataset,validation,package/'PCS_INSPECTOR_ACCESS.md',package/'patches/0020-pcs-inspector-access.patch',CORE/'tests/support/inspector_access.rs',P3/'uni-stark/PCS_INSPECTOR_ACCESS.md']:
 assert not p.exists(),str(p)
shutil.copytree(W/'bundle',dataset)
updates={
 CORE/'transcript.rs':W/'after/nir/transcript.rs',
 CORE/'tests/support/inspector_access.rs':W/'after/nir/tests/support/inspector_access.rs',
 CORE/'README.md':W/'docs/core-README.md',
 CORE/'TESTING.md':W/'docs/TESTING.md',
 package/'README.md':W/'docs/integration-README.md',
 package/'prepare.py':W/'docs/prepare.py',
 package/'series':W/'docs/series',
 package/'PCS_INSPECTOR_ACCESS.md':W/'PCS_INSPECTOR_ACCESS.md',
 package/'patches/0020-pcs-inspector-access.patch':W/'0020-pcs-inspector-access.patch',
 P3/'challenger/src/fs/inspection.rs':W/'after/plonky3/challenger/src/fs/inspection.rs',
 P3/'fri/src/two_adic_pcs.rs':W/'after/plonky3/fri/src/two_adic_pcs.rs',
 P3/'uni-stark/PCS_INSPECTOR_ACCESS.md':W/'PCS_INSPECTOR_ACCESS.md'
}
for dst,src in updates.items():
 dst.parent.mkdir(parents=True,exist_ok=True)
 if dst.exists():shutil.copyfile(src,dst)
 else:shutil.copy2(src,dst)
 assert dst.read_bytes()==src.read_bytes()
preserved={}
for name,root in [('nir',CORE),('plonky3',P3)]:
 before=json.load(open(W/(name+'-before.json')));count=0
 for rel,h in before['hashes'].items():
  if root/rel in updates:continue
  assert hashlib.sha256((root/rel).read_bytes()).hexdigest()==h,rel
  count+=1
 assert subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()==before['head']
 preserved[name]=count
validation.mkdir()
result={'valid':True,'preserved_baseline_files':preserved,'changed_files':[str(p) for p in updates],'dataset':str(dataset),'new_patch':'0020-pcs-inspector-access.patch','previous_19_patches_unchanged':True,'checks_history_and_protocol_preserved':True,'no_commit_or_push':True,'validation':json.load(open(W/'final-validation.json'))}
(validation/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
(W/'installation-validation.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({'valid':True,'changed_files':len(updates),'preserved':preserved,'dataset':str(dataset)}))
