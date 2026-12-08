from pathlib import Path
import argparse,gzip,hashlib,json,re
parser=argparse.ArgumentParser(description='audit patch 0022 coverage and saved test/source deltas')
parser.add_argument('--root',type=Path,default=Path(__file__).resolve().parent)
parser.add_argument('--core',type=Path,default=Path('/home/vare/projets/nir'))
parser.add_argument('--plonky3',type=Path,default=Path('/home/vare/projets/plonky3-fs-inspection'))
parser.add_argument('--output',type=Path)
args=parser.parse_args()
W=args.root.resolve();CORE=args.core.resolve();P3=args.plonky3.resolve();OLD=CORE/'coverage/2026-12-08'
NEW_TESTS={
 ('p3_challenger','unittests src/lib.rs','fs::inspection::tests::subtranscript_restart_is_scoped'),
 ('p3_challenger','unittests src/lib.rs','fs::inspection::tests::subtranscript_restart_retains_required_inputs'),
 ('fib_air','tests/fib_air.rs','subtranscript_context::inspection_detects_subtranscript_context_loss_in_prover'),
 ('fib_air','tests/fib_air.rs','subtranscript_context::inspection_detects_subtranscript_context_loss_in_verifier')}
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_text())
def cases(path):
 return {(t['package_or_binary'],t['target'],c['name']):c['status'] for t in load(path)['runtime']['targets'] for c in t['test_cases']}
def raw_bytes(path):return path.read_bytes() if path.exists() else gzip.decompress(Path(str(path)+'.gz').read_bytes())
def raw(path):return json.loads(raw_bytes(path))
validated_dir=CORE/'integrations/plonky3/validation/subtranscript-context-2026-12-08'
validated_summary=load(validated_dir/'summary.json')
validated_sources=validated_dir/'source_sha256.json'
assert sha(validated_sources)==validated_summary['source_manifest_sha256']
validated_sources_data=load(validated_sources)
result={'validated_0022_source_manifest_sha256':sha(validated_sources),'date':'2026-12-09','valid':True,'patch':'0022-subtranscript-context-test.patch','patch_sha256':sha(CORE/'integrations/plonky3/patches/0022-subtranscript-context-test.patch'),'new_tests':sorted(NEW_TESTS),'scopes':{},'limits':['file totals include inline test bodies and native code','integration test files are excluded from the default LLVM report; their execution is checked in per-target logs','positive line/region hits do not establish exhaustive branch coverage','this is coverage and correctness evidence, not a performance measurement']}
for scope in ['core','plonky3-serial','plonky3-parallel']:
 old=cases(OLD/scope/'test-targets.json');new=cases(W/scope/'test-targets.json')
 added=set(new)-set(old);removed=set(old)-set(new)
 assert not removed,(scope,removed)
 assert added==(set() if scope=='core' else NEW_TESTS),(scope,added)
 assert all(new[k]==v for k,v in old.items()),scope
 assert all(new[k]=='ok' for k in added),scope
 old_sources=load(OLD/scope/'source_sha256.json');new_sources=load(W/scope/'source_sha256.json')
 changed=[name for name,h in old_sources.items() if new_sources.get(name)!=h]
 new_files=sorted(set(new_sources)-set(old_sources))
 if scope=='core': assert not changed and not new_files
 else:
  assert set(changed)=={'challenger/src/fs/inspection.rs','uni-stark/tests/fib_air.rs'},changed
  assert new_files==['uni-stark/tests/support/subtranscript_context.rs'],new_files
  for name in changed+new_files:assert new_sources[name]==validated_sources_data['plonky3'][name],name
 entry={'same_existing_test_results':True,'added_passing_tests':sorted(added),'removed_tests':[],'changed_sources_since_0021':changed,'added_sources_since_0021':new_files}
 if scope!='core':
  folder=W/scope;data=raw(folder/'coverage.json')['data'][0];path=P3/'challenger/src/fs/inspection.rs';source=path.read_text().splitlines();methods=[]
  symbols=['pub fn with_restarted_subtranscript_for_testing<','pub fn take_subtranscript_restart_for_testing(', 'pub(super) fn restarted_subtranscript(', 'pub(super) fn with_restarted_subtranscript<','pub(super) fn restarting_native<','pub(super) fn take_subtranscript_restart(']
  for marker in symbols:
   start=next(i for i,s in enumerate(source,1) if marker in s)
   fs=[f for f in data['functions'] if f['regions'] and f['filenames'][f['regions'][0][5]]==str(path) and f['regions'][0][0]==start]
   assert fs and sum(f['count'] for f in fs)>0,(scope,marker,start)
   methods.append({'symbol':marker,'line':start,'emitted_instantiations':len(fs),'called_instantiations':sum(f['count']>0 for f in fs),'summed_entry_count':sum(f['count'] for f in fs)})
  block=next(b for b in raw_bytes(folder/'coverage.lcov').decode().split('end_of_record') if f'SF:{path}\n' in b)
  hits={int(parts[0]):int(parts[1]) for parts in (l[3:].split(',') for l in block.splitlines() if l.startswith('DA:'))}
  sites={}
  for marker in ['if self.restarted_subtranscript.as_deref() == Some(label)', 'self.inspector = Self::new(self.mode()?).inspector;', 'return faults::restarting_native(|| self.observe_commitment(label, value, observe));']:
   line=next(i for i,s in enumerate(source,1) if marker in s);assert hits.get(line,0)>0,(scope,marker)
   sites[marker]={'line':line,'hits':hits[line]}
  patch=(CORE/'integrations/plonky3/patches/0022-subtranscript-context-test.patch').read_text()
  new_lines=[];selected=False;n=0
  for l in patch.splitlines():
   if l.startswith('+++ '):selected=l=='+++ b/challenger/src/fs/inspection.rs'
   elif selected and l.startswith('@@'):
    n=int(re.search(r'\+(\d+)',l)[1])
   elif selected and l.startswith('+'):
    new_lines.append(n);n+=1
   elif selected and l.startswith(' '):n+=1
  mapped=[n for n in new_lines if n in hits];zero=[n for n in mapped if hits[n]==0]
  entry['restart_methods']=methods;entry['inspection_restart_sites']=sites
  entry['added_inspection_lines']={'added_source_lines':len(new_lines),'mapped_DA_lines':len(mapped),'positive_DA_lines':len(mapped)-len(zero),'zero_DA_lines':[{'line':n,'source':source[n-1]} for n in zero],'unmapped_source_lines':len(new_lines)-len(mapped),'note':'diagnostic added-line DA inventory; not a replacement for LLVM LF/LH percentages'}
  entry['e2e_fixture_in_default_coverage']=any(f['filename']==str(P3/'uni-stark/tests/support/subtranscript_context.rs') for f in data['files'])
 result['scopes'][scope]=entry
p=args.output or W/'validation/patch-0022-audit.json';p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps({s:{'added_tests':len(r['added_passing_tests']),'added_line_coverage':r.get('added_inspection_lines')} for s,r in result['scopes'].items()},indent=2))
