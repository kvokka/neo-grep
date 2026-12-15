"""Warm `ng search` on t3code, binaries in random order for every query. From experiments/bench:
    mise x -- uv run python ../031-accuracy-ties/cost.py ROUNDS BIN...
"""
import os
import random
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
import t3  # noqa: E402

rounds, bins = int(sys.argv[1]), sys.argv[2:]
rng, got = random.Random(31), {b: [] for b in bins}
queries = [q["query"] for q in t3.load_queries()]
for b in bins:
    subprocess.run([b, "search", "warm up", str(t3.FAIR)], capture_output=True, check=True)
time.sleep(8)  # a missing index is built in the background
for _ in range(rounds):
    for q in rng.sample(queries, len(queries)):
        for b in rng.sample(bins, len(bins)):
            started = time.perf_counter()
            p = subprocess.Popen([b, "search", "-k", "10", "--", q], cwd=t3.FAIR, stdout=subprocess.PIPE)
            size = len(p.stdout.read())
            _, _, use = os.wait4(p.pid, 0)
            got[b].append(((time.perf_counter() - started) * 1000, (use.ru_utime + use.ru_stime) * 1000, use.ru_maxrss / 1024, size / 1024))
print("load", os.getloadavg())
for b, rows in got.items():
    print(b, len(rows), " ".join(f"{n} {statistics.median(x):.2f} (p95 {sorted(x)[int(len(x) * .95)]:.2f})" for n, x in zip(("wall ms", "CPU ms", "RSS MB", "output KB"), zip(*rows))))
