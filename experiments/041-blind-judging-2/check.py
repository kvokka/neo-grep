"""How firm are the comparisons with a bound near zero: three seeds, and how often the outcome falls when one query is left out.

    mise x -- uv run --project ../bench --with numpy python check.py > results/check.txt
"""

import numpy as np
from scores import CLASS, MINE, SET, data

x = {k: data(k) for k in ("before", "after")}


def bounds(d, seed):
    rng = np.random.default_rng(seed)
    return np.percentile(np.concatenate([rng.choice(d, (10_000, len(d))).mean(1) for _ in range(20)]), (2.5, 97.5))


for sets, cls, level, other in ((("gravitino",), "", "file", "zvec-grep"), (("gravitino", "velox"), "", "file", "zvec-grep"), (("velox",), "config-error", "file", "semble-all"), (("velox",), "docs", "span", "semble-all")):
    keep = np.isin(SET, sets) & np.array([c.startswith(cls) for c in CLASS])
    for k, y in x.items():
        d = (y[MINE, level] - y[other, level])[keep]
        print(" + ".join(sets), cls, level, k, f"{d.mean():+.4f}", *(f"[{lo:+.4f}, {hi:+.4f}]" for lo, hi in (bounds(d, s) for s in range(3))), f"better / worse {(d > 1e-9).sum()} / {(d < -1e-9).sum()}")
    if cls:  # both are losses
        print(f"  no loss without one query: {sum(bounds(np.delete(d, i), 0)[1] >= 0 for i in range(len(d)))} of {len(d)}")
