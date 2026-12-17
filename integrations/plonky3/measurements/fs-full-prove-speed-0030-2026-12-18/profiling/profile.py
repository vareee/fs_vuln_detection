"""sample the unmodified serial inspection_time executable in Full prove"""

import argparse
from bisect import bisect_right
from collections import Counter, defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
BASE = HERE.parents[1] / "compact-value-origin-0030-2026-12-17/builds/candidate/serial/inspection_time"
EXPECTED = {
    12: (35464, "e7312e8b904265a4ca9c41e0d1da18ff996c4e6a3bb817fa402ad2c092dcdf11"),
    14: (43223, "5f4143e7c2723266928f9e62cccfaf30c8267c2dd50be7eee9eb60a5f3a5c451")
}


def require(value, context):
    if not value:
        raise RuntimeError(str(context))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, obj):
    path.write_text(json.dumps(obj, indent=2, sort_keys=True) + "\n")


def shell(command):
    return subprocess.check_output(command, text=True)


def table(binary):
    rows = defaultdict(set)
    for line in shell(["nm", "-n", "-S", "-C", str(binary)]).splitlines():
        fields = line.split(None, 3)
        if len(fields) == 4 and fields[2] in ("t", "T", "w", "W"):
            start, length = int(fields[0], 16), int(fields[1], 16)
            if length:
                rows[start].add((length, fields[3]))
    require(any("OriginJournal" in name for group in rows.values() for _, name in group),
            "missing the expected Rust symbol table")
    return sorted(rows), rows


def bucket(name):
    prefix = "fs_vuln_detection::transcript::"
    if "drop_in_place<" in name or ">::drop_slow" in name:
        if prefix not in name:
            return "drop_other_or_generic"
        if "MutexGuard<" in name:
            return "drop_guard"
        if any(part in name for part in ("::OriginJournal", "::ValueOrigin", "::OriginOperation",
                                         "::RoundSummary", "::SubmittedRounds")):
            return "drop_journal"
        if "::TaggedValue" in name:
            return "drop_tagged_container"
        return "drop_inspection_other"
    if name.startswith(prefix):
        key = name[len(prefix):]
        if key.startswith(("OriginJournal::check_interaction", "OriginJournal::suspicious_interaction",
                           "RoundSummary::different_inputs")):
            return "check_direct"
        if key.startswith("OriginJournal::add_chunk"):
            return "grow_chunk"
        if key.startswith("OriginJournal::push"):
            return "push_direct"
        if key.startswith(("ValueOrigin::from_operation", "RoundSummary::", "SubmittedRounds::")):
            return "summary_and_inlined_work"
        if "::record_origin" in key or "::record_input" in key:
            return "record_mixed"
        return "inspector_other"
    if name.startswith("p3_challenger::fs::inspection::"):
        return "integration"
    return "other_executable"


def identify(pc, symbols):
    if not pc:
        return "outside_executable", 0, 0, []
    starts, groups = symbols
    i = bisect_right(starts, pc) - 1
    if i < 0:
        return "unknown", 0, 0, []
    start = starts[i]
    found = [(size, name) for size, name in groups[start] if pc < start + size]
    if not found:
        return "unknown", 0, 0, []
    names = sorted({name for _, name in found})
    classes = {bucket(name) for name in names}
    return (next(iter(classes)) if len(classes) == 1 else "aliased_symbols",
            start, max(size for size, _ in found), names)


