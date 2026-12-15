"""Second held-out set: experiments/005 queries on t3code (product code only, `.repos/` left out), span labels.

Neither semble's constants nor model.json have seen it. Queries whose targets semble does not index (Markdown, YAML, ...)
are left out for both. Run under the heavy lock:
  mkdir -p ../_cache/007/t3code && git -C ~/proj/work/t3code archive <commit> -- . ':(exclude).repos' | tar -x -C ../_cache/007/t3code
  flock ../_cache/heavy.lock mise x -- uv run ../007-ranking/t3code.py
"""
import json
from collections import Counter

import lab
from lab import CACHE, HERE, TASKS, np

NAME = "t3code-product"
rows = [json.loads(x) for x in (HERE.parent / "005-t3code-evalset" / "queries.jsonl").read_text().splitlines()]
if not (CACHE / f"{NAME}.pkl").exists():
    from build import index_repo, save

    save(NAME, index_repo(CACHE / "t3code", [r["query"] for r in rows]))
d = lab.load(NAME)
keep = [i for i, r in enumerate(rows) if any(x["path"] in d["files"] for x in r["relevant"])]
for k in ("queries", "semble"):
    d[k] = [d[k][i] for i in keep]
d["sparse"], d["dense"] = d["sparse"][keep], d["dense"][keep]
TASKS.clear()
TASKS[NAME] = [{"repo": NAME, "category": rows[i]["class"], "targets": [x for x in rows[i]["relevant"] if x["path"] in d["files"]]} for i in keep]

import features  # noqa: E402
import fit  # noqa: E402
from final import scorer  # noqa: E402
from skeleton import views  # noqa: E402

from final import FEATURES, L2  # noqa: E402

VARIANTS = {"recipe": FEATURES, **{f"recipe - {x}": [n for n in FEATURES if n not in x.split()] for x in
            ("depth", "extra_parts", "d_best", "de_path", "de_file", "de_path de_file", "cov_chunk", "ex_func ex_type")},
            "recipe + neigh": [*FEATURES, "neigh"], "all features": fit.NAMES}
WEIGHTS = {n: fit.train(fit.DEV, fit.cols_of(f), l2=L2) for n, f in VARIANTS.items()}  # before the benchmark's features go
fit.FEATS.clear()
fit.FEATS[NAME] = features.featurize(NAME)
fit._add_skeleton({NAME: views(NAME)})
assert fit.NAMES[: len(features.NAMES)] == features.NAMES
new, old = fit.evaluate(scorer(), [NAME]), fit.baseline([NAME])
cls = [t["category"] for t in TASKS[NAME]]
rng = np.random.default_rng(7)


def line(name, ix):
    a, b = np.array([new[i][2:] for i in ix]), np.array([old[i][2:] for i in ix])
    diff = a[:, 0] - b[:, 0]
    lo, hi = np.percentile(diff[rng.integers(0, len(diff), (10000, len(diff)))].mean(1), [2.5, 97.5])
    print(f"{name:<16} n={len(ix):<4} semble ndcg={b[:, 0].mean():.4f} top1={b[:, 3].mean():.3f} | ours ndcg={a[:, 0].mean():.4f} top1={a[:, 3].mean():.3f}"
          f" | diff={diff.mean():+.4f} [{lo:+.4f}, {hi:+.4f}]")


line("all", list(range(len(cls))))
for c in Counter(cls):
    line(c, [i for i, x in enumerate(cls) if x == c])

# The same lists scored by file only: the difference to the table above is the wrong chunk inside the right file.
spans = [t["targets"] for t in TASKS[NAME]]
for t in TASKS[NAME]:
    t["targets"] = [{"path": p} for p in dict.fromkeys(x["path"] for x in t["targets"])]
fit._cover.clear()
print("\nscored by file")
kept = new, old
new, old = fit.evaluate(scorer(), [NAME]), fit.baseline([NAME])
line("all", list(range(len(cls))))
for c in Counter(cls):
    line(c, [i for i, x in enumerate(cls) if x == c])
new, old = kept
for t, s in zip(TASKS[NAME], spans):
    t["targets"] = s
fit._cover.clear()

# Diagnostics, not used for any choice: how far retrieval limits the result, and dev-trained variants of the recipe.
print("\ntarget files reached by the pools (top n of each leg)")
for c in ["all", *Counter(cls)]:
    reach = {n: [] for n in (50, 128, 500, 2000)}
    for qi, t in enumerate(TASKS[NAME]):
        if c in ("all", cls[qi]):
            want = {x["path"] for x in t["targets"]}
            for n in reach:
                ids = lab.topk(d["sparse"][qi], n, True) + lab.topk(d["dense"][qi], n)
                reach[n].append(len(want & {d["chunks"][i].file_path for i in ids}) / len(want))
    print(f"{c:<16}", "  ".join(f"@{n}={np.mean(v):.3f}" for n, v in reach.items()))
print("\nvariants, weights trained on the benchmark's dev split")
print(f"{'semble':<28} {np.mean([x[2] for x in old]):.4f}")
for name, f in VARIANTS.items():
    cols, b = fit.cols_of(f), WEIGHTS[name]
    print(f"{name:<28} {np.mean([x[2] for x in fit.evaluate(lambda q: fit.design(q, cols) @ b, [NAME])]):.4f}")
