"""validate source manifests, sample binaries and the two test-only edits after timing"""
from pathlib import Path
import json,hashlib,difflib,subprocess,re,sys
if not __debug__:
    raise RuntimeError('run without -O')
root=Path(__file__).resolve().parent.parent
def read(p):
    return json.loads((root/p).read_text())
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
for name in ['before','after']:
    src=read('tools/'+('baseline' if name=='before' else 'source')+'.json')
    diagnostic=read(f'history/{name}-sources.json')
    assert len(src)==1067 and all(diagnostic[k]==v for k,v in src.items())
    assert sum(k.startswith('plonky3/') for k in src)==1036
    for backend in ['serial','parallel']:
        meta=read(f'data/{name}-{backend}.json')
        assert meta['source_sha256']==src and meta['exit_code']==0
        for metric in ['heap','time']:
            exe='inspection_memory' if metric=='heap' else 'inspection_time'
            for line in (root/f'data/{metric}.jsonl').read_text().splitlines():
                sample=json.loads(line)
                if (sample['version'],sample['backend'])==(name,backend):
                    assert sample['sha256']==meta['binaries'][exe]['sha256']
a,b,c=[read('tools/'+n+'.json') for n in ['baseline','source','final']]
assert a.keys()==b.keys()==c.keys()
assert [k for k in a if a[k]!=b[k]]==['nir/tests/support/'+n+'.rs' for n in
    ['collection','journal_storage','native_input','owned_operations','pcs_arithmetic']]+['nir/transcript.rs']
assert [k for k in b if b[k]!=c[k]]==['nir/transcript.rs']
log=(root/'data/core.log').read_text()
assert sum(map(int,re.findall(r'test result: ok. (\d+) passed',log)))==287 and 'FAILED' not in log
assert 'value_origin_bytes=56' in (root/'data/layout.log').read_text()
for name in ('test_round_boundaries','test_round_summary_transitions','cross_round_check_supports_an_arbitrary_number_of_rounds'):
    assert name+' ... ok' in log
if len(sys.argv)==3:
    roots={'nir':Path(sys.argv[1]),'plonky3':Path(sys.argv[2])}
    for k,v in c.items():
        label,path=k.split('/',1)
        assert digest(roots[label]/path)==v,k
    text=(roots['nir']/'transcript.rs').read_text()
    restored=text.replace('        // cross both the submitted mask and compact challenge boundaries\n        const ROUND_COUNT: usize = 257;', '        const ROUND_COUNT: usize = 32;').replace('            assert!(message(63).different_inputs(&large));\n            assert!(large.different_inputs(&message(63)));\n','')
    assert restored.split('#[cfg(test)]\nmod tests {')[0]==text.split('#[cfg(test)]\nmod tests {')[0]
    assert hashlib.sha256(restored.encode()).hexdigest()==b['nir/transcript.rs']
elif len(sys.argv)!=1:
    raise SystemExit('supply both roots, or neither')
out=subprocess.check_output([sys.executable,str(root/'tools/analyze.py')])
assert json.loads(out)==read('summary.json')
print('verified samples, source manifests, 287 core tests, layout, history and summary')
