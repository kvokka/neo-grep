"""Paired bootstrap between two directories that `benchmark_queries` wrote: B minus A. Repos are resampled, then their queries.

From experiments/bench:  mise x -- python ../019-recipe-port/interval.py A B
"""
import random
import sys
from statistics import fmean, quantiles

from compare import SPLIT, T3DEV, as_hits, bench, verified, t3


def per_query(runs):
    semble = {}
    for t in bench.load_tasks(bench.load_specs()):
        rows = semble.setdefault(t["repo"], [])
        rows.append(bench.score_query(as_hits(runs[t["repo"]][len(rows)]["hits"]), t["targets"])[0])
    scored = [(q["id"], t3.score(as_hits(r["hits"]), q["relevant"])) for q, r in zip(t3.load_queries(), runs["t3code"], strict=True)]
    return semble, {m: {i: s[m]["ndcg10"] for i, s in scored} for m in ("file", "span")}


def intervals(a, b):
    (sa, ta), (sb, tb) = per_query(a), per_query(b)
    rng = random.Random(0)

    def resample(values):
        return fmean(rng.choices(values, k=len(values)))

    def row(label, mean, draws):
        cuts = quantiles(draws, n=40, method="inclusive")
        return f"| {label} | {mean:+.4f} | [{cuts[0]:+.4f}, {cuts[-1]:+.4f}] |"

    for split in ("dev", "test", "all"):
        repos = [r for r in sa if split == "all" or r in SPLIT[split]]
        diff = [[y - x for x, y in zip(sa[r], sb[r], strict=True)] for r in repos]
        draws = [fmean(resample(group) for group in rng.choices(diff, k=len(diff))) for _ in range(5000)]
        yield row(f"{split} semble", fmean(map(fmean, diff)), draws)
        for m in ("file", "span"):
            d = [tb[m][i] - ta[m][i] for i in ta[m] if split == "all" or (i in T3DEV) == (split == "dev")]
            yield row(f"{split} t3code {m}", fmean(d), [resample(d) for _ in range(5000)])


if len(sys.argv) != 3:
    sys.exit("Expected two export mode directories: interval.py A B")
with verified(*sys.argv[1:]) as ((_, a), (_, b)):
    output = list(intervals(a, b))
print(*output, sep="\n")
