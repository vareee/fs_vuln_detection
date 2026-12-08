from pathlib import Path
import hashlib,json,subprocess,tarfile,os
w=Path(__file__).resolve().parent
package=Path('/home/vare/projets/nir/integrations/plonky3')
source=Path('/home/vare/projets/plonky3-fs-inspection')
root=w/'reproduced-final';root.mkdir(exist_ok=False)
base=(package/'BASE_REVISION').read_text().strip()
archive=w/'base.tar'
with archive.open('wb') as f:subprocess.run(['git','-C',str(source),'archive','--format=tar',base],stdout=f,check=True)
with tarfile.open(archive) as t:t.extractall(root,filter='data')
patches=[package/'patches'/name for name in (package/'series').read_text().splitlines()]+[w/'0021-fri-inspector-access.patch']
env=os.environ.copy();env['GIT_CEILING_DIRECTORIES']=str(w)
for patch in patches:subprocess.run(['git','-C',str(root),'apply','--whitespace=nowarn',str(patch)],check=True,env=env)
compared=0
for p in (w/'after/plonky3').rglob('*'):
 if p.is_file() and (p.suffix=='.rs' or p.name=='Cargo.toml'):
  rel=p.relative_to(w/'after/plonky3');other=root/rel
  assert other.is_file() and other.read_bytes()==p.read_bytes(),str(rel)
  compared+=1
result={'valid':True,'patches':len(patches),'base_revision':base,'matching_rust_and_manifests':compared,'new_patch_sha256':hashlib.sha256(patches[-1].read_bytes()).hexdigest()}
(w/'patch-validation.json').write_text(json.dumps(result,indent=2)+'\n')
print(result)
