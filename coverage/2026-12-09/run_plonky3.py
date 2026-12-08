from pathlib import Path
import json,subprocess,sys
W=Path(__file__).resolve().parent;scope=sys.argv[1];assert scope in ['plonky3-serial','plonky3-parallel']
steps=['init','lib']+['target:'+r['name'] for r in json.loads((W/'planned-integration-targets.json').read_text())]+['exports']
for step in steps:subprocess.run([sys.executable,str(W/'run_coverage.py'),scope,step],check=True)
