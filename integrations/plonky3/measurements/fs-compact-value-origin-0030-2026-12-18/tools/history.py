"""compare logical histories and retained journal storage in standalone serial copies"""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

if not __debug__:
    raise RuntimeError("run without -O so every comparison is checked")

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "history"
TOOLS = ROOT / "tools"
SOURCES = {
    "before": ROOT.parent / "pcs-borrowed-inspector-0030-2026-12-14" / "candidate",
    "after": ROOT / "candidate"
}
OLD = """
const HISTORY_ROUND_METADATA: usize = 0;
impl ValueOrigin {
    fn history_is_compact(&self) -> bool { false }
    fn history_allocation(&self) -> Option<(*const (), usize)> {
        self.submitted_rounds.as_ref().map(|set| {
            (Arc::as_ptr(set) as *const (), std::mem::size_of_val(&**set))
        })
    }
    fn history_rounds(&self, _: &mut [usize; 64]) -> Option<&[usize]> {
        self.submitted_rounds.as_deref()
    }
    fn history_required(&self) -> usize { self.required_challenge_round }
    fn history_latest(&self) -> Option<usize> { self.latest_challenge }
}
"""
NEW = """
const HISTORY_ROUND_METADATA: usize = size_of::<SubmittedRounds>();
impl ValueOrigin {
    fn history_is_compact(&self) -> bool {
        matches!(&self.rounds, RoundSummary::Compact { .. })
    }
    fn history_allocation(&self) -> Option<(*const (), usize)> {
        match &self.rounds {
            RoundSummary::Extended { submitted: Some(set), .. } => {
                Some((Arc::as_ptr(set) as *const (), std::mem::size_of_val(set.rounds.as_ref())))
            }
            _ => None
        }
    }
    // expand only for hashing, without allocating or retaining another round set
    fn history_rounds<'a>(&'a self, storage: &'a mut [usize; 64]) -> Option<&'a [usize]> {
        match &self.rounds {
            RoundSummary::Compact { mask, .. } => {
                let mut bits = *mask;
                let mut count = 0;
                while bits != 0 {
                    storage[count] = bits.trailing_zeros() as usize;
                    count += 1;
                    bits &= bits - 1;
                }
                (count != 0).then_some(&storage[..count])
            }
            RoundSummary::Extended { submitted, .. } => {
                submitted.as_ref().map(|set| set.rounds.as_ref())
            }
        }
    }
    fn history_required(&self) -> usize { self.rounds.required() }
    fn history_latest(&self) -> Option<usize> { self.rounds.latest() }
}
"""
FLAGS = "-C target-cpu=native"
BUILD = ["cargo", "bench", "--offline", "--locked", "--target", "x86_64-unknown-linux-gnu",
         "-p", "p3-uni-stark", "--features", "fs-inspection", "--bench", "inspection_time",
         "--no-run", "--message-format=json"]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n")


def environment(variant="before"):
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(("RAYON_", "P3_", "FS_INSPECTION_", "LD_", "LLVM_", "CARGO_ENCODED_RUSTFLAGS"))}
    env.update(RUSTFLAGS=FLAGS, CARGO_NET_OFFLINE="true", CARGO_TARGET_DIR=str(OUT / ("target" if variant == "before" else "target-after")),
               CARGO_BUILD_JOBS="4", RAYON_NUM_THREADS="1")
    return env


def build(variant, base):
    base = base.resolve()
    dest = OUT / variant
    assert not dest.is_symlink() and not dest.is_relative_to(base) and not base.is_relative_to(dest)
    path = "nir/transcript.rs"
    source = (base / path).read_text()
    assert ("struct SubmittedRounds" in source) == (variant == "after")
    assert ("enum RoundSummary" in source) == (variant == "after")
    excluded = {"target", ".git", "coverage", "measurements", "integrations", "validation", "reports"}
    manifest = {str(p.relative_to(base)): digest(p) for p in base.rglob("*")
                if not excluded.intersection(p.relative_to(base).parts) and p.is_file()}
    # refresh the diagnostic copy when a new storage variant changes supporting tests
    shutil.copytree(base, dest, ignore=shutil.ignore_patterns(*excluded), dirs_exist_ok=True)
    for name, expected in manifest.items():
        assert digest(dest / name) == expected, name
    insertion = (TOOLS / "history.rs").read_text()
    adapter = OLD if variant == "before" else NEW
    rewritten = source + "\n" + adapter + "\n" + insertion
    if (dest / path).read_text() != rewritten:
        (dest / path).write_text(rewritten)
    save(OUT / f"{variant}-sources.json", manifest)
    binary = None
    with (OUT / f"{variant}-build.log").open("w") as log:
        proc = subprocess.Popen(BUILD, cwd=dest / "plonky3", env=environment(variant), stdout=subprocess.PIPE,
                                stderr=log, text=True)
        for line in proc.stdout:
            event = json.loads(line)
            if event["reason"] == "compiler-message":
                log.write(event["message"]["rendered"])
            if event.get("executable") and event["target"]["name"] == "inspection_time":
                binary = Path(event["executable"])
        assert proc.wait() == 0 and binary is not None, f"see {log.name}"
    frozen = OUT / f"inspection_time_{variant}"
    shutil.copy2(binary, frozen)
    save(OUT / f"{variant}-build.json", {
        "command": BUILD, "flags": FLAGS, "binary_sha256": digest(frozen),
        "source_manifest_sha256": digest(OUT / f"{variant}-sources.json"),
        "source_transcript_sha256": manifest[path], "diagnostic_transcript_sha256": digest(dest / path),
        "history_rs_sha256": digest(TOOLS / "history.rs"),
        "rustc": subprocess.check_output(["rustc", "-Vv"], text=True),
        "cargo": subprocess.check_output(["cargo", "-V"], text=True).strip()
    })
    print("built", variant, digest(frozen), flush=True)


