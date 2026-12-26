"""`ng` + a model over whole trees and all classes: results/classes-MODEL.txt. `classes.py MODEL [TREE..]`; with `ask` in front it writes the 64 best files of the model per query
for `dump_052` (ASK=ask-union-MODEL DUMP=dump-union-MODEL). MODEL: edge, edge-f32-whole, lateon-whole, denserepr-whole.
Questions of fewer than 6 words stay as they are, as in 035: most are symbols."""
import json
import sys

import numpy as np
from lab import CACHE, TREES, Tree, cell, measure, show, t3
from ranking import WEIGHTS, chosen, scaled
from retrieval import file_scores
from draw import best

JOIN = 64


def scores(model, t):
    x = np.load(CACHE / f"scores/{model}-{t.name}.npz")
    assert len(x["chunks"]) == len(t.file), "not a whole tree"
    return x["scores"]


def ask(model, names):
    out = CACHE / f"ask-union-{model}"
    out.mkdir(exist_ok=True)
    for tree in names:
        t, extra = Tree(tree), []
        for q, s in zip(t.queries, scores(model, t)):
            top = best(file_scores(t, s), JOIN)
            extra.append([[int(f), int(np.argmax(s[t.first[f] : t.first[f + 1]]))] for f in top])
        (out / f"{tree}.json").write_text(json.dumps({"root": str(t3.scope_of(tree)[0]), "queries": [q["query"] for q in t.queries], "extra": extra}))


def main(model, names):
    grid, now, tag = {}, [], []
    for tree in names:
        t = Tree(tree)
        before, joined = (json.loads((CACHE / f"{d}/{tree}/queries.json").read_text()) for d in ("dump", f"dump-union-{model}"))
        for q, s, old, new in zip(t.queries, scores(model, t), before, joined):
            row = measure([dict(zip(("path", "start_line", "end_line"), h)) for h in old["hits"]], q)
            now.append(row)
            tag.append((tree, q["class"]))
            long = len(q["query"].split()) >= 6
            for join, ranked in (("ranking", old["ranked"]), ("candidates", new["ranked"])):
                files = {}
                for v, f, c in ranked:
                    files.setdefault(f, [v, []])[1].append(int(t.first[f] + c))
                top = dict(zip(files, scaled([s[x[1]].max() for x in files.values()]))) if files else {}
                for w in WEIGHTS:
                    for inner in ("ng", "model"):
                        hits = show(t, [(v + w * top[f], c if inner == "ng" else sorted(c, key=lambda c: -s[c])) for f, (v, c) in files.items()]) if long and (w or inner == "model") else None
                        grid.setdefault((join, w, inner), []).append(measure(hits, q) if hits is not None else row)
    now, grid, trees, classes = np.array(now), {k: np.array(v) for k, v in grid.items()}, *map(np.array, zip(*tag))
    print(f"\n{len(now)} queries; `ng` now " + " / ".join(f"{x:.3f}" for x in now.mean(0)[:3]))
    for join in ("ranking", "candidates"):
        new, picks = chosen({k: v for k, v in grid.items() if k[0] == join}, trees, names)
        d = new - now
        print(f"\n### `{model}` in the {'ranking of the candidates of ng' if join == 'ranking' else f'ranking, and its {JOIN} best files join the candidates'}\n")
        print("chosen on the other trees: " + ", ".join(f"{k} {v[1]} {v[2]}" for k, v in picks.items()) + "\n")
        print("| | n | now, file / span | file | span | better / worse | lines in the top 5 |\n|" + " --- |" * 7)
        for name, m in [("all", now[:, 0] > -1), *((c, classes == c) for c in sorted(set(classes))), *((s, trees == s) for s in names)]:
            print(f"| {name} | {m.sum()} | {now[m, 0].mean():.3f} / {now[m, 1].mean():.3f} | {cell(d[m, 0])} | {cell(d[m, 1])} | {(d[m, 0] > 1e-9).sum()} / {(d[m, 0] < -1e-9).sum()} | {now[m, 3].mean():.0f} -> {new[m, 3].mean():.0f} |")


if __name__ == "__main__":
    what = sys.argv[1:]
    (ask if what[0] == "ask" else main)(what[what[0] == "ask"], what[1 + (what[0] == "ask") :] or TREES)
