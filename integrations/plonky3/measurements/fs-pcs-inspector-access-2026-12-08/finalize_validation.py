from pathlib import Path
import difflib,hashlib,json,re,subprocess
W=Path(__file__).resolve().parent
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
patch=[]
for rel in ['transcript.rs','tests/support/inspector_access.rs']:
 before=W/'before/nir'/rel;after=W/'after/nir'/rel
 patch.append('diff --git a/'+rel+' b/'+rel+'\n')
 if not before.exists():patch.append('new file mode 100644\n')
 patch.extend(difflib.unified_diff(before.read_text().splitlines(True) if before.exists() else [],after.read_text().splitlines(True),fromfile='a/'+rel if before.exists() else '/dev/null',tofile='b/'+rel))
(W/'core-inspector-access.patch').write_text(''.join(patch))
checks={}
for name,count,ignored in [('core-tests-final.log',234,0),('plonky3-tests-serial.log',550,7),('plonky3-tests-parallel.log',550,7)]:
 text=(W/name).read_text()
 rows=re.findall(r'test result: ok\. (\d+) passed; (\d+) failed; (\d+) ignored;',text)
 assert rows and 'test result: FAILED' not in text
 totals=[sum(int(r[i]) for r in rows) for i in range(3)]
 assert totals==[count,0,ignored],(name,totals)
 checks[name]={'passed':count,'failed':0,'ignored':ignored,'sha256':sha(W/name)}
for name in ['core-clippy.log','plonky3-clippy-final.log']:
 text=(W/name).read_text();assert 'Finished' in text and 'error:' not in text
 checks[name]={'passed':True,'sha256':sha(W/name)}
builds={}
for backend in ['serial','parallel']:
 p=W/'builds/after'/backend/'build.json';data=json.loads(p.read_text())
 assert data['exit_code']==0
 for label,relative in [(key.split('/',1)[0],key.split('/',1)[1]) for key in data['source_sha256']]:
  root='nir' if label=='mechanism' else 'plonky3'
  assert sha(W/'after'/root/relative)==data['source_sha256'][label+'/'+relative],relative
 for n,b in data['binaries'].items():assert sha(W/'builds/after'/backend/n)==b['sha256']
 builds[backend]={'build_metadata_sha256':sha(p),'matching_sources':len(data['source_sha256']),'binaries':{n:b['sha256'] for n,b in data['binaries'].items()}}
for name in ['patch-validation.json','independent-validation.json']:
 assert json.loads((W/name).read_text())['valid']
for name in ['nir','plonky3']:
 before=json.loads((W/(name+'-before.json')).read_text())
 root=Path('/home/vare/projets')/('nir' if name=='nir' else 'plonky3-fs-inspection')
 assert subprocess.check_output(['git','-C',str(root),'rev-parse','HEAD'],text=True).strip()==before['head']
 for rel,h in before['hashes'].items():assert sha(root/rel)==h,rel
result={'valid':True,'tests_and_lints':checks,'final_measured_builds':builds,'patch_reproduction':json.loads((W/'patch-validation.json').read_text()),'independent_measurement_validation_sha256':sha(W/'independent-validation.json'),'core_patch_sha256':sha(W/'core-inspector-access.patch'),'original_files_unchanged_before_installation':True,'method':'final test logs and source/binary hashes; independently recomputed raw main/heap data; twenty-patch reproduction','limitations':['serial timing noisy; no uniform serial speed gain established','combined borrowed-access and inline-entry implementation; not isolated Weak cost','heap scope BabyBear Fibonacci/current-row preprocessing, 16384 rows; requested Rust heap, not RSS','coverage percentages not regenerated']}
(W/'final-validation.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({'valid':True,'tests':{n:r.get('passed') for n,r in checks.items()},'matching_build_sources':{n:v['matching_sources'] for n,v in builds.items()}}))
