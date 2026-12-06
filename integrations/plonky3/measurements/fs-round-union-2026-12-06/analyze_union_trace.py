#!/usr/bin/env python3
import argparse,csv,json,statistics
from pathlib import Path
from collections import Counter,OrderedDict

def main():
 p=argparse.ArgumentParser();p.add_argument('traces',type=Path);p.add_argument('output',type=Path);a=p.parse_args();a.output.mkdir(exist_ok=False)
 all_cases=[];sim=[]
 paths=sorted(a.traces.rglob('union_events.csv'));assert paths
 for f in paths:
  d=f.parent
  contents={int(r['content_id']):tuple(map(int,r['rounds'].split(';'))) if r['rounds'] else () for r in csv.DictReader((d/'content_table.csv').open())}
  allocations={int(r['allocation_id']):int(r['content_id']) for r in csv.DictReader((d/'allocation_table.csv').open())}
  rows=[{k:int(v) for k,v in r.items()} for r in csv.DictReader(f.open())]
  counters={r['path']:int(r['count']) for r in csv.DictReader((d/'counters.csv').open())}
  for i,r in enumerate(rows):
   assert r['sequence']==i or r['sequence']==i+1
   for side in ['left','right','output']:assert allocations[r[side+'_allocation']]==r[side+'_content']
   l=contents[r['left_content']];rr=contents[r['right_content']];u=contents[r['output_content']]
   assert all(x<y for x,y in zip(l,l[1:])) and all(x<y for x,y in zip(rr,rr[1:]))
   assert u==tuple(sorted(set(l)|set(rr))) and set(l)-set(rr) and set(rr)-set(l)
  assert counters['allocated']==len(rows)
  counts={mode:Counter(tuple(sorted((r['left_'+mode],r['right_'+mode]))) for r in rows) for mode in ('content','allocation')}
  entry={'case':str(d.relative_to(a.traces)),'slow_merges':len(rows),'all_merges':sum(counters.values()),'unique_content_pairs':len(counts['content']),'unique_allocation_pairs':len(counts['allocation']),'max_input_length_sum':max((len(contents[r['left_content']])+len(contents[r['right_content']]) for r in rows),default=0),'path_counts':counters,'content_pairs':[{'left':contents[k[0]],'right':contents[k[1]],'count':v} for k,v in counts['content'].most_common()]}
  all_cases.append(entry)
  for capacity in [1,4,16,64]:
   for policy in ['fifo','lru']:
    for mode in ['content','allocation_fixed','allocation_propagated']:
     cache=OrderedDict();aliases={};hits=misses=bypasses=evictions=0;max_retained_bytes=0
     for r in rows:
      l=contents[r['left_content']];rr=contents[r['right_content']]
      eligible=len(l)+len(rr)<=16
      if mode=='content': key=tuple(sorted((r['left_content'],r['right_content'])))
      elif mode=='allocation_fixed':key=tuple(sorted((r['left_allocation'],r['right_allocation'])))
      else:key=tuple(sorted((aliases.get(r['left_allocation'],r['left_allocation']),aliases.get(r['right_allocation'],r['right_allocation']))))
      if not eligible:
       bypasses+=1;aliases[r['output_allocation']]=r['output_allocation'];continue
      if key in cache:
       hits+=1;aliases[r['output_allocation']]=cache[key][0]
       if policy=='lru':cache.move_to_end(key)
      else:
       misses+=1
       if len(cache)==capacity:cache.popitem(last=False);evictions+=1
       output=r['output_allocation'];aliases[output]=output
       cache[key]=(output,48+8*(len(l)+len(rr)+len(contents[r['output_content']])))
       max_retained_bytes=max(max_retained_bytes,sum(v[1] for v in cache.values()))
     sim.append({'case':entry['case'],'capacity':capacity,'policy':policy,'key':mode,'input_sum_limit':16,'slow_merges':len(rows),'hits':hits,'misses':misses,'bypasses':bypasses,'evictions':evictions,'hit_fraction':hits/len(rows) if rows else 0,'owned_arc_bytes_conservative_peak':max_retained_bytes,'entry_buffer_bytes_fifo_model':48*capacity})
 (a.output/'cases.json').write_text(json.dumps(all_cases,indent=2)+'\n')
 (a.output/'simulation.json').write_text(json.dumps(sim,indent=2)+'\n')
 with (a.output/'simulation.csv').open('w') as f:
  wr=csv.DictWriter(f,fieldnames=list(sim[0]));wr.writeheader();wr.writerows(sim)
 (a.output/'validation.json').write_text(json.dumps({'cases':len(paths),'all_outputs_equal_sorted_union':True,'all_records_are_allocating_path':True,'identity_lifetime_source':'diagnostic Weak-pinned allocation registry','counterfactual_output_identity_remapping':True,'length_limit':16,'notes':['content IDs model equality, not runtime lookup cost','allocation_fixed is observational, allocation_propagated accounts for output sharing','Arc bytes conservatively count shared blocks repeatedly; not additional heap','simulation excludes fast paths and native callback/atomic cache commit']},indent=2)+'\n')
 print(json.dumps([{k:v for k,v in r.items() if k!='content_pairs'} for r in all_cases],indent=2))
if __name__=='__main__':main()
