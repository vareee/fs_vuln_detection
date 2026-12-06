from pathlib import Path
import csv, json, statistics
w=Path('/tmp/fs-pcs-performance-2026-12-05')
s=json.loads((w/'results/analysis/summary.json').read_text())
p=json.loads((w/'results/provenance.json').read_text())
with (w/'results/analysis/combined_summary.csv').open() as f:
 rows=list(csv.DictReader(f))
def band(d): return f"{d['median']:.2f}× ({d['min']:.2f}–{d['max']:.2f}×)"
def dist(v): return {'median':statistics.median(v),'min':min(v),'max':max(v)}
def name(m):return {'full':'Full','native':'Native','disabled':'Disabled'}[m]
parts=['All **648 cases** passed validation: **19,440 timings** and **1,944 heap samples**\nfrom 3,888 independent measurement processes. The rebuilt probes pass Clippy\n(with the existing `nonminimal_bool` exception); the allocator checks and twelve\npreliminary Full checks also pass. Preliminary checks are not part of the dataset.\n\n### Matched overhead\n\nEach entry is the median of 108 per-configuration ratios, with their minimum and\nmaximum. Ratios divide by Native with identical field, scenario, phase and all\ntrace/FRI parameters. They do not represent a workload-weighted average.\n\n| Mode / phase | Time / Native | Added peak heap / Native |\n| --- | ---: | ---: |']
for row in s['important_results']:
 parts.append(f"| {name(row['mode'])} {row['phase']} | {band(row['time_ratio_to_native']['distribution'])} | {band(row['peak_extra_ratio_to_native']['distribution'])} |")
parts.append('\n### Absolute values at 16384 rows\n\nBinary FRI, blowup four, final length one, sixteen queries. Time medians are in ms;\nadded peak requested heap is in MiB (`2^20` bytes), above the phase-entry baseline.')
fields={'baby-bear':'BabyBear','goldilocks':'Goldilocks','koala-bear':'KoalaBear'}
for phase in ('prove','verify'):
 parts.extend(['\n#### '+phase,'\n| Field / scenario | Native ms | Full ms | Disabled ms | Native MiB | Full MiB | Disabled MiB |','| --- | ---: | ---: | ---: | ---: | ---: | ---: |'])
 for field in fields:
  for scenario in ('fibonacci','preprocessing'):
   matched={r['mode']:r for r in rows if r['field']==field and r['scenario']==scenario and r['phase']==phase and r['sweep']=='size_arity' and r['log_height']=='14' and r['max_log_arity']=='1'}
   assert len(matched)==3
   cells=[fields[field]+' / '+scenario]+[f"{float(matched[m]['median_ms']):.3f}" for m in ('native','full','disabled')]+[f"{float(matched[m]['peak_extra_bytes'])/2**20:.3f}" for m in ('native','full','disabled')]
   parts.append('| '+' | '.join(cells)+' |')
parts.extend(['\n### Growth across trace sizes','\nThe trace increases from 256 to 16384 rows (64×). Each range covers 18 matched\nfield/scenario/arity pairs with fixed blowup, final length and query count.','\n| Mode / phase | Time growth | Added peak heap growth |','| --- | ---: | ---: |'])
for mode in ('native','full','disabled'):
 for phase in ('prove','verify'):
  rr=[r for r in s['size_growth'] if r['mode']==mode and r['phase']==phase]
  assert len(rr)==18
  parts.append(f"| {name(mode)} {phase} | {band(dist([r['median_ms']['growth_ratio'] for r in rr]))} | {band(dist([r['peak_extra_bytes']['growth_ratio'] for r in rr]))} |")
