import collections
import json
from pathlib import Path
import subprocess

root = Path(__file__).parent
rows = [json.loads(line) for line in (root / 'cpu-sampler-selfcheck-final.jsonl').read_text().splitlines()]
metadata = rows[0]
samples = [row for row in rows if row['kind'] == 'sample']
windows = [row for row in rows if row['kind'] == 'window']
pcs = sorted({row['frames'][0] for row in samples})
result = subprocess.run(['addr2line', '-f', '-C', '-e', str(root / 'cpu_sampler_selfcheck'), *pcs], capture_output=True, text=True, check=True).stdout.splitlines()
symbols = {pc: result[2 * index] for index, pc in enumerate(pcs)}
counts = collections.Counter((row['window'], symbols[row['frames'][0]]) for row in samples)
assert metadata['valid'] and metadata['window_count'] == 2
assert metadata['sample_count'] == len(samples) == windows[-1]['end']
assert windows[0]['begin'] == 0 and windows[0]['end'] == windows[1]['begin']
assert all('paused_hot' not in symbols[row['frames'][0]] for row in samples)
assert counts[(0, 'hot_a')] > 0 and counts[(1, 'hot_b')] > 0
assert counts[(1, 'hot_a')] == 0 and counts[(0, 'hot_b')] == 0
negative = json.loads((root / 'cpu-sampler-overflow.jsonl').read_text().splitlines()[0])
assert not negative['valid'] and negative['overflow'] == 1
assert 'foreign thread' in (root / 'cpu-sampler-wrong-owner.log').read_text()
print(json.dumps(metadata, sort_keys=True))
for row in windows:
    print(json.dumps(row, sort_keys=True))
print('exclusive_symbols', dict(counts))
print('depths', dict(collections.Counter(len(row['frames']) for row in samples)))
print('stops', dict(collections.Counter(row['stop_reason'] for row in samples)))
print('positive: passed; overflow: exit97/invalid; wrong-owner: exit97')
print('paused CPU workload: 1200ms; active CPU workloads: 300ms hot_a, 300ms hot_b')
print('sample shares only; requested 1000us does not equal effective timer resolution')
