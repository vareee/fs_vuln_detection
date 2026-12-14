#!/usr/bin/env python3
"""audit fresh core execution, source hashes and LLVM export evidence without rerunning Rust"""
from pathlib import Path
import argparse
import gzip
import hashlib
import io
import json
import re
import shlex
import tarfile
from run_core import W, TARGETS, SKIPS, sha, sources, dump
ANSI = re.compile(r'\x1b\[[0-?]*[ -/]*[@-~]')
RESULT = re.compile(r'^test result: (\w+)\. (\d+) passed; (\d+) failed; (\d+) ignored; '
    r'(\d+) measured; (\d+) filtered out; finished in (.+)$')
KEYS = ('passed', 'failed', 'ignored', 'measured', 'filtered_out')


def require(condition, message):
    if not condition:
        raise ValueError(message)

def target_key(target):
    return (target['binary'], target['target'])

def canonical_test_name(name):
    # libtest annotates expected panics in runtime output but not in --list
    return name.removesuffix(' - should panic')

def parse_log(path, listing=False):
    targets, current = [], None
    for line in ANSI.sub('', path.read_text()).splitlines():
        header = re.fullmatch(r'\s*Running (.+?) \(([^()]+)\)', line)
        doc = re.fullmatch(r'\s*Doc-tests (.+)', line)
        if header or doc:
            require(current is None or 'result' in current, f'{path}: unfinished target')
            if header:
                title, executable = header.groups()
                current = {'target': title, 'executable': executable,
                    'binary': re.sub(r'-[0-9a-f]{12,}$', '', Path(executable).name)}
            else:
                current = {'target': 'Doc-tests ' + doc[1], 'binary': doc[1]}
            current['cases'] = []
            targets.append(current)
            continue
        if listing:
            case = re.fullmatch(r'(.+): (test|benchmark)', line)
            if case:
                require(current is not None and 'result' not in current, f'{path}: list case outside target')
                require(case[2] == 'test', f'{path}: unexpected benchmark')
                current['cases'].append({'name': case[1]})
            result = re.fullmatch(r'(\d+) tests?, (\d+) benchmarks?', line)
            if result:
                require(current is not None and 'result' not in current, f'{path}: unmatched list total')
                require(int(result[2]) == 0 and len(current['cases']) == int(result[1]), f'{path}: list count mismatch')
                current['result'] = {'listed': int(result[1])}
            continue
        count = re.fullmatch(r'running (\d+) tests?', line)
        if count:
            require(current is not None and 'declared' not in current, f'{path}: unmatched count')
            current['declared'] = int(count[1])
        case = re.fullmatch(r'test (.+?) \.\.\. (ok|FAILED|ignored)(?:,? .*)?', line)
        if case:
            require(current is not None and 'result' not in current, f'{path}: case outside target')
            current['cases'].append({'name': canonical_test_name(case[1]), 'status': case[2],
                'should_panic_annotation': case[1].endswith(' - should panic')})
        result = RESULT.fullmatch(line)
        if result:
            require(current is not None and 'result' not in current, f'{path}: unmatched result')
            current['result'] = dict(zip(KEYS, map(int, result.groups()[1:6])))
            current['result']['status'] = result[1]
            totals = current['result']
            require(result[1] == 'ok' and totals['failed'] == totals['measured'] == 0, f'{path}: unsuccessful tests')
            require(len(current['cases']) == current.get('declared') == sum(totals[key] for key in KEYS[:4]),
                f'{path}: summary/cases count mismatch')
            for status, key in [('ok', 'passed'), ('FAILED', 'failed'), ('ignored', 'ignored')]:
                require(sum(case['status'] == status for case in current['cases']) == totals[key],
                    f'{path}: summary/cases status mismatch')
        require(not line.startswith('Testing '), f'{path}: unexpected benchmark execution')
    require(targets and all('result' in target for target in targets), f'{path}: no complete targets')
    require(len({target_key(t) for t in targets}) == len(targets), f'{path}: duplicate target')
    for target in targets:
        names = [case['name'] for case in target['cases']]
        require(len(names) == len(set(names)), f'{path}: duplicate test name')
    return targets

def identities(targets, status=True):
    return sorted((*target_key(target), case['name'], *([case['status']] if status else []))
        for target in targets for case in target['cases'])

def counts(targets):
    return {**{key: sum(target['result'][key] for target in targets) for key in KEYS}, 'targets': len(targets)}

def normalized(name, root):
    path = Path(name)
    if path.is_absolute():
        try:
            return path.relative_to(root).as_posix()
        except ValueError:
            return path.as_posix()
    return path.as_posix()

