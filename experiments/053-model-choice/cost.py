"""What two binaries cost: cost.py ROUNDS BUILDS BIN BIN COPY. From experiments/bench, under the shared lock. The queries are the open ones of
t3code, juju and velox. COPY is the first binary again, which shows the noise. spawn.c of 047 starts each process, because a
child's peak RSS begins with that of its parent."""
import json
import os
import random
import subprocess
import sys
from pathlib import Path

import numpy as np

from common import EXP, OWN, tasks

rounds, builds, bins = int(sys.argv[1]), int(sys.argv[2]), [Path(b).resolve() for b in sys.argv[3:]]
rng, spawn = random.Random(53), OWN / "spawn"
subprocess.run(["cc", "-O2", "-o", spawn, EXP / "047-final-measurement/spawn.c"], check=True)
trees = {}
for t in tasks(trees=("t3code", "juju", "velox")):
    if t[0] != "semble":
        trees.setdefault(t[1], (t[6], []))[1].append(t[3])
NAMES = ("wall ms", "CPU ms", "RSS KB")


def env(b, tree):
    return {**os.environ, "NG_INDEX_DIR": str(OWN / f"cost/{b.name}/{tree}"), "NG_AUTO_INDEX": "0"}


def run(args, cwd, e):
    wall, cpu, rss, code = subprocess.run([spawn, *args], cwd=cwd, env=e, capture_output=True, text=True).stdout.split()
    assert code == "0", args
    return float(wall), float(cpu), float(rss)


def show(title, got):
    """Medians, and the median of the ratios of the pairs with its interval."""
    x = {b: np.array(rows) for b, rows in got.items()}
    first, draw = bins[0], np.random.default_rng(53)
    at = draw.integers(0, len(x[first]), (2000, len(x[first])))
    for i, name in enumerate(NAMES):
        parts = []
        for b in bins:
            ratio = x[b][:, i] / x[first][:, i]
            low, high = np.percentile(np.median(ratio[at], axis=1), [2.5, 97.5])
            parts.append(f"{b.name} {np.median(x[b][:, i]):.2f} (p95 {np.percentile(x[b][:, i], 95):.2f})" + ("" if b == first else f" ratio {np.median(ratio):.4f} [{low:.4f}, {high:.4f}]"))
        print(f"{title}, {len(x[first])} pairs, {name}: " + " | ".join(parts), flush=True)


print("load", os.getloadavg(), {b.name: b.stat().st_size for b in bins})
for tree, (root, queries) in trees.items():
    got = {b: [] for b in bins}
    for _ in range(builds):
        for b in rng.sample(bins, len(bins)):
            folder = Path(env(b, tree)["NG_INDEX_DIR"])
            folder.mkdir(parents=True, exist_ok=True)
            for f in folder.glob("*"):
                f.unlink()
            got[b].append(run([b, "index"], root, env(b, tree)))
    show(f"{tree} build", got)
    print(tree, "index bytes", {b.name: sum(f.stat().st_size for f in Path(env(b, tree)["NG_INDEX_DIR"]).glob("*sem")) for b in bins})
    got = {b: [] for b in bins}
    for _ in range(rounds):
        for q in rng.sample(queries, len(queries)):
            for b in rng.sample(bins, len(bins)):
                got[b].append(run([b, "search", "-k", "10", "--", q], root, env(b, tree)))
    show(f"{tree} query", got)
print("load", os.getloadavg())
