from pathlib import Path
import collections,csv,statistics
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
W=Path(__file__).resolve().parent
OUT=W/'analysis/plots';OUT.mkdir(parents=True,exist_ok=True)
rows=list(csv.DictReader((W/'analysis/phase/cases.csv').open()))
for r in rows:
 for k in r:
  if k not in ['backend','field','scenario','mode','probe']:r[k]=float(r[k])
lookup={tuple(r[k] for k in ['backend','field','scenario','log_height','max_log_arity','mode','probe']):r for r in rows}
labels=['serial / Native','serial / Full','serial / Disabled','parallel / Native','parallel / Full','parallel / Disabled']
pairs=[(b,m) for b in ['serial','parallel'] for m in ['native','full','disabled']]
parts=[('pcs_commit_wall_ns_mean','PCS commitments','#386cb0'),('air_quotient_wall_ns_mean','AIR quotient','#8c96c6'),('pcs_open_without_fri_wall_ns_mean','PCS opening, excluding FRI','#fdb462'),('fri_total_wall_ns_mean','FRI','#e6550d'),('other_wall_ns_mean','Other / cleanup','#bdbdbd')]
fig,axes=plt.subplots(1,2,figsize=(14,5.8),sharey=True,sharex=True)
for ax,scenario in zip(axes,['fibonacci','preprocessing']):
 offsets=[0.]*6
 for column,label,color in parts:
  values=[lookup[(b,'baby-bear',scenario,14.,1.,m,'phase')][column]/1e6 for b,m in pairs]
  ax.barh(range(6),values,left=offsets,label=label,color=color,edgecolor='white',linewidth=.5)
  offsets=[a+b for a,b in zip(offsets,values)]
 for i,total in enumerate(offsets):ax.text(total+max(offsets)*.012,i,f'{total:.1f}',va='center',fontsize=9)
 ax.set_yticks(range(6),labels);ax.set_xlim(0,320);ax.set_xlabel('Mean prove wall time, ms')
 ax.set_title('Fibonacci' if scenario=='fibonacci' else 'Current-row preprocessing')
 ax.grid(axis='x',alpha=.2);ax.set_axisbelow(True);ax.axhline(2.5,color='#444',linewidth=.7,linestyle='--')
axes[0].invert_yaxis()
fig.suptitle('Diagnostic build: where prove time is spent (BabyBear)',fontsize=16)
handles,legend=axes[0].get_legend_handles_labels();fig.legend(handles,legend,loc='upper center',bbox_to_anchor=(.5,.91),ncol=5,frameon=False)
fig.text(.5,.015,'16384 trace rows · binary FRI · 4× blowup · 16 queries · 30 measured calls per bar\nDisjoint nested phases; inspector CPU work is already inside these times',ha='center',fontsize=10)
fig.subplots_adjust(left=.12,right=.99,top=.76,bottom=.18,wspace=.10)
for ext in ['png','pdf']:fig.savefig(OUT/f'phase_decomposition.{ext}',dpi=180)
plt.close(fig)
fig,ax=plt.subplots(figsize=(10.5,5.5))
phase_cols=[('pcs_reduce_exclusive_wall_ns_mean','PCS reduction'),('fri_fold_exclusive_wall_ns_mean','FRI folding'),('fri_commit_exclusive_wall_ns_mean','FRI commitments')]
colors={'native':'#333333','full':'#d95f02','disabled':'#1f78b4'}
for mi,mode in enumerate(['native','full','disabled']):
 meds=[];low=[];high=[]
 for col,label in phase_cols:
  ratios=[]
  for r in rows:
   if r['backend']=='parallel' and r['mode']==mode and r['probe']=='phase':
    s=lookup[('serial',)+tuple(r[k] for k in ['field','scenario','log_height','max_log_arity','mode','probe'])]
    ratios.append(s[col]/r[col])
  med=statistics.median(ratios);meds.append(med);low.append(med-min(ratios));high.append(max(ratios)-med)
 x=[i+(mi-1)*.23 for i in range(3)]
 ax.bar(x,meds,width=.21,label=mode.title(),color=colors[mode])
 ax.errorbar(x,meds,yerr=[low,high],fmt='none',ecolor=colors[mode],capsize=3)
ax.set_xticks(range(3),[p[1] for p in phase_cols]);ax.axhline(1,color='#555',linestyle='--');ax.set_ylabel('Serial / parallel wall time');ax.set_title('Diagnostic build: parallel speedup by phase');ax.legend(frameon=False);ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True)
fig.text(.5,.025,'Median and full range across 24 matched workloads per mode\nRanges describe workload differences, not statistical confidence intervals',ha='center',fontsize=10)
fig.subplots_adjust(left=.1,right=.98,top=.9,bottom=.2)
for ext in ['png','pdf']:fig.savefig(OUT/f'kernel_speedups.{ext}',dpi=180)
plt.close(fig)
print('saved 2 figures as PNG and PDF')