def load_process(folder, index, height, iterations, symbols):
    output = [json.loads(line) for line in (folder / f"{index}.jsonl").read_text().splitlines()]
    require(len(output) == iterations, "unexpected iteration count")
    clocks, samples = [], []
    for line in (folder / f"{index}.raw").read_text().splitlines():
        kind, *fields = line.split()
        if kind == "clock":
            require(int(fields[0]) == len(clocks), "noncontiguous clock output")
            clocks.append((int(fields[1]), int(fields[2]), int(fields[3], 16)))
        else:
            require(kind == "sample" and len(fields) == 3, "invalid sample output")
            samples.append((int(fields[0]), int(fields[1]), int(fields[2], 16)))
    # timestamps must reproduce every measured interval exactly, including its boundaries
    require(len(clocks) >= 2 * iterations, "insufficient clock calls to recover prove windows")
    times = defaultdict(list)
    for i, (wall, _, _) in enumerate(clocks):
        times[wall].append(i)
    windows, hits = [], Counter()
    prev = -1
    for number, row in enumerate(output):
        require((row["metric"], row["mode"], row["phase"], row["field"], row["scenario"],
                 row["log_height"], row["max_arity"], row["log_blowup"], row["num_queries"],
                 row["log_final_poly_len"], row["pow_bits"], row["seed"], row["iteration"],
                 row["warmup"], row["iterations"], row["rayon_threads"]) ==
                ("time", "full", "prove", "baby-bear", "fibonacci", height, 2, 2, 16,
                 0, 0, 1, number, 1, iterations, 1), row)
        require(not (row["compiled_parallel"] or row["parallel"] or row["debug_assertions"]), row)
        require((row["proof_bytes"], row["proof_keccak256"]) == EXPECTED[height], row)
        pairs = [(i, j) for i, (start, _, _) in enumerate(clocks)
                 for j in times.get(start + row["elapsed_ns"], ()) if prev < i < j]
        require(len(pairs) == 1, ("no unique pair for elapsed_ns", number, pairs))
        a, b = pairs[0]
        prev = b
        for boundary in (a, b):
            names = identify(clocks[boundary][2] - 1, symbols)[3]
            require(any("Timespec" in f and "::now" in f for f in names), ("unexpected clock caller", names))
        selected = [(overruns, pc) for count, overruns, pc in samples if a < count <= b]
        require(selected, ("no ticks in prove window", number))
        hits.update(pc for _, pc in selected)
        windows.append({"start": a, "stop": b, "observed_cpu_ns": clocks[b][1] - clocks[a][1],
                        "elapsed_ns": row["elapsed_ns"], "samples": len(selected),
                        "overruns": sum(o for o, _ in selected)})
    return {"windows": windows, "outside_window": len(samples) - sum(hits.values()),
            "samples": sum(hits.values()), "overruns": sum(z["overruns"] for z in windows)}, hits


