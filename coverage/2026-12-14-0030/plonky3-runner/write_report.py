#!/usr/bin/env python3
"""write the scoped validation report from audited data"""
from pathlib import Path
import audit_helpers_0029 as audit
W=Path(__file__).resolve().parent
summary=audit.load(W/'validation-summary.json')
audit.require(summary['valid'],'incomplete audit')
lines=['# регресс и LLVM-покрытие Plonky3 после 0030','',
       'дата: 2026-12-14, Europe/Moscow; источники — подготовленный локальный snapshot патчей 0001–0030, исходники протокола и правила проверок не изменялись в ходе валидации','',
       '| режим | обычный прогон | LLVM | runtime targets | failed / ignored |',
       '| --- | ---: | ---: | ---: | ---: |']
for mode in ['serial','parallel']:
    a=summary['scopes']['regression/plonky3-'+mode]['runtime']
    b=summary['scopes']['coverage/plonky3-'+mode]['runtime']
    lines.append(f"| {mode} | {a['passed']} | {b['passed']} | {a['targets']} | {a['failed']} / {a['ignored']} |")
lines+=['', 'имена `(binary, target, имя)` и статусы совпали во всех четырёх прогонах; serial/parallel и ordinary/LLVM не складываются в число уникальных тестов', '',
        '## объявленный охват','',
        'пять библиотек `p3-challenger`, `p3-commit`, `p3-dft`, `p3-fri`, `p3-uni-stark` и 13 integration targets; точные фильтры и имена объявлены до выполнения, обычный состав подтверждён `--list`; к ранее выбранным 450 именам добавлены три новых PCS context регрессии из 0030', '',
        'выполнены корректные prove/verify Native/Full/Disabled на BabyBear, Goldilocks и KoalaBear, разные параметры FRI, preprocessing нескольких столбцов и следующей строки, дополнительные трассы высоты 4096 (`FS_INSPECTION_LARGE_CASE=1`); libtest один поток, Rayon 1/4 для serial/parallel', '',
        'существующие защитные отрицательные проверки подтверждают отказы при пропуске независимо объявленного входа, неверном происхождении операнда и потере контекста; ошибка инспектора различается с последующим нативным отказом verifier; эти исполнения не означают обнаружение уязвимости исходного Plonky3', '',
        'исключены native forged-schedule, unchecked hiding generators, ignored генераторы fixtures и остальные невыбранные upstream targets; `excluded-case-identities.json` содержит 91 неисполненное имя внутри 18 собранных целей; прочие цели workspace не объявляются проверенными', '',
        '## вычисления и воспроизводимость','',
        f"{summary['proof_count']} proof и {summary['commitment_count']} preprocessing commitment совпали по SHA-256 между четырьмя новыми прогонами и с полной картой baseline 0029; перечень имён проверен целиком", '',
        'для каждого прогона сохранены исходные SHA, команды и окружение, точные inventories с package/target/name/status и raw log, SHA бинарников; для LLVM дополнительно сохранены JSON/LCOV exports, raw-profile SHA и actual LLVM export/merge arguments, набор objects и merged-profile SHA', '',
        'каждый LLVM export связан с отдельным свежим target; профили режимов не смешивались; JSON/LCOV построчные LF/LH и состав исходных отображений сверены, все исполненные instrumented binaries входят в actual object set', '',
        'отдельные обычные `cargo check` выбранных пакетов без feature интеграции прошли; doctests, Clippy, benchmark и остальные пакеты не включены в этот счётчик Plonky3', '',
        '## LLVM-покрытие выбранных групп','',
        '| режим | группа | строки | функции | регионы | инстанцирования |',
        '| --- | --- | --- | --- | --- | --- |']
for mode in ['serial','parallel']:
    groups=summary['scopes']['coverage/plonky3-'+mode]['coverage_groups']
    for key,label in [('legacy_selected','selected'),('supplemental','supplemental'),('interfaces','interfaces')]:
        g=groups[key]
        cells=[f"{g[m]['covered']}/{g[m]['count']} ({g[m]['percent']:.2f}%)" for m in ['lines','functions','regions','instantiations']]
        lines.append('| '+ ' | '.join([mode,label,*cells])+' |')
lines+=['', 'это покрытие файлов с production-кодом, нативной реализацией и inline unit-тестами; это не production-only или inspection-only метрика; standalone tests исключены стандартным LLVM ignore pattern и подтверждаются runtime журналами отдельно', '',
        '`fri/src/lib.rs` без mapping остаётся N/A и не добавляет знаменатель; после 0030 изменились исходники и знаменатели, поэтому эти проценты нельзя трактовать как чистый эффект добавления тестов к срезу 0029; branch/MC/DC не измерялись', '',
        'первоначальные вызовы LLVM завершились до компиляции из-за несовместимых флагов `--no-report --no-clean`; обе попытки и их metadata сохранены отдельно в `plonky3-runner/attempts/coverage-cli-conflict`; принятый LLVM прогон использовал новый runner и свежие targets без старых профилей; обычные результаты не повторялись и не переписывались', '',
        '## границы вывода','',
        'это завершённый объявленный набор, не весь workspace и не доказательство универсальной криптографической корректности; STIR, все AIR, Circle/Hiding inspection и все производственные конфигурации не входят в подтверждённый inspected-охват; нативные compatibility проверки таких конфигураций не расширяют поддержку инспектора', '',
        'реестр V0–V6 требует отдельного семантического сопоставления требований и точных тестов; ни число успешно исполненных тестов, ни процент LLVM-покрытия автоматически не обновляют показатель обнаружения семи классов', '']
(W/'PLONKY3_VALIDATION.md').write_text('\n'.join(lines))
print('report written')
