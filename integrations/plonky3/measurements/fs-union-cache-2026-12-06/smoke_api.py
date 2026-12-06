from pathlib import Path
import itertools,json,subprocess
w=Path(__file__).resolve().parent;rows=[];expected={}
for version,fixture,mode,metric in itertools.product(['before','after'],['repeat','unique_identity','unique_rounds'],['full','disabled'],['time','memory']):
 command=[str(w/version/('union_api_'+metric)),fixture,mode,'64','1','0']
 result=subprocess.run(command,capture_output=True,text=True,check=True); row=json.loads(result.stdout)
 assert row['operations']==64
 value=(row['checksum'],row['backend_state']);assert expected.setdefault(fixture,value)==value
 rows.append(dict(row,version=version,command=command))
(w/'api-smoke.json').write_text(json.dumps({'valid':True,'processes':len(rows),'checksums_equal_across_versions_modes_probes':True,'rows':rows},indent=2)+'\n')
for r in rows:
 if r['metric']=='heap':print(r['version'],r['fixture'],r['mode'],r['phase_allocation_calls'],r['peak_extra_bytes'],r['baseline_live_bytes'])