def parse_lcov(raw, root):
    files, current = {}, None
    for line in raw.decode().splitlines():
        if line.startswith('SF:'):
            name = normalized(line[3:], root)
            require(current is None and name not in files, 'duplicate/nested LCOV file')
            current = {'DA': {}}
            files[name] = current
        elif line.startswith(('LF:', 'LH:')):
            require(current is not None and line[:2] not in current, 'invalid LCOV summary')
            current[line[:2]] = int(line[3:])
        elif line.startswith('DA:'):
            number, count, *_ = line[3:].split(',')
            number, count = int(number), int(count)
            require(current is not None and number > 0 and count >= 0 and number not in current['DA'], 'invalid LCOV line')
            current['DA'][number] = count
        elif line == 'end_of_record':
            require(current is not None and 0 <= current.get('LH', -1) <= current.get('LF', -1), 'invalid LCOV totals')
            current = None
    require(current is None, 'incomplete LCOV record')
    return files

def verbose_export(path):
    candidates = []
    for line in ANSI.sub('', path.read_text()).splitlines():
        # parse the actual llvm invocation, not the cargo wrapper command
        if 'llvm-cov' not in line or 'export' not in line:
            continue
        text = line.strip()
        if '`' in text:
            text = text.split('`', 1)[1].rsplit('`', 1)[0]
        elif text.startswith('Running '):
            text = text[len('Running '):]
        try:
            tokens = shlex.split(text)
        except ValueError:
            continue
        start = next((i for i, token in enumerate(tokens) if Path(token).name in ('llvm-cov', 'llvm-cov.exe')), None)
        if start is None or tokens[start + 1:start + 2] != ['export']:
            continue
        argv = tokens[start:]
        objects, profile, skip = [], None, False
        for i, token in enumerate(argv[2:], 2):
            if skip:
                skip = False
                continue
            if token in ('-object', '--object', '-instr-profile', '--instr-profile'):
                require(i + 1 < len(argv), f'{path}: incomplete LLVM argument')
                if 'object' in token:
                    objects.append(argv[i + 1])
                else:
                    profile = argv[i + 1]
                skip = True
            elif token.startswith(('-object=', '--object=')):
                objects.append(token.split('=', 1)[1])
            elif token.startswith(('-instr-profile=', '--instr-profile=')):
                profile = token.split('=', 1)[1]
            elif i == 2 and not token.startswith('-'):
                objects.append(token)
        require(objects and profile, f'{path}: missing LLVM objects/profile')
        resolved = [str(Path(name).resolve()) for name in objects]
        require(len(resolved) == len(set(resolved)), f'{path}: duplicate LLVM objects')
        candidates.append({'argv': argv, 'objects': sorted(resolved), 'profile': str(Path(profile).resolve())})
    require(len(candidates) == 1, f'{path}: expected one actual llvm-cov export command, found {len(candidates)}')
    return candidates[0]

def verbose_merge(path):
    commands = []
    for line in ANSI.sub('', path.read_text()).splitlines():
        if 'llvm-profdata' not in line or 'merge' not in line:
            continue
        text = line.strip()
        if '`' in text:
            text = text.split('`', 1)[1].rsplit('`', 1)[0]
        elif text.startswith('Running '):
            text = text[len('Running '):]
        tokens = shlex.split(text)
        start = next((i for i, token in enumerate(tokens) if Path(token).name in ('llvm-profdata', 'llvm-profdata.exe')), None)
        if start is not None and tokens[start + 1:start + 2] == ['merge']:
            argv = tokens[start:]
            require('-f' in argv and '-o' in argv, 'unrecognized profile merge input/output syntax')
            commands.append({'argv': argv, 'input_list': argv[argv.index('-f') + 1], 'output': argv[argv.index('-o') + 1]})
    require(len(commands) == 1, f'{path}: expected one actual llvm-profdata merge')
    return commands[0]

def load(p):
    return json.loads(p.read_text())

