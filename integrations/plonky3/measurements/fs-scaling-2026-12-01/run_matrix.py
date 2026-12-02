import subprocess
from pathlib import Path
root = Path("/home/vare/projets/plonky3-fs-inspection")
common = ["python3", str(root / "uni-stark/scripts/measure_inspection.py"), "--time-bin", "/tmp/fs-scaling-work/bin/inspection_time", "--memory-bin", "/tmp/fs-scaling-work/bin/inspection_memory", "--cpu", "0"]
sweeps = [
 ("size_arity", ["--log-heights", "8", "10", "12", "14", "--max-log-arities", "1", "2", "3"]),
 ("blowup", ["--log-heights", "12", "--log-blowups", "1", "3"]),
 ("final_poly", ["--log-heights", "12", "--log-final-poly-lens", "2", "4"]),
 ("queries", ["--log-heights", "12", "--query-counts", "8", "32"]),
]
for name, arguments in sweeps:
    print("starting " + name, flush=True)
    subprocess.run(common + ["--output", "/tmp/fs-scaling-work/results/" + name] + arguments, cwd=root, check=True)
print("all sweeps completed", flush=True)
