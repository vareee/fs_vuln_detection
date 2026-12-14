#!/usr/bin/env python3
"""enumerate omitted cases without executing any of them"""
import json
import os
from pathlib import Path
import subprocess
import audit_helpers_0029 as audit
W=Path(__file__).resolve().parent
out=W/'regression/plonky3-serial'
rows=audit.load(out/'test-targets.json')['targets']
selected={(row['binary'],row['target'],case['name']) for row in rows for case in row['cases']}
listing=W/'excluded-inventory'
listing.mkdir(exist_ok=True)
env=os.environ.copy()
for key in list(env):
    if key.startswith(('LLVM_','FS_INSPECTION_','CARGO_PROFILE_')): env.pop(key)
excluded=[]
metadata=[]
for row in rows:
    binary=Path(row['executable'])
    before=audit.file_metadata(binary)
    command=[str(binary),'--list']
    result=subprocess.run(command,cwd=W,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    audit.require(result.returncode==0,'list command failed')
    audit.require(audit.file_metadata(binary)==before,'binary changed')
    logfile=listing/(row['binary']+'.log')
    logfile.write_text(result.stdout)
    metadata.append({'binary':row['binary'],'target':row['target'],'command':command,'log':str(logfile.relative_to(W)),**before})
    for line in result.stdout.splitlines():
        if line.endswith(': test'):
            name=line.removesuffix(': test')
            if (row['binary'],row['target'],name) not in selected:
                excluded.append({'package':row['package'],'binary':row['binary'],'target':row['target'],'name':name,'status':'not executed'})
audit.dump(W/'excluded-case-identities.json',{'note':'enumeration only; omitted tests were not run; this enumerates only the 18 built targets, not the rest of the workspace','cases':excluded,'binary_listings':metadata})
print('excluded cases in compiled selected targets:',len(excluded))