def summarize(folder, binary, symbols):
    info = json.loads((folder / "manifest.json").read_text())
    require(digest(binary) == info["binary_sha256"], "ELF changed")
    counts, runs = Counter(), []
    for index, period in enumerate(info["periods_us"]):
        run, pcs = load_process(folder, index, info["log_height"], info["iterations"], symbols)
        groups = Counter()
        for pc, n in pcs.items():
            groups[identify(pc, symbols)[0]] += n
        runs.append(dict(run, period_us=period, counts=groups))
        counts.update(pcs)
    total = sum(counts.values())
    classes, hotspots = Counter(), []
    for pc, count in counts.most_common():
        group, start, size, names = identify(pc, symbols)
        classes[group] += count
        hotspots.append({"pc": hex(pc), "samples": count, "group": group, "function": names,
                         "offset": hex(pc - start) if names else None, "start": hex(start), "size": size})
    columns = []
    for group in sorted(set(classes) | {"drop_journal", "drop_tagged_container", "push_direct",
                                        "check_direct", "grow_chunk", "record_mixed"}):
        per_run = [100 * x["counts"].get(group, 0) / x["samples"] for x in runs]
        columns.append({"group": group, "samples": classes[group], "per_run_percent": per_run,
                        "percent": 100 * classes[group] / total})
    save(folder / "pcs.json", hotspots)
    summary = {"samples": total, "sha256": info["binary_sha256"], "runs": runs,
               "overruns": sum(r["overruns"] for r in runs), "groups": columns,
               "inputs": {p.name: digest(p) for p in folder.iterdir()
                          if p.suffix in (".raw", ".jsonl") or p.name == "manifest.json"}}
    save(folder / "summary.json", summary)
    print(f"{total} in-window ticks, {summary['overruns']} overruns")
    for row in sorted(columns, key=lambda r: -r["samples"]):
        print(f"{row['group']:29} {row['samples']:6} {row['percent']:7.2f}%")
    # disassemble only the sampled functions, preserving the exact instruction addresses
    seen = set()
    with (folder / "hot.txt").open("w") as out:
        for row in hotspots:
            if (not row["function"] or row["start"] in seen or len(seen) >= 24
                    or row["group"] == "other_executable"):
                continue
            seen.add(row["start"])
            start = int(row["start"], 16)
            text = shell(["objdump", "-d", "-C", "--no-show-raw-insn", "--start-address=" + hex(start),
                          "--stop-address=" + hex(start + row["size"]), str(binary)])
            for line in text.splitlines():
                address = re.match(r"^\s*([0-9a-f]+):", line)
                number = counts[int(address[1], 16)] if address else 0
                print((f"{number:6d} " if number else "       ") + line, file=out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=BASE)
    parser.add_argument("--sha256", help="expected digest if there is no adjacent build.json")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--iterations", type=int, default=10)
    parser.add_argument("--log-height", type=int, choices=EXPECTED, default=14)
    parser.add_argument("--periods-us", type=int, nargs="+", default=[2707, 3371, 4051])
    parser.add_argument("--analyze-only", action="store_true")
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    require(binary.name == "inspection_time", "expected the original inspection_time executable")
    folder = args.out.resolve()
    symbols = table(binary)
    if args.analyze_only:
        summarize(folder, binary, symbols)
        return
    require(1 <= args.iterations <= 100 and all(1000 <= n <= 50000 for n in args.periods_us),
            "iterations or timer period outside limits")
    meta = binary.with_name("build.json")
    expected = args.sha256
    if meta.is_file():
        raw = json.loads(meta.read_text())
        require(raw["backend"] == "serial" and raw["exit_code"] == 0, "requires a serial build")
        built = raw["binaries"]["inspection_time"]["sha256"]
        require(not expected or built == expected, "manifest differs from supplied hash")
        expected = built
    require(expected and digest(binary) == expected, "supply a matching release SHA256")
    require("clock_gettime" in shell(["readelf", "-Wr", str(binary)]), "no dynamic clock symbol")
    folder.mkdir(parents=True, exist_ok=False)
    library = folder / "serial_pc.so"
    source = HERE / "serial_pc.c"
    compile_args = ["cc", "-std=gnu11", "-O2", "-Wall", "-Wextra", "-fPIC", "-shared",
                    str(source), "-o", str(library), "-ldl", "-lrt"]
    subprocess.run(compile_args, check=True)
    cmd = [str(binary), "--mode", "full", "--phase", "prove",
           "--field", "baby-bear", "--scenario", "fibonacci", "--log-height", str(args.log_height),
           "--max-log-arity", "1", "--warmup", "1", "--iterations", str(args.iterations)]
    save(folder / "manifest.json", {"command": cmd, "affinity": [0], "rayon_threads": 1,
        "binary_sha256": expected,
        "compiler": compile_args, "sampler_sha256": digest(library), "source_sha256": digest(source),
        "script_sha256": digest(Path(__file__)), "periods_us": args.periods_us,
        "iterations": args.iterations, "log_height": args.log_height})
    for i, period in enumerate(args.periods_us):
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("FS_", "RAYON_", "LD_", "P3_", "LLVM_"))}
        env.update(RAYON_NUM_THREADS="1", LD_PRELOAD=str(library),
                   P3_PC_TARGET=str(binary), P3_PC_LOG=str(folder / f"{i}.raw"),
                   P3_PC_PERIOD_US=str(period))
        # pin the child directly so only the benchmark receives the sampler
        with (folder / f"{i}.jsonl").open("x") as output:
            subprocess.run(cmd, env=env, check=True, stdout=output, timeout=300,
                           preexec_fn=lambda: os.sched_setaffinity(0, {0}))
        load_process(folder, i, args.log_height, args.iterations, symbols)
    summarize(folder, binary, symbols)


if __name__ == "__main__":
    main()
