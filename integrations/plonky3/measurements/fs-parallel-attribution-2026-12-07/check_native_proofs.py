from pathlib import Path
import gzip,json
W=Path(__file__).resolve().parent
OLD=Path('/home/vare/projets/nir/integrations/plonky3/measurements/fs-parallel-scaling-2026-12-06/data/serial/size_arity/samples.jsonl.gz')
keys=['field','scenario','log_height','max_log_arity','log_blowup','log_final_poly_len','num_queries']
expected={}
with gzip.open(OLD,'rt') as f:
 for line in f:
  r=json.loads(line);k=tuple(r[n] for n in keys);v=(r['proof_bytes'],r['proof_keccak256'])
  assert expected.setdefault(k,v)==v
seen=set();rows=0
for kind in ['phase','cpu']:
 root=W/'data'/kind;m=json.loads((root/'manifest.json').read_text());assert m['complete']
 for run in m['runs']:
  for line in (root/run['stdout']).read_text().splitlines():
   r=json.loads(line);k=tuple(r[n] for n in keys);v=(r['proof_bytes'],r['proof_keccak256'])
   assert expected[k]==v,(kind,k)
   seen.add(k);rows+=1
result={'valid':True,'previous_unprofiled_dataset':str(OLD),'distinct_proof_shapes':len(seen),'rows':rows,'native_full_disabled_and_both_builds_match_previous_proof_bytes_and_keccak256':True}
(W/'proof-validation.json').write_text(json.dumps(result,indent=2)+'\n');print(result)
