"""recipe.py on both benchmarks. From experiments/bench, with HF_HUB_OFFLINE=1 and --with snowballstemmer:

  flock ../_cache/heavy.lock ... final.py run      # index all 64 trees with recipe.py, keep candidates and index costs (about 10 min)
  ... final.py freeze                              # fit the weights on the tuning halves, write model.json
  ... final.py dev                                 # ablation on the tuning halves, held-out folds
  ... final.py report                              # held-out halves, per class and language, writes the top-10 lists
"""
import json
import pickle
import sys
import time
from multiprocessing import get_context

import numpy as np
from fit import Data, J, baseline, boot, cv, design, evaluate, rank, cv_scores, show, summary, train
from lab import CACHE, DEV, HERE, TEST, Slim, bench, t3

import recipe
from recipe import FEATURES

OUT = CACHE / "final"


def one(a):
    name, root, tasks, typos = a
    out = OUT / f"{name}{'' if typos else '-exact'}.pkl"
    if out.exists():
        return f"cached {name}"
    t0 = time.time()
    keep = OUT / f"{name}.index"
    ix = pickle.load(keep.open("rb")) if keep.exists() else recipe.Index.from_dir(root)
    if name == "t3code" and not keep.exists():
        pickle.dump(ix, keep.open("wb"), protocol=5)
    ix.typos = typos
    s = Slim()
    s.paths, s.keep, s.n, s.nf = ix.paths, np.ones(len(ix.paths), bool), ix.n, len(ix.paths)
    s.file, s.start, s.end = ix.chunk_file, np.array([c[1] for c in ix.chunks]), np.array([c[2] for c in ix.chunks])
    s.c = Slim()
    s.c.tasks, s.c.name, s.c.langs = tasks, name, ix.langs
    tables, read, spent = [], [], []
    for t in tasks:
        t1 = time.perf_counter()
        c = ix.candidates(t["query"])
        spent.append(time.perf_counter() - t1)
        if c is None:
            tables.append({"files": [], "names": list(FEATURES), "X": np.zeros((0, len(FEATURES)), np.float32), "chunks": [], "symbol": False, "want": set()})
            continue
        chunks = []
        for f in c["files"]:
            a_, b_ = ix.first[f], ix.first[f + 1]
            v = c["score"][a_:b_] / c["score"][a_:b_].max()
            dx = np.zeros(b_ - a_)
            for line in c["exact"].get(f, ()):
                dx[(s.start[a_:b_] <= line) & (line <= s.end[a_:b_])] = 1
            top = np.argsort(-(v + dx), kind="stable")[:10]
            top = top[v[top] + dx[top] > 0]
            chunks.append({"id": a_ + top, "bm": v[top], "dx": dx[top]})
        tables.append({"files": c["files"], "names": list(FEATURES), "X": np.array([[r[x] for x in FEATURES] for r in c["rows"]], np.float32), "chunks": chunks, "symbol": False, "want": set(), "raw": c["order"][:10]})
        read.append((sum(len(ix.post[t][0]) for t, _ in c["weights"] if t in ix.post), sum(len(ix.path_post.get(t, ())) for t, _ in c["weights"]), len(c["files"]),
                     sum(len(ix.text(x)) for x in c["order"][:64]), sum(len(ix.defs[f]) for f in c["files"])))
    gaps = np.concatenate([np.diff(np.frombuffer(i, np.int32), prepend=-1) for i, _ in ix.post.values()])
    cost = {"files": len(ix.paths), "chunks": ix.n, "postings": len(gaps), "doc_bytes": int((1 + (gaps > 127) + (gaps > 16383)).sum()), "terms": len(ix.post), "dict_bytes": sum(len(t.encode()) + 6 for t in ix.post),
            "path_postings": sum(map(len, ix.path_post.values())), "defs": sum(map(len, ix.defs)), "def_bytes": sum(len(n.encode()) + 6 for d in ix.defs for *_, n in d), "text": sum(len(t.encode()) for t in ix.texts), "read": read}
    pickle.dump((tables, s, cost), out.open("wb"), protocol=5)
    return f"{name}: {ix.n} chunks, {time.time() - t0:.0f}s, {np.median(spent) * 1000:.0f} ms per query in Python"


