"""stage documentation only after validating the final measurement matrix"""

import hashlib
import json
from pathlib import Path


W = Path(__file__).resolve().parent
R = Path('/home/vare/projets/nir')
OUT = W / 'docstage'
validation = json.loads((W / 'dataset-validation.json').read_text())
assert validation['valid'] and validation['cases'] == 1296
assert not OUT.exists()
OUT.mkdir()
edits = {}


def stage(name, text):
    original = (R / name).read_bytes() if (R / name).exists() else None
    destination = OUT / name
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(text)
    edits[name] = {
        'before': hashlib.sha256(original).hexdigest() if original is not None else None,
        'after': hashlib.sha256(destination.read_bytes()).hexdigest()
    }


name = 'README.md'
text = (R / name).read_text()
assert text.count('integrations/plonky3/PARALLEL_PERFORMANCE.md') == 3
text = text.replace('integrations/plonky3/PARALLEL_PERFORMANCE.md', 'integrations/plonky3/FINAL_PERFORMANCE.md')
text = text.replace('serial and four-worker parallel time/heap measurements and figures, is recorded in',
                    'serial and four-worker parallel time/heap measurements, is recorded in')
stage(name, text)

name = 'integrations/plonky3/README.md'
text = (R / name).read_text()
old = '- [PARALLEL_PERFORMANCE.md](PARALLEL_PERFORMANCE.md): current Native/Full/Disabled time and heap scaling in serial and four-worker parallel builds'
new = '- [FINAL_PERFORMANCE.md](FINAL_PERFORMANCE.md): complete current Native/Full/Disabled prove/verify time and heap matrix after PCS/FRI inspector-access optimizations\n- [PARALLEL_PERFORMANCE.md](PARALLEL_PERFORMANCE.md): historical serial/parallel time and heap matrix after patch 0019'
assert text.count(old) == 1
text = text.replace(old, new)
old = '''The current [performance report](PARALLEL_PERFORMANCE.md) covers 1,296 matched
serial/parallel cases after the accepted Weak-transfer and label-table
optimizations and removal of the rejected cache.'''
new = '''The current [performance report](FINAL_PERFORMANCE.md) covers 1,296 matched
serial/parallel cases on core `3c3751e` and the complete 0001–0022 integration,
including the accepted PCS and FRI inspector-access optimizations.'''
assert old in text
text = text.replace(old, new)
text = text.replace('The helper restores `uni-stark/PARALLEL_PERFORMANCE.md` and the archived dataset\nunder `uni-stark/measurements/fs-parallel-scaling-2026-12-06/`',
                    'The helper restores `uni-stark/FINAL_PERFORMANCE.md` and the archived dataset\nunder `uni-stark/measurements/fs-final-performance-2026-12-09/`')
text = text.replace('[dataset README](measurements/fs-parallel-scaling-2026-12-06/README.md)',
                    '[dataset README](measurements/fs-final-performance-2026-12-09/README.md)')
text = text.replace('[2026-12-06 coverage report](../../coverage/2026-12-06/README.md).',
                    '[2026-12-09 coverage report](../../coverage/2026-12-09/README.md).')
stage(name, text)

name = 'integrations/plonky3/prepare.py'
text = (R / name).read_text()
assert text.count("'PARALLEL_PERFORMANCE.md', 'PCS_INSPECTOR_ACCESS.md'") == 1
text = text.replace("'PARALLEL_PERFORMANCE.md', 'PCS_INSPECTOR_ACCESS.md'",
                    "'PARALLEL_PERFORMANCE.md', 'FINAL_PERFORMANCE.md', 'PCS_INSPECTOR_ACCESS.md'")
stage(name, text)

