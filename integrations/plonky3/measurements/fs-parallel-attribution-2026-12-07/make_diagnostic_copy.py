from pathlib import Path
import hashlib,json,shutil
W=Path(__file__).resolve().parent
OUT=W/'diagnostic'
OUT.mkdir(exist_ok=False)
for name,subdir in [('core','nir'),('plonky3','plonky3')]:
 before=json.loads((W/(name+'-before.json')).read_text())
 src=Path(before['root']);dst=OUT/subdir
 count=0
 for n,h in before['hashes'].items():
  if n.startswith(('coverage/','integrations/')) or '/measurements/' in n:continue
  if Path(n).suffix.lower() in ['.md','.pdf','.csv','.jsonl','.png','.svg']:continue
  path=src/n
  assert hashlib.sha256(path.read_bytes()).hexdigest()==h,n
  new=dst/n;new.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,new);count+=1
 print(name,count)
