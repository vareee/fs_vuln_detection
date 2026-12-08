from pathlib import Path
import hashlib,json,tarfile
W=Path(__file__).resolve().parent;root=W/'bundle'
expected={}
for line in (root/'SHA256SUMS').read_text().splitlines():
 h,n=line.split('  ',1);expected[n]=h
assert set(expected)=={str(p.relative_to(root)) for p in root.rglob('*') if p.is_file()}-{'SHA256SUMS'}
for n,h in expected.items():assert hashlib.sha256((root/n).read_bytes()).hexdigest()==h,n
archives={}
for scope in ['pilot','main','heap','fold','confirm']:
 wanted=json.load(open(root/(scope+'-sha256.json')));found={}
 with tarfile.open(root/(scope+'-raw.tar.gz')) as archive:
  for member in archive:
   assert member.isfile() and '..' not in Path(member.name).parts and not Path(member.name).is_absolute()
   assert member.name not in found
   found[member.name]=hashlib.sha256(archive.extractfile(member).read()).hexdigest()
 assert found==wanted;archives[scope]=len(found)
result={'valid':True,'bundle_files':len(expected)+1,'archive_files':archives,'all_hashes_and_inventories_match':True}
(W/'bundle-validation.json').write_text(json.dumps(result,indent=2)+'\n');print(result)
