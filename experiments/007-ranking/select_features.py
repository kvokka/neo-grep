"""Greedy forward selection on dev: add the feature that lowers the held-out softmax loss most (8 repo folds).

Selection looks at the smooth loss; NDCG@10 is only printed. Run: mise x -- uv run ../007-ranking/select_features.py [steps]
"""
import sys
from concurrent.futures import ProcessPoolExecutor

from fit import DEV, FEATS, FOLDS, NAMES, baseline, cols_of, cv, design, np, show, train

SKIP = {"in50", "is_test_asked"}


def held_loss(cols):
    tot = 0.0
    for f in FOLDS:
        b = train([r for r in DEV if r not in f], cols, (), 1.0)
        for r in f:
            for q in FEATS[r]:
                y = np.array([bool(x) for x in q["rel"]], float)
                if not y.any() or y.all():
                    continue
                s = design(q, cols) @ b
                tot -= ((s - s.max() - np.log(np.exp(s - s.max()).sum())) * y).sum() / y.sum() / len(FEATS[r])
    return tot / len(DEV)


if __name__ == "__main__":
    base = baseline(DEV)
    chosen, pool = [], [n for n in NAMES if n not in SKIP]
    last = 9e9
    with ProcessPoolExecutor(5) as ex:
        for step in range(int(sys.argv[1]) if sys.argv[1:] else 22):
            opts = [n for n in pool if n not in chosen]
            loss = list(ex.map(held_loss, [[NAMES.index(x) for x in [*chosen, n]] for n in opts]))
            j = int(np.argmin(loss))
            chosen.append(opts[j])
            show(f"{step + 1:>2} +{opts[j]:<14} loss={loss[j]:.4f}", cv(cols_of(chosen)), base)
            if loss[j] > last - 2e-4:
                break
            last = loss[j]