name = 'REQUIREMENTS_MATRIX.md'
text = (R / name).read_text()
old = '| [Широкая матрица времени/памяти](integrations/plonky3/PARALLEL_PERFORMANCE.md) | Native/Full/Disabled, prove/verify, три поля, serial/parallel, размеры трассы и параметры FRI | Это снимок после 0019, до оптимизаций 0020/0021; вся матрица не переизмерена на текущем коммите |'
new = '| [Историческая матрица времени/памяти](integrations/plonky3/PARALLEL_PERFORMANCE.md) | Native/Full/Disabled, prove/verify, три поля, serial/parallel, размеры трассы и параметры FRI | Снимок после 0019 сохранён отдельно; он не смешивается с текущими наблюдениями |\n| [Итоговая матрица времени/памяти](integrations/plonky3/FINAL_PERFORMANCE.md) | Core `3c3751e`, патчи 0001–0022: 1296 комбинаций, 38 880 замеров времени и 3888 замеров heap; Native/Full/Disabled, prove/verify, serial/parallel, три поля и четыре серии параметров | Одна ревизия с оптимизациями 0020/0021. Измерены Fibonacci и одностолбцовый current-row preprocessing. Heap — запрошенная Rust-память, не RSS; результаты разных дат не доказывают эффект отдельной оптимизации |'
assert text.count(old) == 1
text = text.replace(old, new)
old = 'полного нового verify/heap-среза всех конфигураций после 0021 нет'
new = 'полный текущий срез prove/verify/heap приведён в отдельной итоговой матрице выше'
assert old in text
text = text.replace(old, new)
old = '- [ ] Для итогового сравнения эффективности явно разделить широкий исторический срез и измерения последних оптимизаций; если требуется единая таблица на одной ревизии, получить недостающие данные на этой ревизии'
new = '- [x] Обновить полную матрицу Native/Full/Disabled prove/verify и heap на одной ревизии после 0020/0021, включая serial/parallel; представить [итоговые таблицы](integrations/plonky3/FINAL_PERFORMANCE.md) отдельно от исторических срезов и экспериментов оптимизации'
assert old in text
text = text.replace(old, new)
text = text.replace('остаются необходимые уточнения описания и согласование представления измерений.',
                    'остаётся отразить уточнения описания и итоговые измерения в тексте третьего этапа.')
stage(name, text)

name = 'TESTING.md'
text = (R / name).read_text()
text += '''

## Final performance matrix after PCS/FRI optimizations (2026-12-09)

The [final performance report](integrations/plonky3/FINAL_PERFORMANCE.md) and
[dataset](integrations/plonky3/measurements/fs-final-performance-2026-12-09/README.md)
refresh the complete 1,296-case matrix on core `3c3751e` and Plonky3 patches
0001–0022. Native, Full and Disabled cover prove/verify, serial and four-worker
parallel execution, three fields, Fibonacci and one-column current-row
preprocessing. Four sweeps vary trace size, FRI arity, blowup, final length and queries.

The 7,776 accepted processes retain 38,880 timing samples and 3,888 heap samples.
Independent validation reconstructs samples from process output, recomputes
statistics, checks identical source manifests and verifies 108 workload-specific
proof fingerprints across modes, phases, probes and backends. Timing and heap use
separate release executables, with worker initialization and phase warmup outside
the measured windows. Heap is requested live Rust memory, not RSS.

Fresh auxiliary checks include 12 collector tests, 10 allocator self-check runs
and 148 preliminary probe processes. They are separate from Rust suite totals and
accepted performance samples. Archive hashes and an unpacked-data revalidation
protect the saved evidence. Historical data and individual PCS/FRI before/after
experiments remain separate; date-to-date differences alone are not causal evidence.

No protocol arithmetic, checking rules, journal representation or Rust source was
changed for this refresh. `prepare.py` additionally installs the new report.
This measurement task does not refresh or add to LLVM coverage or Rust test totals.
'''
stage(name, text)
stage('integrations/plonky3/FINAL_PERFORMANCE.md', (W / 'FINAL_PERFORMANCE.md').read_text())
(W / 'documentation-edits.json').write_text(json.dumps(edits, indent=2) + '\n')
print(json.dumps({'files': list(edits), 'staging': str(OUT)}, indent=2))
