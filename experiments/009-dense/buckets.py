"""Where each variant gains: query-mean NDCG@10 by lexical overlap (see ablation.py) over all 63 repos, vs sparse-only.

    uv run ../009-dense/buckets.py RUN 'variant name' [RUN 'variant name' ...]   (RUN = file stem in _cache/009/runs)
"""

import json
import sys
from collections import defaultdict

import numpy as np

import lab

load = lambda f: json.loads((lab.CACHE / "runs" / f"{f}.json").read_text())  # noqa: E731
ab = load("ablation")
base = ab["sparse-only"]
BUCKETS = ((0, .5), (.5, .75), (.75, .999), (.999, 1.1))
args = sys.argv[1:]
print("| variant | " + " | ".join(f"overlap [{a},{b})" for a, b in BUCKETS) + " | symbol |")
for f, name in [("ablation", "sparse-only"), ("ablation", "hybrid"), *zip(args[::2], args[1::2])]:
    per = load(f)[name]
    cells = []
    for lo, hi in (*BUCKETS, (None, None)):
        by = defaultdict(list)
        for r, ts in lab.tasks_by_repo().items():
            for t, o, x, b in zip(ts, ab["overlap"][r], per[r], base[r]):
                if (t["category"] == "symbol") == (lo is None) and (lo is None or lo <= o < hi):
                    by[r].append((x - b, x))
        s, n = np.array([sum(y[0] for y in x) for x in by.values()]), np.array([len(x) for x in by.values()])
        d = np.random.default_rng(0).integers(0, len(s), (10000, len(s)))
        q = np.percentile(s[d].sum(1) / n[d].sum(1), [2.5, 97.5])
        cells.append(f"{np.mean([y[1] for x in by.values() for y in x]):.3f} ({s.sum() / n.sum():+.3f} [{q[0]:+.3f},{q[1]:+.3f}])")
    print(f"| {name} | " + " | ".join(cells) + " |")
