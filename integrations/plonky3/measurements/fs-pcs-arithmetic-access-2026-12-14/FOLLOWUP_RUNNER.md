# Ограниченный follow-up для Native controls

Отдельный эксперимент после основной матрицы 0030. Основной runner, его raw и результаты сохраняются. Результаты follow-up анализируются отдельно и не объединяются с основной матрицей

Зафиксированы четыре case BabyBear, n=16 384, бинарная FRI, log_blowup=2, log_final_poly_len=0, num_queries=16:

- Native, serial, Fibonacci
- Native, serial, preprocessing
- Native, parallel, Fibonacci
- Full, serial, preprocessing

Каждый case получает восемь соседних пар baseline/candidate: четыре AB и четыре BA. В процессе 16 измеряемых итераций и три warmups. Всего 64 новых процесса, 1 024 timing rows; heap не измеряется. Порядок cases перемешан детерминированно, границы эксперимента не расширяются по результатам

Используются прежние frozen binaries. Helper основного runner читается без изменения и проверяется по SHA256 `92b4cabe715b9aac6bd8cb292c0b610f9a5ab73952c96d17226ef74f86395914`. Снимки исходников, binary hashes и build evidence сверяются с основной матрицей. Time window — prove; существующий probe сравнивает каждый proof с Native reference побайтово и запускает verify вне окна времени

```bash
cd /home/vare/Documents/ChatGPT/Fiat-Shamir/pcs-borrowed-inspector-0030-2026-12-14
PYTHONDONTWRITEBYTECODE=1 python3 scripts/followup_native_controls.py plan --main-dataset measurements --output followup-measurements
PYTHONDONTWRITEBYTECODE=1 python3 scripts/followup_native_controls.py collect --output followup-measurements
PYTHONDONTWRITEBYTECODE=1 python3 scripts/followup_native_controls.py analyze --dataset followup-measurements --output followup-analysis
```

`plan` не запускает процессы, требует новую выходную директорию, сохраняет configuration, sources, schedule, полный commands.json и контрольные суммы. `collect` стартует последовательные benchmark-процессы; для ограниченного блока поддерживается `--max-pairs`. Повторный запуск продолжает набор. Незавершённая пара повторяется целиком; старые попытки сохраняются. Существующие raw-файлы не перезаписываются. Если последняя пара сохранена, а complete.json отсутствует, он восстанавливается после повторной валидации

Проверяются параметры каждой строки, release/backend/threads, packing/AVX между вариантами, размер и Keccak256 proof между вариантами, режимами и backend, source/binary identity до и после блока. Используется тот же lock, что у основного collector. В stdout записывается прогресс; команды, времена старта/завершения и raw hashes сохраняются в attempts

`analyze` создаёт новую директорию с summary.json, REPORT.md и input_sha256.json. Для каждой из восьми пар вычисляются разность и отношение процессных медиан; отдельно сохраняются AB/BA, CV и все исходные парные значения. 16 итераций одного процесса не считаются независимыми экспериментами. Follow-up выбран после наблюдения основной матрицы: это явно указано в metadata и отчёте
