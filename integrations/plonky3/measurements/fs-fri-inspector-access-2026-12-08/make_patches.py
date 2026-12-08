from pathlib import Path
import difflib,hashlib,json
W=Path(__file__).resolve().parent
for repo,names,out in [('nir',['transcript.rs','tests/support/fri_inspector_access.rs'],'core-fri-inspector-access.patch'),('plonky3',['fri/src/two_adic_pcs.rs'],'0021-fri-inspector-access.patch')]:
 lines=[]
 for name in names:
  a=W/'before'/repo/name;b=W/'after'/repo/name
  lines.append(f'diff --git a/{name} b/{name}\n')
  if not a.exists():lines.append('new file mode 100644\n')
  lines.extend(difflib.unified_diff(a.read_text().splitlines(True) if a.exists() else [],b.read_text().splitlines(True),fromfile='a/'+name if a.exists() else '/dev/null',tofile='b/'+name))
 (W/out).write_text(''.join(lines))
print('candidate patches saved')
