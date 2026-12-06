from pathlib import Path
import csv,json,hashlib,collections,argparse
parser=argparse.ArgumentParser()
parser.add_argument('--workspace',type=Path,default=Path(__file__).resolve().parent)
w=parser.parse_args().workspace.resolve();root=w/'traces'
m=json.loads((root/'manifest.json').read_text())
assert m.get('finished_utc'), 'incomplete collection'
binary=w/'inspection_union_trace'
binary_check={'expected_sha256':m['binary_sha256'],'status':'not_available','verification':'skipped'}
if binary.is_file():
 observed=hashlib.sha256(binary.read_bytes()).hexdigest()
 assert observed==m['binary_sha256']
 binary_check.update(status='available',verification='passed',observed_sha256=observed)
results=[]
for case in m['cases']:
 p=root/case['name'];row=case['row']
 assert row['metric']=='union_trace' and row['phase']=='prove' and row['diagnostic_only']
 assert not row['parallel'] and not row['debug_assertions'] and row['warmup']==0 and row['iterations']==1
 assert row['num_queries']==16 and row['max_log_arity']==1 and row['log_blowup']==2 and row['pow_bits']==0
 for n,h in case['files_sha256'].items():assert hashlib.sha256((p/n).read_bytes()).hexdigest()==h,n
 contents={int(x['content_id']):tuple(map(int,x['rounds'].split(';'))) for x in csv.DictReader((p/'content_table.csv').open())}
 assert len(contents)==len(set(contents.values()))
 assert all(v and tuple(sorted(set(v)))==v for v in contents.values())
 allocations={int(x['allocation_id']):int(x['content_id']) for x in csv.DictReader((p/'allocation_table.csv').open())}
 assert set(allocations)==set(range(len(allocations))) and set(allocations.values())<=contents.keys()
 counters={x['path']:int(x['count']) for x in csv.DictReader((p/'counters.csv').open())}
 assert counters==case['counters']
 idpairs=collections.Counter();cpairs=collections.Counter();outputs=set();seen=set();events=[]
 for seq,e in enumerate(csv.DictReader((p/'union_events.csv').open())):
  assert seq==int(e['sequence']);a,b,c=[int(e[k+'_allocation']) for k in ('left','right','output')]
  ac,bc,cc=[int(e[k+'_content']) for k in ('left','right','output')]
  assert (allocations[a],allocations[b],allocations[c])==(ac,bc,cc)
  assert c not in seen and c not in (a,b)
  aa,bb,co=contents[ac],contents[bc],contents[cc]
  assert not set(aa)<=set(bb) and not set(bb)<=set(aa)
  assert co==tuple(sorted(set(aa)|set(bb)))
  seen.update((a,b,c));outputs.add(c)
  idpairs[tuple(sorted((a,b)))]+=1;cpairs[tuple(sorted((ac,bc)))]+=1
  events.append((a,b,c,ac,bc,cc))
 assert len(events)==counters['allocated']==row['captured_unions']
 sims=[]
 for cap in (1,4,16,64):
  for keytype in ('identity_fixed','identity_remapped','semantic'):
   cache=collections.OrderedDict();remap={};hits=miss=0
   for a,b,c,ac,bc,cc in events:
    if keytype=='semantic':key=tuple(sorted((ac,bc)))
    elif keytype=='identity_remapped':key=tuple(sorted((remap.get(a,a),remap.get(b,b))))
    else:key=tuple(sorted((a,b)))
    if sum(map(len,(contents[ac],contents[bc])))>16:
     miss+=1;remap[c]=c;continue
    if key in cache:
     hits+=1;remap[c]=cache[key]
    else:
     miss+=1;remap[c]=c
     if len(cache)==cap:cache.popitem(last=False)
     cache[key]=c
   sims.append({'capacity':cap,'key':keytype,'hits':hits,'misses':miss,'policy':'FIFO/no hit promotion'})
 if row['mode']!='full':assert all(v==0 for v in counters.values()) and not allocations and not contents
 results.append({'name':case['name'],'mode':row['mode'],'height':row['height'],'merge_calls':sum(counters.values()),'allocating_unions':len(events),'unique_identity_pairs':len(idpairs),'unique_semantic_pairs':len(cpairs),'input_round_sets':[list(v) for v in contents.values()],'identity_pair_frequency_top':idpairs.most_common(3),'semantic_pair_frequency':cpairs.most_common(),'cache_simulations':sims})
assert len(results)==17
assert sum(r['mode']=='full' for r in results)==13
repeat=results[-1];first=results[1]
for key in ('merge_calls','allocating_unions','unique_identity_pairs','unique_semantic_pairs','input_round_sets','cache_simulations'):
 assert repeat[key]==first[key],key
out={'valid':True,'binary_check':binary_check,'manifest_sha256':hashlib.sha256((root/'manifest.json').read_bytes()).hexdigest(),'cases':len(results),'checks':['exact source allocation/content mapping','every slow result exact sorted union','fresh output allocation identities','only non-subset slow inputs','native and disabled zero trace','repeat identical semantic/allocation structure','FIFO fixed identity vs output-remapped identity vs semantic simulations'],'results':results,'reviewer_script_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
(w/'independent-trace-audit.json').write_text(json.dumps(out,indent=2)+'\n')
for r in results:
 print(r['name'],r['merge_calls'],r['allocating_unions'],r['unique_identity_pairs'],r['unique_semantic_pairs'],r['cache_simulations'][0]['hits'],r['cache_simulations'][2]['hits'])
