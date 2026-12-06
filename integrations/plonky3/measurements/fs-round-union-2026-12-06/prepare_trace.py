from pathlib import Path
import subprocess,shutil,os,re,json,hashlib,difflib
import argparse
parser=argparse.ArgumentParser()
parser.add_argument('--workspace',type=Path,default=Path('/tmp/fs-round-union-2026-12-06'))
parser.add_argument('--core',type=Path,default=Path('/home/vare/projets/nir'))
parser.add_argument('--plonky3',type=Path,default=Path('/home/vare/projets/plonky3-fs-inspection'))
args=parser.parse_args();w=args.workspace.resolve();w.mkdir(parents=True,exist_ok=True);core=args.core.resolve();p3=args.plonky3.resolve();c=w/'trace-core';p=w/'trace-plonky3'
archive=Path(__file__).resolve().parent
assert (core/'transcript.rs').read_bytes()==(archive/'transcript.before.rs').read_bytes(),'use the saved baseline mechanism revision'

c.mkdir()
for f in list(core.glob('*.rs'))+[core/'Cargo.toml',core/'Cargo.lock']:shutil.copyfile(f,c/f.name)
for name in ('tests','benches','examples'):
 if (core/name).exists():shutil.copytree(core/name,c/name)
env=os.environ.copy();env.update(GIT_CONFIG_COUNT='2',GIT_CONFIG_KEY_0='protocol.allow',GIT_CONFIG_VALUE_0='never',GIT_CONFIG_KEY_1='protocol.file.allow',GIT_CONFIG_VALUE_1='always',GIT_OPTIONAL_LOCKS='0',GIT_TERMINAL_PROMPT='0')
with (w/'trace-preparation.log').open('w') as log:
 subprocess.run(['git','clone','--shared','--local','--no-checkout','--template=',str(p3),str(p)],env=env,stdout=log,stderr=log,check=True)
 subprocess.run(['git','checkout','--detach',(core/'integrations/plonky3/BASE_REVISION').read_text().strip()],cwd=p,env=env,stdout=log,stderr=log,check=True)
 subprocess.run(['python3',str(core/'integrations/plonky3/prepare.py'),str(p)],env=env,stdout=log,stderr=log,check=True)
for name in ('challenger','fri','uni-stark'):
 f=p/name/'Cargo.toml';s=f.read_text();s,n=re.subn(r'fs_vuln_detection = \{ path = "[^"]+", optional = true \}', 'fs_vuln_detection = { path = "../../trace-core", optional = true }',s);assert n==1;f.write_text(s)
(c/'lib.rs').write_text((c/'lib.rs').read_text()+'\n// temporary diagnostic API, absent from the source repository\npub mod round_union_probe;\n')
s=(c/'transcript.rs').read_text();start=s.index('    fn merge_submitted_rounds(');end=s.index('    fn from_operation(',start);before=s[start:end];after=before
anchor='''        let (Some(left), Some(right)) = (left, right) else {
            return left.as_ref().or(right.as_ref()).cloned();
        };'''
assert after.count(anchor)==1;after=after.replace(anchor,anchor.replace('            return','            crate::round_union_probe::path(0);\n            return'))
anchor='''        if Arc::ptr_eq(left, right) || left == right {
            return Some(Arc::clone(left));
        }'''
assert after.count(anchor)==1;after=after.replace(anchor,anchor.replace('            return','            crate::round_union_probe::path(if Arc::ptr_eq(left, right) { 1 } else { 2 });\n            return'))
anchor='''                    if index == smaller.len() {
                        return Some(Arc::clone(larger));
                    }'''
assert after.count(anchor)==1;after=after.replace(anchor,anchor.replace('                        return','                        crate::round_union_probe::path(3);\n                        return'))
assert after.count('        Some(merged.into())')==1
after=after.replace('        Some(merged.into())','''        let result: Arc<[usize]> = merged.into();
        crate::round_union_probe::allocated(left, right, &result);
        Some(result)''')
s=s[:start]+after+s[end:];(c/'transcript.rs').write_text(s)
probe='''use serde_json::{Value, json};
#[path = "inspection/common.rs"]
mod common;
struct UnionProbe;
impl common::Probe for UnionProbe {
    type State = ();
    const KIND: &'static str = "union_trace";
    fn start() { fs_vuln_detection::round_union_probe::start(); }
    fn stop(_: ()) -> Value {
        let count = fs_vuln_detection::round_union_probe::stop();
        json!({ "captured_unions": count, "diagnostic_only": true })
    }
}
fn main() { common::run::<UnionProbe>(&common::Options::parse(1)); }
'''
(p/'uni-stark/benches/inspection_time.rs').write_text(probe)
patch=[]
for src,dst in [(core/'lib.rs',c/'lib.rs'),(core/'transcript.rs',c/'transcript.rs'),(p3/'uni-stark/benches/inspection_time.rs',p/'uni-stark/benches/inspection_time.rs')]:
 patch.extend(difflib.unified_diff(src.read_text().splitlines(keepends=True),dst.read_text().splitlines(keepends=True),fromfile=str(src),tofile=str(dst)))
(w/'trace-instrumentation.patch').write_text(''.join(patch))
print('Prepared temporary diagnostic workspaces only')

# restore the accepted instrumentation including its test-only identity checks
bundle=archive/'trace_sources'
for name in json.loads((archive/'trace-source-bundle.json').read_text()):
 kind,relative=name.split('/',1);shutil.copyfile(bundle/name,(c if kind=='core' else p)/relative)