def run(typos=True, part=None):
    OUT.mkdir(parents=True, exist_ok=True)
    specs = bench.load_specs()
    jobs = [("t3code", t3.FAIR, [{"repo": "t3code", "id": q["id"], "query": q["query"], "category": q["class"], "targets": q["relevant"]} for q in t3.load_queries()], typos)]
    all_ = bench.load_tasks(specs)
    jobs += [(r, bench.repo_dir(specs[r]), [t for t in all_ if t["repo"] == r], typos) for r in (part or DEV + TEST)]
    with get_context("fork").Pool(4, maxtasksperchild=1) as p:
        for line in p.imap_unordered(one, jobs):
            print(line, flush=True)


class Table(Data):
    """The tables of recipe.py as they are: the candidate set is part of the recipe."""

    def __init__(self, suffix=""):
        from lab import Judge
        self.r, self.cost = {}, {}
        for r in [*DEV, *TEST, "t3code"]:
            f = OUT / f"{r}{suffix}.pkl"
            if f.exists():
                t, s, self.cost[r] = pickle.load(f.open("rb"))
                self.r[r] = (t, s)
        self.j = {r: Judge(s) for r, (_, s) in self.r.items()}


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "run":
        run()
    if cmd == "exact":  # without the typo fallback, tuning repos only
        run(False, DEV)
    if cmd == "freeze":
        d = Table()
        qs = d.queries("dev")
        show("held-out folds", cv(d, qs, FEATURES, gap=recipe.GAP), baseline("all"))
        b = train(d, qs, FEATURES)
        (HERE / "model.json").write_text(json.dumps({"fitted on": "semble dev + t3-dev, same weight", "l2": 1.0, "gap": recipe.GAP, "weights": {f: round(float(x), 2) for f, x in zip(FEATURES, b)}}, indent=1) + "\n")
        print((HERE / "model.json").read_text())
    if cmd == "dev":
        d, exact = Table(), Table("-exact")
        qs = d.queries("dev")
        a = cv(d, qs, FEATURES, gap=recipe.GAP)
        line = lambda n, r: print(f"| {n} | {(m := summary(r))['se']:.4f} | {m['t3_file']:.4f} / {m['t3_span']:.4f} | {J(m):.4f} | " + (" | ".join("{:+.4f} [{:+.4f}, {:+.4f}]".format(*boot(r, a, *c)) for c in (("se", 0), ("t3", 0), ("t3", 1))) if r is not a else " | | ") + " |", flush=True)  # noqa: E731
        print("| variant | semble dev | t3-dev file / span | J | Δ semble | Δ t3 file | Δ t3 span |\n| --- | ---: | ---: | ---: | --- | --- | --- |")
        line("**recipe**", a)
        for f in FEATURES:
            line(f"- {f}", cv(d, qs, [x for x in FEATURES if x != f], gap=recipe.GAP))
        for n, g in (("both models", ("file_vec", "shimmer")), ("def_name and definition first (no definition index)", ("def_name",)), ("all but bm", FEATURES[1:])):
            line(f"- {n}", cv(d, qs, [x for x in FEATURES if x not in g], gap=recipe.GAP, cw={"bm": 1} if g == ("def_name",) else {"bm": 1, "dx": 1}))
        line("- definition first, in the chunk order", cv(d, qs, FEATURES, gap=recipe.GAP, cw={"bm": 1}))
        line("- typo fallback", cv(exact, qs, FEATURES, gap=recipe.GAP))
        for g in (2, 4, 10):
            line(f"gap {g} instead of 3", cv(d, qs, FEATURES, gap=g))
        line("order of BM25F alone, no ranker", {(r, q): d.j[r].score(q, d.r[r][0][q].get("raw", [])) for r, q, _ in qs})
    if cmd == "cost":
        c = Table().cost
        print("| | chunks | files | postings / chunk | path postings / file | terms / chunk | index bytes / chunk | per file | postings read per query, median (p95) | candidate files | bytes of the 64 chunks |\n|" + " --- |" * 11)
        for n, rs in (("63 repos", DEV + TEST), ("t3code", ["t3code"])):
            s = lambda k: sum(c[r][k] for r in rs)  # noqa: B023, E731
            rd = np.array([x for r in rs for x in c[r]["read"]])
            print(f"| {n} | {s('chunks')} | {s('files')} | {s('postings') / s('chunks'):.1f} | {s('path_postings') / s('files'):.1f} | {s('terms') / s('chunks'):.2f} | doc ids {s('doc_bytes') / s('chunks'):.0f} + weights {s('postings') / s('chunks'):.0f} + dictionary {s('dict_bytes') / s('chunks'):.0f} | "
                  f"vector 256 + definitions {s('def_bytes') / s('files'):.0f} + path {3 * s('path_postings') / s('files'):.0f} | {np.median(rd[:, 0]):.0f} ({np.percentile(rd[:, 0], 95):.0f}) | {np.median(rd[:, 2]):.0f} ({np.percentile(rd[:, 2], 95):.0f}) | {np.median(rd[:, 3]):.0f} |")
            print("text bytes / chunk", s("text") / s("chunks"), "definitions in candidate files", np.median(rd[:, 4]), np.percentile(rd[:, 4], 95), "path postings read", np.median(rd[:, 1]))
    if cmd == "subsets":  # every subset that keeps bm: best by J, and the smallest one within .005 of it
        from concurrent.futures import ProcessPoolExecutor
        from itertools import combinations
        d = Table()
        qs = d.queries("dev")
        subs = [("bm", *c) for n in range(len(FEATURES)) for c in combinations(FEATURES[1:], n)]

        def go(i):
            defs = "def_name" in subs[i]
            return summary(cv(d, qs, subs[i], gap=recipe.GAP, cw={"bm": 1, "dx": 1} if defs else {"bm": 1}))
        globals()["go"] = go
        with ProcessPoolExecutor(8, get_context("fork")) as ex:
            res = list(zip(subs, ex.map(go, range(len(subs)), chunksize=8)))
        res.sort(key=lambda r: -J(r[1]))
        best = J(res[0][1])
        row = lambda s, m: print(f"| {len(s)} | {' '.join(s)} | {J(m):.4f} | {m['se']:.4f} | {m['t3_file']:.4f} / {m['t3_span']:.4f} |")  # noqa: E731
        print("| parts | features | J | semble dev | t3-dev file / span |\n| ---: | --- | ---: | ---: | ---: |")
        for s, m in res[:8]:
            row(s, m)
        print("best of each size")
        for n in range(1, len(FEATURES) + 1):
            row(*next(r for r in res if len(r[0]) == n))
        print("best of each size with semble dev over .8567 (within .005 of semble's own .8617)")
        for n in range(3, len(FEATURES) + 1):
            for r in [r for r in res if len(r[0]) == n and r[1]["se"] > 0.8567][:2]:
                row(*r)
    if cmd == "report":
        d, part = Table(), sys.argv[2]  # dev, test, all
        qs, tune = d.queries(part), d.queries("dev")
        w = recipe.model()
        rows = {"semble, default": baseline("default"), "semble, all content": baseline("all")}
        rows["BM25F order, no ranker"] = {(r, q): d.j[r].score(q, d.r[r][0][q].get("raw", [])) for r, q, _ in qs}
        for n, g in (("recipe without both models", ("file_vec", "shimmer")), ("recipe without Shimmer", ("shimmer",)), ("recipe without file vectors", ("file_vec",))):
            f = [x for x in FEATURES if x not in g]
            b = train(d, tune, f)
            rows[n] = evaluate(d, qs, lambda t, f=f, b=b: design(t, f) @ b, gap=recipe.GAP)
        rows["**recipe**"] = evaluate(d, qs, lambda t: design(t, FEATURES) @ np.array([w[x] for x in FEATURES]), gap=recipe.GAP)
        rows = {n: {(r, q): x[r, q] for r, q, _ in qs} for n, x in rows.items()}
        me = rows["**recipe**"]
        print(f"part: {part}, {sum(r != 't3code' for r, _ in me)} + {sum(r == 't3code' for r, _ in me)} queries")
        print("| | semble set NDCG@10 | success@1 | t3code file NDCG@10 | success@1 | t3code span NDCG@10 | success@1 | lines top 5 | r100L |\n| --- |" + " ---: |" * 8)
        for n, r in rows.items():
            m = summary(r)
            print(f"| {n} | {m['se']:.4f} | {m['se_s1']:.3f} | {m['t3_file']:.4f} | {m['t3_file_s1']:.3f} | {m['t3_span']:.4f} | {m['t3_span_s1']:.3f} | {m['lines5']:.0f} | {m['r100L']:.3f} |")
        cols = (("semble set NDCG", "se", 0), ("success@1", "se", 1), ("t3 file NDCG", "t3", 0), ("t3 file s@1", "t3", 2), ("t3 span NDCG", "t3", 1), ("t3 span s@1", "t3", 3), ("lines", "t3", 4), ("r100L", "t3", 5))
        for base in ("semble, default", "semble, all content"):
            print(f"\n| difference to {base} | " + " | ".join(c for c, *_ in cols) + " |\n| --- |" + " --- |" * len(cols))
            for n, r in rows.items():
                if n != base:
                    print(f"| {n} | " + " | ".join(("{:+.0f} [{:+.0f}, {:+.0f}]" if c == 4 and s == "t3" else "{:+.3f} [{:+.3f}, {:+.3f}]").format(*boot(r, rows[base], s, c)) for _, s, c in cols) + " |")
        B, D, raw = rows["semble, all content"], rows["semble, default"], rows["BM25F order, no ranker"]
        cat = lambda k: d.r[k[0]][1].c.tasks[k[1]]["category"]  # noqa: E731
        print("\n| t3code class | n | semble default file / span | semble all | BM25F order | recipe | difference to semble all, file |\n| --- | ---: | --- | --- | --- | --- | --- |")
        for c in sorted({cat(k) for k in me if k[0] == "t3code"}):
            ks = [k for k in me if k[0] == "t3code" and cat(k) == c]
            f = lambda r: " / ".join(f"{np.mean([r[k][i] for k in ks]):.3f}" for i in (0, 1))  # noqa: B023, E731
            print(f"| {c} | {len(ks)} | {f(D)} | {f(B)} | {f(raw)} | {f(me)} | " + "{:+.3f} [{:+.3f}, {:+.3f}] |".format(*boot({k: me[k] for k in ks}, B, "t3", 0)))
        print("\n| semble category | n | semble default | recipe |\n| --- | ---: | ---: | ---: |")
        for c in ("symbol", "semantic", "architecture"):
            ks = [k for k in me if k[0] != "t3code" and cat(k) == c]
            print(f"| {c} | {len(ks)} | {np.mean([D[k][0] for k in ks]):.3f} | {np.mean([me[k][0] for k in ks]):.3f} |")
        lang = {n: x["language"] for n, x in bench.load_specs().items()}
        print("\n| language | repos | semble default | semble all | recipe |\n| --- | ---: | ---: | ---: | ---: |")
        for l in sorted({lang[r] for r, _ in me if r != "t3code"}):
            rs = sorted({r for r, _ in me if r != "t3code" and lang[r] == l})
            f = lambda x: f"{np.mean([np.mean([x[k][0] for k in x if k[0] == r]) for r in rs]):.3f}"  # noqa: B023, E731
            print(f"| {l} | {len(rs)} | {f(D)} | {f(B)} | {f(me)} |")
    if cmd == "lists":  # top 10 of every query, and proof that the fast path here is recipe.py's own ranking
        from fit import order
        d, w = Table(), np.array([recipe.model()[x] for x in FEATURES])
        out = {}
        for r, (ts, s) in d.r.items():
            for q, t in enumerate(ts):
                ids = order(t, design(t, FEATURES) @ w, gap=recipe.GAP) if t["files"] else []
                out[f"{r}/{s.c.tasks[q].get('id', q)}"] = {"query": s.c.tasks[q]["query"], "hits": d.j[r].hits(ids)}
        (CACHE / "recipe-top10.json").write_text(json.dumps(out))
        specs = bench.load_specs()
        for r in ("flask", "gin", "axios", "t3code"):
            ix = pickle.load((OUT / "t3code.index").open("rb")) if r == "t3code" else recipe.Index.from_dir(bench.repo_dir(specs[r]))
            bad = 0
            for q, t in enumerate(d.r[r][1].c.tasks):
                a, b = [{k: h[k] for k in ("path", "start_line", "end_line")} for h in ix.search(t["query"])], out[f"{r}/{t.get('id', q)}"]["hits"]
                bad += a != b
            print(r, len(d.r[r][1].c.tasks), "queries, lists that differ from Index.search:", bad)
    if cmd == "parts":  # what each part is worth on the held-out halves; a reading, not a choice
        d = Table()
        tune, w = d.queries("dev"), recipe.model()
        for part in ("test", "all"):
            qs = d.queries(part)
            me = evaluate(d, qs, lambda t: design(t, FEATURES) @ np.array([w[x] for x in FEATURES]), gap=recipe.GAP)
            print(f"\n{part}: variant minus recipe\n\n| without | semble set | t3code file | t3code span |\n| --- | --- | --- | --- |")
            for g in [*((x,) for x in FEATURES), ("file_vec", "shimmer")]:
                f = [x for x in FEATURES if x not in g]
                b = train(d, tune, f)
                r = evaluate(d, qs, lambda t, f=f, b=b: design(t, f) @ b, gap=recipe.GAP)
                print(f"| {' + '.join(g)} | " + " | ".join("{:+.4f} [{:+.4f}, {:+.4f}]".format(*boot(r, me, *c)) for c in (("se", 0), ("t3", 0), ("t3", 1))) + " |", flush=True)
