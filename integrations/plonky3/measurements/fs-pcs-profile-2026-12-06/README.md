# Full prove profiling snapshot

Collected locally on 2026-12-06; see ../../PCS_PROFILING.md for scope and interpretation

- allocation records and independent controls are at the top level
- cpu/ contains the complete 16-process dataset and exclusive/inclusive summaries
- raw CPU samples and process maps are retained; large resolved files use gzip
- source/binary hashes and exact build/run commands accompany each collection
- GNU gprofng smoke profiles failed; their logs are retained and are not CPU evidence
- cpu-smoke-sigprof is a failed launcher smoke, corrected in cpu-smoke-sigprof-corrected
- sampler self-check logs include the two intentional failure cases
- runtime sources and protocol checks were not changed

To re-run the CPU summary from the saved resolved data, decompress
cpu/cpu_resolved.jsonl.gz first, then run cpu_summary.py cpu
The input hash in cpu_bucket_validation.json refers to the uncompressed data
Re-symbolizing old PC addresses additionally requires the exact recorded binaries
