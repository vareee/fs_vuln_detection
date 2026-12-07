from pathlib import Path
import difflib,hashlib,json
w=Path(__file__).resolve().parent
files=['challenger/src/fs/inspection.rs','fri/src/two_adic_pcs.rs']
text=''
for name in files:
 before=(w/'before/plonky3'/name).read_text().splitlines(keepends=True)
 after=(w/'after/plonky3'/name).read_text().splitlines(keepends=True)
 text+=f'diff --git a/{name} b/{name}\n'+''.join(difflib.unified_diff(before,after,fromfile='a/'+name,tofile='b/'+name))
(w/'0020-pcs-inspector-access.patch').write_text(text)
(w/'runtime-changes.json').write_text(json.dumps({name:hashlib.sha256((w/'after/plonky3'/name).read_bytes()).hexdigest() for name in files},indent=2)+'\n')
