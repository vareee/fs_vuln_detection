from pathlib import Path
import collections,csv,json,statistics
W=Path(__file__).resolve().parent
rows=list(csv.DictReader((W/'analysis/phase/cases.csv').open()))
for r in rows:
 for k in r:
  if k not in ['backend','field','scenario','mode','probe']:r[k]=float(r[k])
key=lambda r:tuple(r[k] for k in ['backend','field','scenario','log_height','max_log_arity','mode','probe'])
lookup={key(r):r for r in rows}
text=['# Phase timing results','',
 'Wall values below use arithmetic means, so disjoint phases add to total prove time. Medians, quartiles and process-mean ranges are retained in cases.csv. PCS opening excludes child FRI; its own evaluation/reduction/dispatch are included. CPU sampler attribution overlaps these phases and must not be added as another wall-time component.','',
 '| Backend / mode | Prove ms | PCS commitments ms | AIR quotient ms | PCS open excluding FRI ms | FRI ms | Other ms | Process CPU ms |',
 '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
for backend in ['serial','parallel']:
 for mode in ['native','full','disabled']:
  r=lookup[(backend,'baby-bear','fibonacci',14.,1.,mode,'phase')]
  cols=['wall_ns','pcs_commit_wall_ns','air_quotient_wall_ns','pcs_open_without_fri_wall_ns','fri_total_wall_ns','other_wall_ns','process_cpu_ns']
  text.append('| '+backend+' / '+mode+' | '+' | '.join(f'{r[n+"_mean"]/1e6:.3f}' for n in cols)+' |')
text += ['','BabyBear/Fibonacci, 16384 rows, binary FRI, blowup4, final length1,16queries, zeroPoW. Each row has30 measured calls in3 independent processes.','',
 '| Backend / mode | PCS evaluation ms | PCS reduction ms | FRI native MMCS ms | FRI binding ms | FRI folding ms | FRI roll-in ms | FRI residual ms |',
 '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |']
for backend in ['serial','parallel']:
 for mode in ['native','full','disabled']:
  r=lookup[(backend,'baby-bear','fibonacci',14.,1.,mode,'phase')]
  cols=['pcs_evaluate','pcs_reduce','fri_commit','fri_bind','fri_fold','fri_rollin','fri']
  text.append('| '+backend+' / '+mode+' | '+' | '.join(f'{r[n+"_exclusive_wall_ns_mean"]/1e6:.3f}' for n in cols)+' |')
text+=['','## Serial/parallel speedups across all measured fields and scenarios','',
 'Median (range) of24 matched workload ratios per mode. Total prove ratios use medians; phase ratios use means. Above1 means parallel is faster.','',
 '| Mode | Prove | PCS reduction | FRI folding | Native FRI commitments |',
 '| --- | ---: | ---: | ---: | ---: |']
for mode in ['native','full','disabled']:
 ratios=collections.defaultdict(list)
 for r in rows:
  if r['backend']!='parallel' or r['mode']!=mode or r['probe']!='phase':continue
  k=key(r);s=lookup[('serial',)+k[1:]]
  for n,suffix in [('wall_ns','median'),('pcs_reduce_exclusive_wall_ns','mean'),('fri_fold_exclusive_wall_ns','mean'),('fri_commit_exclusive_wall_ns','mean')]:
   ratios[n].append(s[n+'_'+suffix]/r[n+'_'+suffix])
 cells=[]
 for n in ['wall_ns','pcs_reduce_exclusive_wall_ns','fri_fold_exclusive_wall_ns','fri_commit_exclusive_wall_ns']:
  v=ratios[n];cells.append(f'{statistics.median(v):.2f} ({min(v):.2f}–{max(v):.2f})')
 text.append('| '+mode+' | '+' | '.join(cells)+' |')
text+=['','## All16384-row default-arity cases','', '| Field / scenario / backend / mode | Prove ms | PCS reduction ms | FRI fold ms | FRI binding ms |','| --- | ---: | ---: | ---: | ---: |']
for r in rows:
 if r['log_height']!=14 or r['max_log_arity']!=1 or r['probe']!='phase':continue
 text.append('| '+' / '.join(r[k] for k in ['field','scenario','backend','mode'])+' | '+' | '.join(f'{r[n+"_mean"]/1e6:.3f}' for n in ['wall_ns','pcs_reduce_exclusive_wall_ns','fri_fold_exclusive_wall_ns','fri_bind_exclusive_wall_ns'])+' |')
(W/'analysis/phase/REPORT.md').write_text('\n'.join(text)+'\n')
print('\n'.join(text[:28]))
