"""Freeze the ranker and report it.

final.py freeze  : train on dev with FEATURES, write model.json, print the dev cross-validation
final.py report  : score model.json on dev, test and all 63 repos, per category and per language
"""
import json
import sys
from collections import defaultdict

from fit import DEV, FEATS, NAMES, TEST, baseline, chunk_table, cv, design, evaluate, np, show, train
from lab import CACHE, HERE, SPECS, TASKS, repo_mean, score_query

FEATURES = ("sp_sum3 sp_rrf de_file extra_parts de_path d_best cov_chunk ex_func ex_type depth "
            "is_test is_reexport is_compat is_example").split()
L2 = 1.0
MODEL = HERE / "model.json"


def scorer():
    m = json.loads(MODEL.read_text())
    cols = [NAMES.index(n) for n in m["weights"]]
    b = np.array(list(m["weights"].values()))
    return lambda q: design(q, cols) @ b


def top10(repo, qi, s, gap=10.0):
    """The result list as a caller sees it: [{"path", "start_line", "end_line"}]."""
    tab = chunk_table(repo, qi)
    rows = [(s[i] - gap * n, h) for i in np.argsort(-s, kind="stable")[:10] for n, (_, h) in enumerate(tab[i][1])]
    return [h for _, h in sorted(rows, key=lambda t: -t[0])[:10]]


if __name__ == "__main__":
    if sys.argv[1] == "freeze":
        cols = [NAMES.index(n) for n in FEATURES]
        base = baseline(DEV)
        show("dev, 8-fold held-out", cv(cols, l2=L2), base)
        b = train(DEV, cols, l2=L2)
        MODEL.write_text(json.dumps({"l2": L2, "gap": 10, "weights": {n: round(float(x), 2) for n, x in zip(FEATURES, b)}}, indent=1) + "\n")
        print(MODEL.read_text())
    else:
        repos = DEV + TEST
        new, old = evaluate(scorer(), repos), baseline(repos)
        score, lists = scorer(), {}
        for r, qi, ndcg, *_ in new:  # the fast metric must equal the harness metric on the real lists
            lists[f"{r}/{qi}"] = h = top10(r, qi, score(FEATS[r][qi]))
            assert abs(score_query(h, TASKS[r][qi]["targets"])[0] - ndcg) < 1e-9, (r, qi)
        (CACHE / "recipe-top10.json").write_text(json.dumps(lists))  # parity fixture for the Rust port
        for name, rs in (("dev (fitted)", DEV), ("test (held out)", TEST), ("all 63", repos)):
            show(name, [x for x in new if x[0] in rs], [x for x in old if x[0] in rs])
            print(f"{'':<34} semble ndcg={repo_mean([x for x in old if x[0] in rs]):.4f} top1={repo_mean([x for x in old if x[0] in rs], 5):.3f} recall={repo_mean([x for x in old if x[0] in rs], 3):.3f}")
        for label, key in (("category", lambda r, qi: TASKS[r][qi]["category"]), ("language", lambda r, qi: SPECS[r]["language"])):
            print(f"\n| {label} | n dev | semble dev | ours dev | n test | semble test | ours test |\n| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
            g = defaultdict(list)
            for a, b in zip(new, old, strict=True):
                g[key(a[0], a[1])].append((a[0] in TEST, a, b))
            for k, v in sorted(g.items()):
                cells = []
                for t in (False, True):
                    sub = [(a, b) for x, a, b in v if x == t]
                    # categories: mean over queries; languages: mean over repos, as bench.py does
                    f = (lambda z: np.mean([x[2] for x in z])) if label == "category" else repo_mean
                    cells += [str(len(sub)), f"{f([b for _, b in sub]):.3f}", f"{f([a for a, _ in sub]):.3f}"]
                print(f"| {k} | " + " | ".join(cells) + " |")