parts.extend(['\n### FRI parameter changes at 4096 rows','\nThese ratios compare Full with Full at the default parameters, **not with Native**.\nEach cell summarizes the six field/scenario pairs; only the named FRI parameter\nchanges. The default is binary FRI, blowup four, final length one and sixteen queries.','\n| Parameter | Phase | Time / default | Added peak heap / default |','| --- | --- | ---: | ---: |'])
for sweep,key,vals,label in [('blowup','log_blowup',(1,3),'Blowup'),('final_poly','log_final_poly_len',(2,4),'Final length'),('queries','num_queries',(8,32),'Queries')]:
 for v in vals:
  for phase in ('prove','verify'):
   rr=[r for r in s['parameter_effects_at_height_4096'] if r['sweep']==sweep and r[key]==v and r['phase']==phase and r['mode']=='full']
   assert len(rr)==6
   value=v if key=='num_queries' else 1<<v
   parts.append(f"| {label} {value} | {phase} | {band(dist([r['median_ms_ratio_to_default_fri'] for r in rr]))} | {band(dist([r['peak_extra_bytes_ratio_to_default_fri'] for r in rr]))} |")
noise=s['timing_variation']['distribution']
parts.append(f"\nTiming variation `(p75−p25)/median` has a median of **{noise['median']:.3f}**\nand a maximum of **{noise['max']:.3f}** over the measured cases. The CSV retains\npercentiles, minima/maxima and the range of the three process medians; all raw\nsamples remain in each sweep’s `samples.jsonl`.")
if not p['varying_heap_cases']:
 parts.append('\nAll three heap repeats agree exactly for peak extra bytes, allocation-call\ncount and cumulative requested bytes in every case.')
else:
 parts.append(f"\nHeap repetition variability occurs in {len(p['varying_heap_cases'])} cases; the\nCSV retains per-metric minima and maxima and provenance lists those cases.")
parts.append('\nThe current instrumented paths retain material costs. These measurements do not\nisolate allocation, locks, scalar FRI folds or journal records from each other;\ntargeted profiling is the next step before selecting optimizations.')
report=w/'docs/integrations/plonky3/PCS_PERFORMANCE.md'
text=report.read_text()
text=text.replace('PENDING_RESULTS: complete this report only after all four sweeps and the raw-data\nvalidation pass','Measured locally on **2026-12-05**. All four sweeps and the independent raw-data\nvalidation completed successfully.')
text=text.replace('The planned schedule has 648 cases:', 'The schedule contains 648 cases:')
text=text.replace('PENDING_RESULTS: report successful matrix/sample validation, matched Native\nratios, absolute values at 16384 rows, timing variability and repeat consistency\nfrom the final analysis JSON/CSV','\n'.join(parts))
links=['The data and exact build/run provenance are saved separately from earlier snapshots.\n', '- [Build, checks, run commands and scope](measurements/fs-pcs-scaling-2026-12-05/provenance.json)', '- [Source preservation audit](measurements/fs-pcs-scaling-2026-12-05/source-audit.json)', '- [Saved analysis script](measurements/fs-pcs-scaling-2026-12-05/analyze_scaling.py)']
text=text.replace('PENDING_ARTIFACT_LINKS: verify the final dataset and provenance paths before saving','\n'.join(links))
plots=['\n### Scaling figures','\nLogarithmic axes; time bands show p25–p75 and heap bands show min–max.\nEach figure covers the three fields and maximum FRI arities 2/4/8.']
for scenario in ('fibonacci','preprocessing'):
 for phase in ('prove','verify'):
  base=f'measurements/fs-pcs-scaling-2026-12-05/analysis/plots/{scenario}_{phase}'
  plots.append(f'- {scenario} {phase}: [time]({base}_time_scaling.png), [heap]({base}_heap_scaling.png)')
plots.append('\nMatching PDF exports are stored alongside the PNGs.\n')
text=text.replace('\n## Tracked boundary','\n'+'\n'.join(plots)+'\n## Tracked boundary')
text=text.replace('## Next work','## Plan status\n\n- [x] Rebuild the existing probes against the current PCS integration\n- [x] Check allocator accounting and Native equality controls\n- [x] Measure time and heap across the complete serial matrix\n- [x] Independently validate raw data and generate tables/figures\n- [x] Preserve source fingerprints and reproduction commands\n\n## Next work')
assert 'PENDING' not in text
report.write_text(text)
print('\n'.join(parts[:6]))
