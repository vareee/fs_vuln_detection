# Подготовка отдельного реестра 0030

Validator schema 3 связан с новыми execution artifacts 0030: 12 уникальных тестов, 40 подтверждений, шесть физических inventories. Итог и его границы приведены в README.md и verification.json. Исторический requirements/2026-12-14 не меняется

Сохраняются поля schema 2: metric, denominator_ids, rule, not_claimed, source_report, sources, evidence_sha256, local_evidence_sha256, tests, classes, scopes. Изменения schema 3:

- ровно шесть физических scopes: core_ordinary, core_llvm, plonky3_ordinary_serial, plonky3_ordinary_parallel, plonky3_llvm_serial, plonky3_llvm_parallel
- T01–T04 требуют core ordinary/LLVM; T05–T12 требуют product ordinary/LLVM × serial/parallel
- старые negative scopes не дублируют новый общий ordinary inventory, который уже содержит контролируемую диагностику
- target каждой confirmation совпадает с canonical_target теста; legacy alias fib больше не нужен
- каждый scope ссылается на отдельный физический inventory, одна физическая success-строка raw-log не может засчитываться вторым исполнением
- результат дополнительно сообщает physical_success_captures, physical_inventory_scopes и scope_ready_is_not_all_plonky3_support

Семантические условия, T01–T12, V0–V6, положительная связь T05→T06, обязательный source/hash/oracle review сохранены. false у class/test review flag уменьшает покрытый набор; числитель не задан константой

## Переносимые пути

Все ключи evidence_sha256 и ссылки scopes/confirmations хранятся относительно корня репозитория механизма. Ожидаемые директории:

```text
coverage/2026-12-14-0030/regression/core/
coverage/2026-12-14-0030/regression/plonky3-serial/
coverage/2026-12-14-0030/regression/plonky3-parallel/
coverage/2026-12-14-0030/core/
coverage/2026-12-14-0030/plonky3-serial/
coverage/2026-12-14-0030/plonky3-parallel/
```

Для раздельного staging поддерживается `--evidence-root /path/to/staged`; по умолчанию evidence root совпадает с `--core`. Исходники при этом читаются только из переданных `--core`/`--plonky3`. Это не требует копирования Rust-исходников в staging

source maps хранят только relative paths внутри core/product. Новый реестр и review-файлы находятся в requirements/2026-12-14-0030; local_evidence_sha256 разрешается относительно расположения manifest. `--core` и `--plonky3` выбирают доступные checkout, включая staging. Абсолютные и `..` lookup paths отвергаются, как и выход через symlink за разрешённый root

Raw команды/журналы могут сохранять исторические абсолютные cwd/build paths как provenance. Они не должны использоваться как пути открытия evidence новым validator. Source-report citation можно хранить как библиографическое название и PDF SHA256, без необходимости открытия старого absolute пути

## Ожидаемый inventory

Поддержаны `targets[].test_cases[]`, `targets[].cases[]` и те же формы внутри `runtime`; targets содержат target, package_or_binary, log и test_cases[name,status]. log — относительно директории inventory. Совокупные totals сохраняются фактическими; counts 274/450/453 не подставляются заранее

Для каждого source_checks требуется manifest пути в evidence_sha256, manifest_group (null либо точный ключ группы), files и полное совпадение source map со sources реестра. Для product-сборки проверяются и core, и product. Для текущей серии ожидаются неизменные размеры source sets 31 и 1036; любые изменения этого среза требуют явного пересмотра, а не молчаливого разрешения

## После привязки новых артефактов

```bash
PYTHONDONTWRITEBYTECODE=1 python3 requirements/2026-12-14-0030/verify.py --core /path/to/nir --plonky3 /path/to/plonky3 --output /tmp/verification-0030.json
PYTHONDONTWRITEBYTECODE=1 python3 requirements/2026-12-14-0030/verifier_self_checks.py --core /path/to/nir --plonky3 /path/to/plonky3 --output /tmp/verifier-checks-0030.json
```

Подтверждены 12 уникальных тестов и 40 выполнений; covered_count вычисляется из проверенных свидетельств и ручных review flags. Self-checks проверяют манипуляции только в памяти, не меняют исходные evidence и не запускают Rust. В дополнение к прежним guards добавлены duplicate physical inventory/capture, absolute и traversal evidence paths, отсутствующий source/log, повторная success-строка, неверные count/schema. Итоговый запуск прошёл: 28/28 guards, с неизменностью исходного manifest и повторной валидацией исходных source/evidence