CASES = [
    ("baby-bear", "fibonacci", 12, 1),
    ("baby-bear", "fibonacci", 14, 1),
    ("baby-bear", "preprocessing", 12, 1),
    ("koala-bear", "preprocessing", 12, 2),
    ("goldilocks", "fibonacci", 12, 2)
]


def parse_events(stderr):
    rows = []
    for line in stderr.splitlines():
        name, *fields = line.split()
        info = dict(kv.split("=", 1) for kv in fields)
        if name == "ORIGIN_HISTORY":
            assert set(info) == {"entries", "labels", "warnings", "digest"}
            result = {"digest": info.pop("digest")}
            assert re.fullmatch("[0-9a-f]{64}", result["digest"])
            result.update({k: int(v) for k, v in info.items()})
            assert result["entries"] > 0 and result["warnings"] == 0
            rows.append(result)
        else:
            assert name == "ORIGIN_INVENTORY" and rows and "inventory" not in rows[-1], line
            inv = {k: int(v) for k, v in info.items()}
            assert inv["slots"] >= rows[-1]["entries"]
            assert inv["slots"] == inv["completed_chunks"] * 4096 + inv["current_capacity"]
            assert rows[-1]["entries"] == inv["completed_chunks"] * 4096 + inv["current_len"]
            inv["record_bytes"] = inv["slots"] * inv["entry_bytes"]
            inv["unused_record_bytes"] = (inv["slots"] - rows[-1]["entries"]) * inv["entry_bytes"]
            inv["retained_journal_bytes"] = sum(inv[name] for name in (
                "record_bytes", "directory_bytes", "label_slots_bytes", "warning_bytes",
                "round_set_bytes", "source_set_bytes"))
            rows[-1]["inventory"] = inv
    assert all("inventory" in row for row in rows)
    return rows


def run(variant):
    buildinfo = json.loads((OUT / f"{variant}-build.json").read_text())
    binary = OUT / f"inspection_time_{variant}"
    assert digest(binary) == buildinfo["binary_sha256"]
    assert digest(TOOLS / "history.rs") == buildinfo["history_rs_sha256"]
    results = []
    for field, scenario, logh, arity in CASES:
        for phase in ("prove", "verify"):
            args = ["--field", field, "--scenario", scenario, "--log-height", str(logh),
                    "--max-log-arity", str(arity), "--mode", "full", "--phase", phase,
                    "--warmup", "0", "--iterations", "1"]
            proc = subprocess.run([str(binary), *args], cwd=OUT, env=environment(variant),
                                  capture_output=True, text=True, timeout=180)
            if proc.returncode:
                raise RuntimeError((proc.returncode, args, proc.stderr))
            row = json.loads(proc.stdout)
            assert (row["field"], row["scenario"], row["phase"], row["mode"], row["height"],
                    row["max_arity"], row["warmup"], row["iterations"], row["rayon_threads"],
                    row["num_queries"], row["seed"], row["log_blowup"], row["pow_bits"]) == (
                        field, scenario, phase, "full", 1 << logh, 1 << arity, 0, 1, 1, 16, 1, 2, 0)
            assert not row["parallel"] and not row["compiled_parallel"] and not row["debug_assertions"]
            # the probe includes digesting in its time window, so elapsed time is discarded
            del row["elapsed_ns"]
            events = parse_events(proc.stderr)
            assert len(events) == (2 if phase == "prove" else 1), (args, proc.stderr)
            if phase == "verify":
                assert events[0] == results[-1]["post_verify"]
                assert row["proof_keccak256"] == results[-1]["proof"]["proof_keccak256"]
                assert row["proof_bytes"] == results[-1]["proof"]["proof_bytes"]
            results.append({"command": args, "proof": row, "history": events[0],
                            "post_verify": events[1] if phase == "prove" else None,
                            "stderr": proc.stderr})
            print(variant, field, scenario, logh, phase, events[0]["entries"],
                  events[0]["inventory"]["retained_journal_bytes"], flush=True)
    save(OUT / f"{variant}-runs.json", {"build": buildinfo, "runs": results})


