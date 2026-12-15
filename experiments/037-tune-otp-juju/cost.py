"""Warm `ng search` on t3code, build time and size of the index; every binary has its own index. From experiments/bench:
    flock ../_cache/heavy.lock mise x -- uv run python ../037-tune-otp-juju/cost.py ROUNDS BUILDS BIN...
"""
import os
import random
import re
import statistics
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
import t3  # noqa: E402

rounds, builds, bins = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3:]
rng, queries = random.Random(37), [q["query"] for q in t3.load_queries()]
env = {b: {**os.environ, "NG_INDEX_DIR": str(Path(b).resolve().with_name(f"idx-{Path(b).name}"))} for b in bins}


def run(args, env):
    started = time.perf_counter()
    p = subprocess.Popen(args, cwd=t3.FAIR, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env)
    size = len(p.stdout.read())
    _, status, use = os.wait4(p.pid, 0)
    assert status == 0, args
    return (time.perf_counter() - started) * 1000, (use.ru_utime + use.ru_stime) * 1000, use.ru_maxrss / 1024, size / 1024


def show(what, got):
    for b, rows in got.items():
        names = ("wall ms", "CPU ms", "RSS MB", "output KB")
        print(f"{what} {Path(b).name}, {len(rows)}: " + ", ".join(f"{n} {statistics.median(x):.2f} (min {min(x):.2f}, p95 {sorted(x)[int(len(x) * 0.95)]:.2f})" for n, x in zip(names, zip(*rows))))


print("load", os.getloadavg())
got = {b: [] for b in bins}
for _ in range(builds):
    for b in rng.sample(bins, len(bins)):
        for f in Path(env[b]["NG_INDEX_DIR"]).glob("*"):
            f.unlink()
        got[b].append(run([b, "index"], env[b]))
show("build", got)
for b in bins:
    trace = subprocess.run([b, "index"], cwd=t3.FAIR, capture_output=True, text=True, env={**env[b], "NG_TRACE": "1"}).stderr
    print(Path(b).name, "bytes on disk", sum(f.stat().st_size for f in Path(env[b]["NG_INDEX_DIR"]).glob("*sem")), re.findall(r"KB: .*", trace)[:1])
got = {b: [] for b in bins}
for _ in range(rounds):
    for q in rng.sample(queries, len(queries)):
        for b in rng.sample(bins, len(bins)):
            got[b].append(run([b, "search", "-k", "10", "--", q], env[b]))
show("query", got)
first, *rest = bins
for b in rest:
    for i, n in enumerate(("wall", "CPU")):
        print(f"{Path(b).name} - {Path(first).name}, {n} ms: median of the pairs {statistics.median(y[i] - x[i] for x, y in zip(got[first], got[b])):+.3f}")
print("load", os.getloadavg())
