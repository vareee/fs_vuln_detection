#!/usr/bin/env bash
set -eu
root=$(pwd)
backend=$1
features=fs-inspection
case "$backend" in
    serial) export RAYON_NUM_THREADS=1 ;;
    parallel) export RAYON_NUM_THREADS=4; features=fs-inspection,parallel ;;
    *) exit 2 ;;
esac
export CARGO_TARGET_DIR="$root/target-regression-$backend"
export CARGO_BUILD_JOBS=4 RUSTFLAGS="-C target-cpu=native"
cd "$root/candidate/plonky3"
cargo test --offline --locked --target x86_64-unknown-linux-gnu -p p3-uni-stark --features "$features" --test fib_air --test preprocessed_next_row inspection_preserves -- --test-threads=1
