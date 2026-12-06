from pathlib import Path
import hashlib,json,os,re,shutil,subprocess
w=Path(__file__).resolve().parent
real=Path('/home/vare/projets/nir'); p3real=Path('/home/vare/projets/plonky3-fs-inspection'); core=w/'core'; p3=w/'plonky3'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
for label,root in [('core',real),('plonky3',p3real)]:
 names=set(subprocess.check_output(['git','ls-files','-c','-o','--exclude-standard','-z'],cwd=root).decode().split('\0')); names.discard(''); names.add('Cargo.lock')
 snapshot={'root':str(root),'head':subprocess.check_output(['git','rev-parse','HEAD'],cwd=root,text=True).strip(),'status':subprocess.check_output(['git','status','--porcelain'],cwd=root,text=True),'hashes':{n:sha(root/n) for n in sorted(names) if (root/n).is_file()}}
 (w/(label+'-resume.json')).write_text(json.dumps(snapshot,indent=2)+'\n')
core.mkdir()
for src in list(real.glob('*.rs'))+[real/'Cargo.toml',real/'Cargo.lock']:shutil.copyfile(src,core/src.name)
for name in ['tests','benches','examples']:shutil.copytree(real/name,core/name)
(w/'transcript.after.rs').write_bytes((core/'transcript.rs').read_bytes())
before=subprocess.check_output(['git','show','HEAD:transcript.rs'],cwd=real)
(w/'transcript.before.rs').write_bytes(before);(core/'transcript.rs').write_bytes(before)
shutil.copyfile(core/'tests/support/round_union_cache.rs',w/'round_union_cache.rs');(core/'tests/support/round_union_cache.rs').unlink()
env=os.environ.copy();env.update(GIT_CONFIG_COUNT='3',GIT_CONFIG_KEY_0='protocol.allow',GIT_CONFIG_VALUE_0='never',GIT_CONFIG_KEY_1='protocol.file.allow',GIT_CONFIG_VALUE_1='always',GIT_CONFIG_KEY_2='core.hooksPath',GIT_CONFIG_VALUE_2='/dev/null',GIT_OPTIONAL_LOCKS='0',GIT_TERMINAL_PROMPT='0')
with (w/'preparation.log').open('w') as log:
 subprocess.run(['git','clone','--shared','--local','--no-checkout','--template=',str(p3real),str(p3)],env=env,stdout=log,stderr=log,check=True)
 subprocess.run(['git','checkout','--detach',(real/'integrations/plonky3/BASE_REVISION').read_text().strip()],cwd=p3,env=env,stdout=log,stderr=log,check=True)
 subprocess.run(['python3',str(real/'integrations/plonky3/prepare.py'),str(p3)],env=env,stdout=log,stderr=log,check=True)
for name in ['challenger','fri','uni-stark']:
 p=p3/name/'Cargo.toml';text=p.read_text(); text,n=re.subn(r'fs_vuln_detection = \{ path = "[^"]+", optional = true \}', 'fs_vuln_detection = { path = "../../core", optional = true }',text);assert n==1;p.write_text(text)
old=real/'integrations/plonky3/measurements/fs-label-table-2026-12-06'
for name in ['compare_labels.py','analyze_labels.py','summarize_labels.py']:shutil.copyfile(old/name,w/name)
(w/'expected_source_delta.json').write_text(json.dumps({'changed':['mechanism/transcript.rs'],'added':['mechanism/tests/support/round_union_cache.rs']},indent=2)+'\n')
print('isolated baseline ready',flush=True)