def file_record(p):
    return {'sha256':sha(p),'bytes':p.stat().st_size}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-root',type=Path,default=W.parent/'sources/nir')
    args=parser.parse_args()
    root=args.source_root.resolve()
    before=load(W/'source-before.json')
    require(sources(root)==before,'sources differ from runner initial snapshot')
    inventories={}
    envs={}
    binary_records={}
    for phase in ('regression','coverage'):
        out=W/phase
        env=load(out/'environment.json')
        envs[phase]=env
        require(env.get('finished_utc') and env['source_files_unchanged'] and env['executables_unchanged_after_runtime'], 'incomplete phase')
        require(all(s['exit_code']==0 for s in env['steps'] if s['name']!='clippy'),'failed required step')
        require(load(out/'source_sha256.json')==load(out/'source-after.json')==before,'source snapshot mismatch')
        selection=load(out/'selection.json')
        require(selection['integration_targets']==TARGETS and selection['excluded_library_prefixes']==SKIPS and selection['declared_before_execution'],'selection changed')
        runtime=parse_log(out/'run.log')
        for entry in runtime:
            entry.update(package='fs_vuln_detection', package_or_binary=entry['binary'], log='run.log', kind='runtime', test_cases=entry['cases'])
        require(len(runtime)==len(TARGETS)+1,'unexpected runtime target count')
        require({t['binary'] for t in runtime}==set(TARGETS)|{'fs_vuln_detection'},'unexpected runtime target identities')
        for t in runtime:
            require(not any(c['name'].startswith(tuple(SKIPS)) for c in t['cases']),'excluded demonstration executed')
        inventories[phase]=runtime
        dump(out/'test-targets.json',{'totals':counts(runtime),'targets':runtime})
        binaries=load(out/'binary_manifest.json')['executables']
        require(set(binaries)=={t['executable'] for t in runtime},'binary manifest differs from runtime')
        for p,rec in binaries.items():
            require(file_record(Path(p))=={k:rec[k] for k in ('sha256','bytes')},'binary changed: '+p)
        binary_records[phase]=binaries
    listed=parse_log(W/'regression/list.log',listing=True)
    require(identities(listed,False)==identities(inventories['regression'],False),'--list vs runtime names differ')
    require(identities(inventories['regression'])==identities(inventories['coverage']),'ordinary and LLVM names/statuses differ')
    dump(W/'regression/listed-tests.json',{'targets':listed})
    docs=parse_log(W/'regression/doctest.log')
    require(all(c['name'].endswith(' - compile fail') for t in docs for c in t['cases']),'unexpected doctest kind')
    dump(W/'regression/doctest-targets.json',{'totals':counts(docs),'targets':docs})
    out=W/'coverage'
    target=Path(envs['coverage']['target'])
    profiles=load(out/'raw_profile_sha256.json')
    require(profiles=={p.relative_to(target).as_posix():sha(p) for p in target.rglob('*.profraw')},'raw profile mismatch')
    require(envs['coverage']['raw_profiles_unchanged_during_exports'] and envs['coverage']['raw_profiles_count']==len(profiles),'profiles not preserved during exports')
    commands={fmt:verbose_export(out/('export-'+fmt+'.log')) for fmt in ('json','lcov')}
    merges={fmt:verbose_merge(out/('export-'+fmt+'.log')) for fmt in ('json','lcov')}
    require(commands['json']['objects']==commands['lcov']['objects'],'JSON/LCOV object sets differ')
    require(commands['json']['profile']==commands['lcov']['profile'],'JSON/LCOV merged profile differs')
    for fmt,merge in merges.items():
        require(str(Path(merge['output']).resolve())==commands[fmt]['profile'],'export uses another merged profile')
        inputs=[str(Path(s.strip()).resolve()) for s in Path(merge['input_list']).read_text().splitlines() if s.strip()]
        require(len(inputs)==len(set(inputs)) and set(inputs)=={str((target/n).resolve()) for n in profiles},'merge inputs differ from raw manifest')
        merge['input_list_sha256']=sha(Path(merge['input_list']))
        require(not re.search(r'(?im)^\s*(warning|error):.*(profile|mismatch|malformed|out.of.date|hash)',(out/('export-'+fmt+'.log')).read_text()),'profile warning requires review')
    objects=commands['json']['objects']
    require(set(binary_records['coverage'])<=set(objects),'runtime binary absent from LLVM objects')
    require(all(Path(p).is_relative_to(target) for p in objects),'object from another target')
    llvm={'objects':{p:file_record(Path(p)) for p in objects},'merged_profile':file_record(Path(commands['json']['profile'])),
        'merged_profile_path':commands['json']['profile'],'export_commands':commands,'merge_commands':merges,
        'mapping_only_objects':sorted(set(objects)-set(binary_records['coverage']))}
    dump(out/'llvm-inputs.json',llvm)
    raw=load(out/'coverage.json')
    require(len(raw['data'])==1,'unexpected LLVM dataset count')
    rows=raw['data'][0]['files']
    files={normalized(row['filename'],root):row['summary'] for row in rows}
    require(len(files)==len(rows),'duplicate LLVM source')
    lcov=parse_lcov((out/'coverage.lcov').read_bytes(),root)
    require(set(lcov)<=set(files),'extra LCOV source')
    for name,stats in files.items():
        for metric in ('lines','functions','instantiations','regions'):
            require(0<=stats[metric]['covered']<=stats[metric]['count'],'invalid LLVM metric')
        line=stats['lines']
        require(not line['count'] or name in lcov,'JSON source missing in LCOV')
        if name in lcov:
            require((lcov[name]['LF'],lcov[name]['LH'])==(line['count'],line['covered']),'JSON/LCOV lines differ: '+name)
        require(stats['branches']['count']==stats.get('mcdc',{}).get('count',0)==0,'unexpected branch coverage')
    for name in ('main.rs','weak_shnorr.rs','weak_bulletproofs.rs'):
        require(name not in files or files[name]['lines']['covered']==0,'excluded demonstration covered')
    selected={name:files[name] for name in ('transcript.rs','transcript_backend.rs')}
    require(all(before.get(name) and stats['lines']['count'] for name,stats in selected.items()),'required production mapping missing')
    total={}
    for metric in ('lines','functions','regions','instantiations'):
        count=sum(stats[metric]['count'] for stats in selected.values())
        covered=sum(stats[metric]['covered'] for stats in selected.values())
        total[metric]={'count':count,'covered':covered,'percent':100*covered/count if count else None}
    summary={'ordinary':counts(inventories['regression']),'instrumented':counts(inventories['coverage']),
        'doctests':counts(docs),'clippy_exit_code':next(s['exit_code'] for s in envs['regression']['steps'] if s['name']=='clippy'),
        'source_files':len(before),'source_files_unchanged':True,'list_runtime_names_equal':True,
        'ordinary_instrumented_identities_statuses_equal':True,'JSON_LCOV_line_totals_equal':True,
        'executed_binaries':len(binary_records['coverage']),'llvm_objects':len(objects),'mapping_only_objects':len(llvm['mapping_only_objects']),
        'raw_profiles':len(profiles),'files':selected,'mechanism_backend_total':total,
        'coverage_scope':'mapped source incl. inline unit tests; excludes standalone tests by cargo-llvm-cov default; not production-only coverage',
        'limits':['no branch or MC/DC coverage','doctests and Clippy are separate ordinary checks','no timing or memory benchmark','no new protocol fault scenarios','not an audit of every protocol path'],
        'all_source_metrics':files}
    dump(W/'summary.json',summary)
    lines=['# Ядро: регресс и LLVM после Plonky3 0030','',
        'Выполнена заранее объявленная выборка: библиотечные проверки инспектора и 12 интеграционных целей; `weak_shnorr` и `weak_bulletproofs` исключены. Исходники и lockfile не менялись. Все сборки использовали отдельные свежие target, `--offline --locked`, `CARGO_BUILD_JOBS=2`.','',
        f"Обычный прогон: **{summary['ordinary']['passed']} passed**, {summary['ordinary']['failed']} failed, {summary['ordinary']['ignored']} ignored, {summary['ordinary']['filtered_out']} filtered, {summary['ordinary']['targets']} целей. LLVM: **{summary['instrumented']['passed']} passed**, {summary['instrumented']['failed']} failed. Имена, цели и статусы совпали с обычным прогоном; обычный прогон совпал с `--list`. Это повторные выполнения одной выборки, а не сумма уникальных тестов.",'',
        f"Отдельно: {summary['doctests']['passed']} compile-fail doctest; Clippy `--lib --tests -- -D warnings`, exit {summary['clippy_exit_code']}. Они не прибавлены к runtime и LLVM-покрытию.",'',
        '| Файл | Строки | Функции | Регионы | Инстанцирования |','| --- | --- | --- | --- | --- |']
    for name,stats in [*selected.items(),('Итого механизм + backend',total)]:
        cols=[f"{stats[m]['covered']}/{stats[m]['count']} ({stats[m]['percent']:.2f}%)" for m in ('lines','functions','regions','instantiations')]
        lines.append('| '+name+' | '+' | '.join(cols)+' |')
    lines += ['',f"Проверены {len(before)} SHA-256 исходных Rust-файлов/манифестов, {len(binary_records['regression'])} обычных и {len(binary_records['coverage'])} instrumented test binary, {len(profiles)} raw-профилей. JSON и LCOV используют одинаковые {len(objects)} LLVM objects и merged profile; {len(llvm['mapping_only_objects'])} objects не имеют отдельного runtime-запуска и не выдаются за выполненные тесты. LF/LH LCOV совпали с JSON. Профили и binary не изменились при экспорте.",
        '', 'Метрики включают встроенные unit-тесты; это не выделенное production-only покрытие. Ветви и MC/DC не измерялись. Полные списки: `regression/test-targets.json`, `coverage/test-targets.json`; команды, версии и среда: `environment.json` каждой фазы. Выполнение строк не доказывает криптографическую корректность; охват классов V0–V6 этим прогоном не переоценивается.',
        '', 'Пакет содержит JSON/LCOV в gzip, журналы, manifests и отдельный архив raw/merged профилей, без target-бинарей. Бинарные SHA зафиксированы, но повторный экспорт LLVM требует сохранившихся соответствующих instrumented objects или воспроизводимой сборки. Для нового запуска перенести `run_core.py` и `audit_core.py` в пустой каталог и указать `--source-root`; сначала `regression`, затем `coverage`, затем аудит. Новые результаты не писать поверх этого среза.']
    (W/'README.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps({k:v for k,v in summary.items() if k not in ('files','all_source_metrics','mechanism_backend_total')},ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
