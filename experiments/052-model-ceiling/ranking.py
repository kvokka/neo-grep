"""Orders of one and the same pool: results/ranking.txt. `ranking.py ask` writes what `dump_052` needs to know the features of `ng` for all files of the pool."""
import json
import sys

import numpy as np
from lab import CACHE, TREES, Tree, cell, measure, show, t3
from draw import signals

MODELS = ("static", "maxsim", "edge", "denserepr", "lateon", "qwen", "reranker")
WEIGHTS = (0, 0.5, 1, 2, 4, 8, 16)


def ask():
    for kind in ("pool", "oracle"):
        out = CACHE / f"ask-{kind}"
        out.mkdir(exist_ok=True)
        for tree in TREES:
            t, sample = Tree(tree), json.loads((CACHE / f"sample/{tree}.json").read_text())["queries"]
            rows = [q for q in t.queries if q["id"] in sample]
            chunks = [sorted({*sample[q["id"]]["pool"], *(t.targets(q)[0] if kind == "oracle" else ())}) for q in rows]
            extra = [[[int(t.file[c]), int(c - t.first[t.file[c]])] for c in x] for x in chunks]
            (out / f"{tree}.json").write_text(json.dumps({"root": str(t3.scope_of(tree)[0]), "queries": [q["query"] for q in rows], "extra": extra}))


def scaled(x):
    x = np.asarray(x, float)
    return (x - x.min()) / max(np.ptp(x), 1e-9)


def cases(kind):
    """Per query: tree, query, chunks of the pool by file, value of `ng` per file, its order of chunks, and the scores of the models, 0 to 1."""
    out = []
    for tree in TREES:
        t, sample = Tree(tree), json.loads((CACHE / f"sample/{tree}.json").read_text())["queries"]
        s = {n: v for n, v in signals(t).items() if n in MODELS}
        read = json.loads((CACHE / f"rerank/{tree}.json").read_text()) if (CACHE / f"rerank/{tree}.json").exists() else {}
        for n in MODELS:
            if (path := CACHE / f"scores/{n}-{tree}.npz").exists() and n not in s:
                x = np.load(path)
                s[n] = np.full((len(t.queries), len(t.file)), np.nan, np.float32)
                s[n][:, x["chunks"]] = x["scores"]
        ranked = iter(json.loads((CACHE / f"dump-{kind}/{tree}/queries.json").read_text()))
        for i, q in enumerate(t.queries):
            if q["id"] not in sample:
                continue
            targets = t.targets(q)[0]
            chunks = np.array(sorted({*sample[q["id"]]["pool"], *(targets if kind == "oracle" else ())}))
            place = {}
            row = next(ranked)
            value = dict(row["values"])
            for n, (_, f, c) in enumerate(row["ranked"]):
                place[int(t.first[f] + c)] = n
            scores = {n: scaled(v[i][chunks]) for n, v in s.items()}
            if q["id"] in read:
                scores["reranker"] = scaled([read[q["id"]][str(c)] for c in chunks])
            files = {}
            for at, c in enumerate(chunks):
                files.setdefault(int(t.file[c]), []).append(at)
            out.append({"t": t, "tree": tree, "q": q, "chunks": chunks, "files": files, "value": value, "place": np.array([place.get(int(c), 10**6) for c in chunks]), "scores": scores, "targets": targets})
    return out


def order(o, model=None, w=None, inner="ng", rrf=False):
    """Hits. No model: `ng`. No w: the model alone. inner: who chooses the chunk inside a file."""
    ng = lambda at: o["place"][at]  # noqa: E731
    s = o["scores"][model] if model else None
    key = ng if model is None or inner == "ng" else lambda at: -s[at]
    files = {f: sorted(at, key=key) for f, at in o["files"].items()}
    best = {f: max(s[a] for a in at) for f, at in files.items()} if model else {}
    if model is None:
        value = {f: o["value"][f] for f in files}
    elif rrf:
        places = [{f: n for n, f in enumerate(sorted(files, key=lambda f: -v[f]), 1)} for v in (o["value"], best)]
        value = {f: 1000 * sum(1 / (60 + p[f]) for p in places) for f in files}
    else:
        value = best if w is None else {f: o["value"][f] + w * best[f] for f in files}
    if model and (w is None or rrf):  # one chunk per file first: these values are on another scale than GAP
        value = {f: v / 1e3 for f, v in value.items()}
    return show(o["t"], [(value[f], [int(o["chunks"][a]) for a in at]) for f, at in files.items()])


