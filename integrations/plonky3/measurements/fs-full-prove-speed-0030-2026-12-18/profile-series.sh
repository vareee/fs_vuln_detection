#!/bin/bash
set -eu
cd "$(dirname "$0")"
for name in original compact optimized; do
 case "$name" in
  original) exe=../pcs-borrowed-inspector-0030-2026-12-14/builds/candidate/serial/inspection_time ;;
  compact) exe=../compact-value-origin-0030-2026-12-17/builds/candidate/serial/inspection_time ;;
  optimized) exe=builds/candidate/serial/inspection_time ;;
 esac
 python3 -B profiling/profile.py --out "profiles/$name" --binary "$exe" --iterations 12 --periods-us 7103 9031 11003 > "profile-$name.log" 2>&1
 head -3 "profile-$name.log"
done
python3 -B profiling/refine.py profiles/original profiles/compact profiles/optimized
