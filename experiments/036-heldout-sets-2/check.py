"""How firm are the comparisons of scores.py that are not ties, and which first labels does the judge refuse? After `pool.py join`.

    mise x -- uv run --project ../bench --with numpy python check.py > results/check.txt
"""

from collections import Counter

import numpy as np
from scores import MINE, POOLED, best_of, data

x, groups = data("fair")


def bounds(d, seed, draws=200_000):
    rng = np.random.default_rng(seed)
    return np.percentile(np.concatenate([rng.choice(d, (20_000, len(d))).mean(1) for _ in range(draws // 20_000)]), (2.5, 97.5))


print("neo-grep minus the best other, 200,000 draws, three seeds; queries better / worse / equal; a bound reaches zero without one query: in how many cases")
for repo, cls, level in (("gravitino", "", "file"), ("velox", "", "file"), ("velox", "config-error", "file"), ("velox", "docs", "span"),
                         ("gravitino", "cross-lang-misc", "file"), ("gravitino", "cross-lang-misc", "span"), ("", "cross-lang-misc", "span")):
    keep = np.array([g.startswith(repo) and c.startswith(cls) for g, c in groups])
    other = best_of(x, keep, level)
    d = (x[MINE, level, "ndcg10"] - x[other, level, "ndcg10"])[keep]
    sign = np.sign(d.mean())
    weak = [bounds(np.delete(d, i), 1, 20_000) for i in range(len(d))]
    print(f"{repo or 'both'} {cls or 'all'}, {level}, {other}: {d.mean():+.4f}", *(f"[{lo:+.4f}, {hi:+.4f}]" for lo, hi in (bounds(d, s) for s in (1, 2, 3))),
          f"{(d > 0).sum()} / {(d < 0).sum()} / {(d == 0).sum()}; {sum(lo <= 0 if sign > 0 else hi >= 0 for lo, hi in weak)} of {len(d)}")

print("\nfirst labels that the judge gave 0, with the size of the passage")
for c in POOLED:
    if c["first"] and not c["grade"]:
        print(c["n"], c["id"], f"first grade {c['first']}", f"{c['path'].rsplit('/', 1)[-1]}:{c['start_line']}-{c['end_line']}")
print("\ngrades of the candidates by rank of the best result:", {r: dict(Counter(c["grade"] for c in POOLED if min(k for _, k in c["sources"]) == r)) for r in range(1, 6)})
