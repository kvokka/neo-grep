"""Paired bootstrap between two directories that `benchmark_queries` wrote: B minus A. Repos are resampled, then their queries.

From experiments/bench:  mise x -- uv run --with numpy python ../019-recipe-port/interval.py A B
"""
import sys

import numpy as np

from compare import SPLIT, T3DEV, as_hits, bench, load, t3


def per_query(runs):
    semble = {}
    for t in bench.load_tasks(bench.load_specs()):
        rows = semble.setdefault(t["repo"], [])
        rows.append(bench.score_query(as_hits(runs[t["repo"]][len(rows)]["hits"]), t["targets"])[0])
    scored = [(q["id"], t3.score(as_hits(r["hits"]), q["relevant"])) for q, r in zip(t3.load_queries(), runs["t3code"], strict=True)]
    return semble, {m: {i: s[m]["ndcg10"] for i, s in scored} for m in ("file", "span")}


(sa, ta), (sb, tb) = (per_query(load(d)) for d in sys.argv[1:3])
rng = np.random.default_rng(0)
for split in ("dev", "test", "all"):
    repos = [r for r in sa if split == "all" or r in SPLIT[split]]
    diff = [np.subtract(sb[r], sa[r]) for r in repos]
    draws = [np.mean([rng.choice(diff[i], len(diff[i])).mean() for i in rng.integers(0, len(diff), len(diff))]) for _ in range(5000)]
    print(f"| {split} semble | {np.mean([d.mean() for d in diff]):+.4f} | [{np.percentile(draws, 2.5):+.4f}, {np.percentile(draws, 97.5):+.4f}] |")
    for m in ("file", "span"):
        d = np.array([tb[m][i] - ta[m][i] for i in ta[m] if split == "all" or (i in T3DEV) == (split == "dev")])
        draws = rng.choice(d, (5000, len(d))).mean(1)
        print(f"| {split} t3code {m} | {d.mean():+.4f} | [{np.percentile(draws, 2.5):+.4f}, {np.percentile(draws, 97.5):+.4f}] |")
