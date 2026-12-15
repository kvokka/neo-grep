"""The tables of 036's scores.py for `orchard` and `flow`, with 200,000 draws of the bootstrap.

    mise x -- uv run --project ../bench --with numpy python scores.py > results/scores.txt
"""

import importlib.util
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("scores036", HERE.parent / "036-heldout-sets-2/scores.py")
s36 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(s36)
s36.HERE, s36.SETS = HERE, ("orchard", "flow")
s36.POOLED = [json.loads(t) for s in s36.SETS for t in (HERE / f"pooled_{s}.jsonl").read_text().splitlines()]


def bounds(d, seed=0, draws=200_000):
    rng = np.random.default_rng(seed)
    return np.percentile(np.concatenate([rng.choice(d, (10_000, len(d))).mean(1) for _ in range(draws // 10_000)]), (2.5, 97.5))


def against(x, keep, other, level, metric="ndcg10"):
    d = x[s36.MINE, level, metric][keep] - x[other, level, metric][keep]
    lo, hi = bounds(d)
    return f"{d.mean():+.3f} [{lo:+.3f}, {hi:+.3f}]", "won" if lo > 0 else "lost" if hi < 0 else "tie"


s36.against = against
if __name__ == "__main__":
    s36.main()
