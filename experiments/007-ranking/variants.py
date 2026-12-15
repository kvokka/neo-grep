"""Pre-declared variants: held-out folds on dev, then dev-trained weights on test. Run once, after final.py freeze.

mise x -- uv run ../007-ranking/variants.py > ../007-ranking/variants.txt
"""
import json

import tune
from final import FEATURES, L2
from fit import DEV, TEST, NAMES, baseline, bootstrap, cols_of, cv, design, evaluate, np, repo_mean, train
from lab import HERE, SEMBLE

PRI = [f for f in FEATURES if f.startswith("is_")]
STEPS = [("retrieval only: sp_sum3 sp_rrf de_file", ["sp_sum3", "sp_rrf", "de_file"]), ("+ extra_parts", ["extra_parts"]), ("+ d_best", ["d_best"]), ("+ de_path", ["de_path"]),
         ("+ cov_chunk", ["cov_chunk"]), ("+ ex_func ex_type", ["ex_func", "ex_type"]), ("+ depth", ["depth"]), ("+ path priors = the recipe", PRI)]
VARIANTS, acc = {}, []
for n, f in STEPS:
    acc = acc + f
    VARIANTS[n] = acc
assert sorted(acc) == sorted(FEATURES)
for drop in (["extra_parts"], ["d_best"], ["de_path"], ["de_file"], ["de_path", "de_file"], ["cov_chunk"], ["depth"], ["ex_func", "ex_type"], PRI, ["sp_sum3", "sp_rrf"]):
    VARIANTS["recipe - " + " ".join(drop if drop != PRI else ["path priors"])] = [f for f in FEATURES if f not in drop]
VARIANTS["recipe + neigh (import hop)"] = [*FEATURES, "neigh"]
VARIANTS["recipe + indeg (import hub)"] = [*FEATURES, "indeg"]
VARIANTS[f"all {len(NAMES)} features"] = NAMES
bd, bt = baseline(DEV), baseline(TEST)
print("| variant | dev, held-out folds | test | test - semble, 95% interval |\n| --- | ---: | ---: | --- |")
print(f"| semble 0.9.1 | {repo_mean(bd):.4f} | {repo_mean(bt):.4f} | |")


def line(name, dev, test):
    d, lo, hi = bootstrap(test, bt, 4000)
    print(f"| {name} | {repo_mean(dev):.4f} | {repo_mean(test):.4f} | {d:+.4f} [{lo:+.4f}, {hi:+.4f}] |", flush=True)


tuned = SEMBLE | json.loads((HERE / "tuned.json").read_text())
folds = {x[:2]: x for x in tune.score(tuned, DEV)}
line("semble's formula, constants re-tuned on dev (dev column is in-sample)", [folds[x[:2]] for x in bd], tune.score(tuned, TEST))
for n, f in VARIANTS.items():
    c = cols_of(f)
    b = train(DEV, c, l2=L2)
    line(n, cv(c, l2=L2), evaluate(lambda q: design(q, c) @ b, TEST))
