# runner и исходные evidence

`run.py` зафиксирован для успешных ordinary scopes; `run_coverage.py` — отдельная версия с корректной последовательностью `--no-report` / `--no-clean`; SHA каждого runner записан в environment соответствующего scope

`audit_helpers_0029.py` — сохранённая копия парсеров и проверки LLVM evidence; её старые orchestration/selection функции не вызываются; текущий состав задают `plonky3-selection.json` и `declared-case-identities.json`

`validate.py` повторно проверяет raw logs, source manifests, case identities, бинарники, raw profiles, actual LLVM merge/export arguments, JSON/LCOV и артефакты proof/commitment; `stage.py` переносит завершённые результаты в общий пакет и проверяет сжатые exports побайтно

scripts здесь архивируют фактически выполненную процедуру и первоначальную структуру workspace; абсолютные source/target paths в metadata — сведения о выполнении; package-relative адреса evidence перечислены в `../plonky3-package-index.json`

`attempts/coverage-cli-conflict` содержит две неуспешные проверки CLI до компиляции; эти попытки не входят в итоговые tests/coverage и не смешиваются с принятыми профилями
