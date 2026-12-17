"""verify the measured inputs and final source tree against their SHA-256 manifests"""
from pathlib import Path
import hashlib, json, sys, re, subprocess
if not __debug__: raise RuntimeError("run without -O")
root=Path(__file__).resolve().parent.parent
data=root/'data'
def read(path):return json.loads(path.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def total(path):
    s=path.read_text()
    assert 'FAILED' not in s
    return sum(map(int,re.findall(r'test result: ok. (\d+) passed',s)))
env=read(data/'builds.json')
src={name:read(data/(name+'-sources.json')) for name in ('original','compact','optimized')}
ref=read(data/'reference-sources.json')
assert len(ref)==1067 and sum(k.startswith('plonky3/') for k in ref)==1036
assert all(x.keys()==ref.keys() for x in src.values())
assert all(ref[k]==x[k] for k in ref if k.startswith('plonky3/') for x in src.values())
assert [k for k in ref if ref[k]!=src['compact'][k]]==['nir/transcript.rs']
assert [k for k in ref if ref[k]!=src['optimized'][k]]==['nir/transcript.rs']
for version in src:
    for backend in ('serial','parallel'):
        meta=env[version][backend]
        assert meta['exit_code']==0 and meta['source_manifest_sha256']==sha(data/(version+'-sources.json'))
        assert meta['command']==env['original'][backend]['command']
        assert meta['rustc']==env['original'][backend]['rustc']
        assert meta['environment']['RUSTFLAGS']=='-C target-cpu=native'
for name,src0 in [('before',ref),('after',src['optimized'])]:
    manifest=read(root/'history'/(name+'-sources.json'))
    assert all(manifest.get(k)==v for k,v in src0.items())
for metric,exe in [('heap','inspection_memory'),('time','inspection_time')]:
    for path in data.glob(metric+'-*.jsonl'):
        for line in path.read_text().splitlines():
            sample=json.loads(line)
            assert sample['sha256']==env[sample['version']][sample['backend']]['binaries'][exe]['sha256']
assert total(data/'core.log')==total(data/'core-release.log')==289
for f in ('core.log','core-release.log'):
    for name in ('test_origin_append','test_origin_validation_order','test_round_summary_transitions','cross_round_check_supports_an_arbitrary_number_of_rounds'):
        assert name+' ... ok' in (data/f).read_text()
for f in ('check-serial.log','check-parallel.log'):
    assert total(data/f)==7 and 'inspection_preserves_preprocessed_next_row ... ok' in (data/f).read_text()
assert 'value_origin_bytes=56' in (data/'layout.log').read_text()
if len(sys.argv)==3:
    roots={'nir':Path(sys.argv[1]),'plonky3':Path(sys.argv[2])}
    for key,v in src['optimized'].items():
        name,path=key.split('/',1)
        assert sha(roots[name]/path)==v,key
elif len(sys.argv)!=1: raise SystemExit('provide both roots or neither')
assert json.loads(subprocess.check_output([sys.executable,str(root/'tools/analyze.py')]))==read(root/'summary.json')
print('verified sources, proof identities, history, tests, samples and summary')
for tool,material in [('control','control/summary.json'),('diagnostics','experiments.json')]:
    assert json.loads(subprocess.check_output([sys.executable,str(root/f'tools/{tool}.py')]))==read(root/material)
exploratory=read(root/'screen/builds.json')
for run in ('first','second','third','fourth'):
    for line in (root/f'screen/{run}.jsonl').read_text().splitlines():
        sample=json.loads(line)
        v=sample['version']
        expected=env[v]['serial']['binaries']['inspection_time']['sha256'] if v in env else exploratory[v]['binary']
        assert sample['sha256']==expected
for v in src:
    path=root/'profiles'/v
    manifest=read(path/'manifest.json')
    report=read(path/'summary.json')
    assert report['sha256']==manifest['binary_sha256']==env[v]['serial']['binaries']['inspection_time']['sha256']
    assert sha(root/'profiling/profile.py')==manifest['script_sha256']
    assert sha(root/'profiling/serial_pc.c')==manifest['source_sha256']
    assert all(sha(path/f)==digest for f,digest in report['inputs'].items())
    assert sum(x['samples'] for x in read(path/'pcs.json'))==report['samples']
print('verified confirmation, experimental builds and profile inputs')