def compare(prior):
    reports = [json.loads((OUT / f"{v}-runs.json").read_text()) for v in SOURCES]
    assert reports[0]["build"]["history_rs_sha256"] == reports[1]["build"]["history_rs_sha256"]
    previous = json.loads(prior.read_text()) if prior else None
    checks = []
    for old, new in zip(*(r["runs"] for r in reports), strict=True):
        assert old["command"] == new["command"] and old["proof"] == new["proof"]
        row = old["proof"]
        a, b = old["history"], new["history"]
        for name in ("entries", "labels", "warnings", "digest"):
            assert a[name] == b[name], (row, name, a[name], b[name])
        first, last = a["inventory"], b["inventory"]
        for name in ("slots", "completed_chunks", "current_len", "current_capacity", "directory_bytes",
                     "label_slots_bytes", "warning_bytes", "unique_source_sets", "source_set_bytes"):
            assert first[name] == last[name], (name, first[name], last[name])
        assert first["round_metadata_per_set"] == 0 and last["round_metadata_per_set"] > 0
        historical = False
        if previous and row["field"] == "baby-bear" and row["scenario"] == "fibonacci":
            record, = [t for t in previous["results"] if t["phase"] == row["phase"]
                       and t["height"] == row["height"] and t["backend"] == "serial" and t["mode"] == "full"]
            assert all(first.get(k, a.get(k)) == v for k, v in record["inventory"].items())
            assert first["retained_journal_bytes"] == record["groups"]["history"]["peak_live_bytes"]
            assert previous["proofs"][str(row["height"])] == [row["proof_bytes"], row["proof_keccak256"]]
            historical = True
        saving = first["retained_journal_bytes"] - last["retained_journal_bytes"]
        assert saving == first["record_bytes"] - last["record_bytes"] + first["round_set_bytes"] - last["round_set_bytes"]
        checks.append({"field": row["field"], "scenario": row["scenario"], "height": row["height"],
                       "max_arity": row["max_arity"], "phase": row["phase"], "proof_bytes": row["proof_bytes"],
                       "proof_keccak256": row["proof_keccak256"], "history_sha3_256": a["digest"],
                       "entries": a["entries"], "labels": a["labels"], "warnings": a["warnings"],
                       "before": first, "after": last, "baseline_matches_0030_inventory": historical,
                       "record_saving_bytes": first["record_bytes"] - last["record_bytes"],
                       "extra_round_set_bytes": last["round_set_bytes"] - first["round_set_bytes"],
                       "retained_saving_bytes": saving, "retained_saving_percent": 100 * saving / first["retained_journal_bytes"]})
    assert len(checks) == len(CASES) * 2
    files = [OUT / f"{variant}-{section}.json" for variant in SOURCES for section in ("build", "sources", "runs")]
    files += [TOOLS / "history.rs", TOOLS / "history.py"]
    report = {"metric": "retained journal storage before destruction, requested bytes, no timing or RSS",
              "method": "SHA3-256 fs-origin-journal-v1 over ordered decoded fields, proof bytes checked against Native",
              "excluded": "shared label contents, journal holder, transcript state, other buffers and diagnostic allocations",
              "backend": "serial", "mode": "full", "processes": len(checks) * 2,
              "matched_journal_pairs": len(checks), "repeated_verifier_pairs": len(CASES),
              "matches_to_0030_inventory": sum(x["baseline_matches_0030_inventory"] for x in checks),
              "input_sha256": {str(p.relative_to(ROOT)): digest(p) for p in files},
              "prior_summary_sha256": digest(prior) if prior else None, "results": checks}
    save(OUT / "summary.json", report)
    print("all logical histories, proof fingerprints and repeated verifications matched", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "run", "compare", "all"))
    parser.add_argument("--variant", choices=tuple(SOURCES))
    parser.add_argument("--before", type=Path, default=SOURCES["before"])
    parser.add_argument("--after", type=Path, default=SOURCES["after"])
    parser.add_argument("--prior", type=Path, default=ROOT.parent / "journal-buffers-0030-2026-12-17" / "summary.json")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    for variant in ([args.variant] if args.variant else list(SOURCES)):
        if args.action in ("build", "all"):
            build(variant, getattr(args, variant))
        if args.action in ("run", "all"):
            run(variant)
    if args.action == "compare" or (args.action == "all" and not args.variant):
        compare(args.prior)


if __name__ == "__main__":
    main()
