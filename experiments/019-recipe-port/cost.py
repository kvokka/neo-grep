"""Cost of two `ng` binaries, run in turns, since the machine is shared: wall, CPU and peak RSS.

    python3 cost.py OLD NEW DIR [FILE]     # with FILE: one line is added to it after the indexes are built, so DIR must be a copy
"""
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

bins, cwd, edited = sys.argv[1:3], sys.argv[3], sys.argv[4:]
lines = (Path(__file__).parents[1] / "005-t3code-evalset" / "queries.jsonl").read_text().splitlines()
queries = [json.loads(line)["query"] for line in lines][::4]
dirs = {b: tempfile.mkdtemp(prefix="ng-cost-") for b in bins}


def run(b, *args):
    env = {**os.environ, "NG_INDEX_DIR": dirs[b], "NG_AUTO_INDEX": "0"}
    started = time.perf_counter()
    process = subprocess.Popen([b, *args], cwd=cwd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _, _, usage = os.wait4(process.pid, 0)
    return (time.perf_counter() - started) * 1e3, (usage.ru_utime + usage.ru_stime) * 1e3, usage.ru_maxrss / 1024


def show(what, rows):
    for b in bins:
        cells = [f"{min(x):.1f} / {statistics.median(x):.1f} / {statistics.quantiles(x, n=20)[-1]:.1f}" for x in zip(*rows[b])]
        print(f"| {what} | {b} | {' | '.join(cells)} |")


print("| min / median / p95 | binary | wall, ms | CPU, ms | RSS, MB |\n| --- | --- | ---: | ---: | ---: |")
rows = {b: [] for b in bins}
for _ in range(5):
    for b in bins:
        shutil.rmtree(dirs[b], ignore_errors=True)
        rows[b].append(run(b, "index"))
show("cold index", rows)
for file in edited:
    with open(file, "a") as f:
        f.write("\n")
rows = {b: [] for b in bins}
for query in queries * 2:
    for b in bins:
        rows[b].append(run(b, "search", "--json", "--", query))
show("query", rows)
for b in bins:
    print(b, f"binary {os.path.getsize(b) / 1e6:.1f} MB, index", {p.suffix: f"{p.stat().st_size / 1e6:.1f} MB" for p in Path(dirs[b]).iterdir()}, f"load {os.getloadavg()[0]:.1f}")
    shutil.rmtree(dirs[b])