def ideal(o):
    grade = {(s["path"]): s["grade"] for s in sorted(o["q"]["relevant"], key=lambda s: s["grade"])}
    files = {f: sorted(at, key=lambda a: o["chunks"][a] not in o["targets"]) for f, at in o["files"].items()}
    return show(o["t"], [(grade.get(o["t"].paths[f], 0) / 1e3, [int(o["chunks"][a]) for a in at]) for f, at in files.items()])


def rows(all_cases, **kw):
    return np.array([measure(order(o, **kw), o["q"]) for o in all_cases])


def chosen(grid, trees, names=TREES):
    """Every tree with the setting that is best on the others, by file + span NDCG@10. grid: setting -> rows."""
    out, picks = np.zeros_like(next(iter(grid.values()))), {}
    for tree in names:
        own = trees == tree
        picks[tree] = max(grid, key=lambda g: grid[g][~own][:, :2].sum())
        out[own] = grid[picks[tree]][own]
    return out, picks


def main():
    kept = {}
    for kind in ("pool", "oracle"):
        C = cases(kind)
        trees = np.array([o["tree"] for o in C])
        now = np.array([measure([dict(zip(("path", "start_line", "end_line"), h)) for h in hits], o["q"]) for o, hits in zip(C, current())])
        R = {"ng": rows(C), "best possible": np.array([measure(ideal(o), o["q"]) for o in C])}
        note = {}
        for m in (m for m in MODELS if all(m in o["scores"] for o in C)):
            R[m] = rows(C, model=m, inner="model")
            R[f"ng, {m} by rrf"] = rows(C, model=m, rrf=True, inner="model")
            grid = {(w, inner): rows(C, model=m, w=w, inner=inner) for w in WEIGHTS for inner in ("ng", "model")}
            R[f"ng + {m}"], note[f"ng + {m}"] = chosen(grid, trees)
        print(f"\n## {'the pool as it is' if kind == 'pool' else 'the pool with the targets put in'}: {len(C)} queries, {np.mean([len(o['chunks']) for o in C]):.0f} chunks of {np.mean([len(o['files']) for o in C]):.0f} files\n")
        print("current `ng`, whole tree: " + " / ".join(f"{x:.3f}" for x in now[:, :3].mean(0)) + "\n")
        print("| order | file | span | r100L | right file in the top 10 | of these right lines | file - current `ng` | span - current `ng` | file - `ng` on this pool | span - `ng` on this pool | better / worse than current |\n|" + " --- |" * 11)
        for n, x in R.items():
            right = x[:, 0] > 0
            d, e = x - now, x - R["ng"]
            print(f"| {n} | " + " | ".join(f"{v:.3f}" for v in x[:, :3].mean(0)) + f" | {right.mean():.3f} | {(x[right, 1] > 0).mean():.2f} | {cell(d[:, 0])} | {cell(d[:, 1])} | {cell(e[:, 0])} | {cell(e[:, 1])} | {(d[:, 0] > 1e-9).sum()} / {(d[:, 0] < -1e-9).sum()} |")
        for n, p in note.items():
            print(f"{n}: " + ", ".join(f"{k} {v[0]} {v[1]}" for k, v in p.items()))
        print("\nPaired, file / span; then with trees drawn first")
        for a, b in (("edge", "maxsim"), ("denserepr", "static"), ("lateon", "edge"), ("qwen", "denserepr"), ("qwen", "edge"), ("reranker", "edge"), ("reranker", "denserepr"), ("reranker", "qwen"), ("best possible", "reranker"),
                     ("ng + edge", "ng + maxsim"), ("ng + lateon", "ng + edge"), ("ng + qwen", "ng + denserepr"), ("ng + qwen", "ng + edge"), ("ng + reranker", "ng + edge"), ("ng + reranker", "ng + denserepr")):
            if a in R and b in R:
                d = R[a] - R[b]
                print(f"{a} - {b}: {cell(d[:, 0])} / {cell(d[:, 1])}; {cell(d[:, 0], trees)} / {cell(d[:, 1], trees)}")
        kept[kind] = {"ids": [o["q"]["id"] for o in C], "now": now.tolist(), **{n: x.tolist() for n, x in R.items()}}
    json.dump(kept, (CACHE / "ranking.json").open("w"))


def current():
    """The top 10 of `ng` today."""
    for tree in TREES:
        rows = json.loads((CACHE / f"dump/{tree}/queries.json").read_text())
        yield from (r["hits"] for r, q in zip(rows, Tree(tree).queries) if q["class"] == "nl-code")


if __name__ == "__main__":
    ask() if sys.argv[1:] == ["ask"] else main()
