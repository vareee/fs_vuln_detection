"""resolve generic Vec destructors with direct evidence in the exact benchmark ELF"""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def require(ok, details):
    if not ok:
        raise RuntimeError(str(details))


def load(path):
    return json.loads(path.read_text())


def disassemble(binary, start, size):
    args = ["objdump", "-d", "-C", "--no-show-raw-insn", "--start-address=" + hex(start),
            "--stop-address=" + hex(start + size), str(binary)]
    return subprocess.check_output(args, text=True).splitlines()


def refine(folder, binary):
    info = load(folder / "manifest.json")
    binary = binary or Path(next(x for x in info["command"] if Path(x).name == "inspection_time"))
    summary = load(folder / "summary.json")
    require(digest(binary) == info["binary_sha256"] == summary["sha256"], "wrong ELF")
    for name, old in summary["inputs"].items():
        require(digest(folder / name) == old, "changed input " + name)
    entries = load(folder / "pcs.json")
    counts = {int(row["pc"], 16): row["samples"] for row in entries}
    by_run = []
    for i, run in enumerate(summary["runs"]):
        c = Counter()
        for line in (folder / f"{i}.raw").read_text().splitlines():
            parts = line.split()
            if parts[0] == "sample" and any(w["start"] < int(parts[1]) <= w["stop"] for w in run["windows"]):
                c[int(parts[3], 16)] += 1
        require(sum(c.values()) == run["samples"], i)
        by_run.append(c)
    require(sum(by_run, Counter()) == counts, "sample mismatch")
    seen = {}
    details = []
    for row in entries:
        if not any("alloc::vec::Vec<" in name and " as core::ops::drop::Drop>::drop" in name
                   for name in row["function"]):
            continue
        begin = int(row["start"], 16)
        if begin in seen:
            continue
        code = disassemble(binary, begin, row["size"])
        # a typed call in the cleanup path identifies the concrete Vec element type
        calls = [s.strip() for s in code if re.search(
            r"\bcallq?\s+[0-9a-f]+\s+<core::ptr::drop_in_place<fs_vuln_detection::transcript::ValueOrigin>>", s)]
        strides = sorted({int(n, 16) for line in code
                          for n in re.findall(r"\badd\s+\$0x([0-9a-f]+),%r[a-z0-9]+", line)})
        group = "vec_origin_drop" if calls else "vec_drop_unconfirmed"
        pcs = [int(r["pc"], 16) for r in entries if r["start"] == row["start"] and r["function"]]
        samples = [sum(r[pc] for pc in pcs) for r in by_run]
        seen[begin] = {"group": group, "start": hex(begin), "end_exclusive": hex(begin + row["size"]),
                       "observed_add_immediates": strides, "direct_calls": calls,
                       "samples": sum(samples), "per_run": samples, "symbols": row["function"]}
        for line in code:
            m = re.match(r"^\s*([0-9a-f]+):", line)
            n = counts.get(int(m[1], 16), 0) if m else 0
            details.append((f"{n:6d} " if n else "       ") + line)
    total = summary["samples"]
    matches = [example for example in seen.values() if example["group"] == "vec_origin_drop"]
    n = sum(m["samples"] for m in matches)
    out = {"sha256": info["binary_sha256"], "samples": total, "overruns": summary["overruns"],
           "vec_origin_drop_samples": n, "vec_origin_drop_percent": n * 100 / total,
           "per_run_percent": [100 * sum(m["per_run"][i] for m in matches) / run["samples"]
                               for i, run in enumerate(summary["runs"])],
           "evidence": list(seen.values()), "script_sha256": digest(Path(__file__)),
           "summary_sha256": digest(folder / "summary.json"), "pcs_sha256": digest(folder / "pcs.json")}
    (folder / "vec-drop.json").write_text(json.dumps(out, indent=2, sort_keys=True) + "\n")
    (folder / "vec-drop.txt").write_text("\n".join(details) + "\n")
    print(folder, n, "/", total, f"{100*n/total:.2f}%", [m["start"] for m in matches])


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("folders", nargs="+", type=Path)
    cli.add_argument("--binary", type=Path, help="relocated copy with identical SHA-256")
    args = cli.parse_args()
    for path in args.folders:
        refine(path, args.binary)
