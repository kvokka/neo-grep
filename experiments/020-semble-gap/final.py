"""recipe.py on both benchmarks, on the pickled indexes of build.py. From experiments/bench:

  flock ../_cache/heavy.lock ... final.py run dev     # candidates of the tuning repos and t3code; then `run test`, once
  ... final.py freeze                                 # fit on the tuning halves, write model.json
  ... final.py dev                                    # ablation, held-out folds
  ... final.py report test | all | dev                # tables; final.py lists: the top 10 of every query
"""
import json
import pickle
import random
import sys
from multiprocessing import get_context

import numpy as np
from build import Lab  # noqa: F401  the pickles name it
from fitlab import HEAD, Table, baseline, boot, cv, fit, line, summary
from common import CACHE, DEV, HERE, TEST, Slim, bench, r17, t3, t3dev
from features import shorten

import recipe
from recipe import FEATURES, GATED

TAB = "final"
FIT = {"l2": 0.1, "t3w": 0.6}  # chosen on the tuning halves
GAP = 3.0


def load(name):
    ix = pickle.load((CACHE / "index" / f"{name}.pkl").open("rb"))
    ix.__class__ = recipe.Index
    return ix.extend()


def one(a):
    name, tasks = a
    ix = load("t3code" if name == "t3short" else name)
    if name == "t3short":
        tasks = [t | {"query": shorten(ix, t["query"])} for t in tasks]
    s = Slim()
    s.paths, s.keep, s.n, s.nf = ix.paths, np.ones(len(ix.paths), bool), ix.n, len(ix.paths)
    s.file, s.start, s.end = ix.chunk_file, np.array([c[1] for c in ix.chunks]), np.array([c[2] for c in ix.chunks])
    s.c = Slim()
    s.c.tasks, s.c.name = tasks, name.replace("t3short", "t3code")
    out = []
    for t in tasks:
        c = ix.candidates(t["query"])
        chunks = []
        for f in c["files"]:
            a_, b_ = ix.first[f], ix.first[f + 1]
            v = c["score"][a_:b_] / c["score"][a_:b_].max()
            dx = np.zeros(b_ - a_)
            for at in c["exact"].get(f, ()):
                dx[(s.start[a_:b_] <= at) & (at <= s.end[a_:b_])] = 1
            top = np.argsort(-(v + dx), kind="stable")[:10]
            top = top[v[top] + dx[top] > 0]
            chunks.append({"id": a_ + top, "bm": v[top], "dx": dx[top]})
        out.append({"files": c["files"], "names": list(FEATURES), "X": np.array([[r[x] for x in FEATURES] for r in c["rows"]], np.float32), "chunks": chunks, "gate": {"gate": c["gate"]}})
    pickle.dump((out, s), (CACHE / TAB / f"{name}.pkl").open("wb"), protocol=5)
    return name


def run(part):
    (CACHE / TAB).mkdir(exist_ok=True)
    all_ = bench.load_tasks(bench.load_specs())
    jobs = [(r, [t for t in all_ if t["repo"] == r]) for r in (DEV if part == "dev" else TEST)]
    if part == "dev":
        t3q = [{"repo": "t3code", "id": q["id"], "query": q["query"], "category": q["class"], "targets": q["relevant"]} for q in t3.load_queries()]
        jobs = [("t3code", t3q), ("t3short", [t for t in t3q if t3dev(t["id"])]), *jobs]
    with get_context("fork").Pool(4, maxtasksperchild=1) as p:
        print(*p.imap_unordered(one, jobs))


def weights():
    return np.array([recipe.model()[f] for f in FEATURES])


def lists017(d):
    """The stored top 10 of recipe 017, scored by the same judge."""
    old, specs = json.loads((CACHE.parent / "017" / "recipe-top10.json").read_text()), {}
    for r in d.r:
        for q, t in enumerate(d.r[r][1].c.tasks if r != "t3short" else []):
            h = old[f"{r}/{t.get('id', q)}"]["hits"]
            if r == "t3code":
                m = t3.score(h, t["targets"])
                specs[r, q] = (m["file"]["ndcg10"], m["span"]["ndcg10"], m["file"]["s1"], m["span"]["s1"], m["lines5"], m["span"]["r100L"], m["span"]["cov5"])
            else:
                specs[r, q] = (bench.score_query(h, t["targets"])[0], float(bench.score_query(h[:1], t["targets"], 1)[2] > 0))
    return specs


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "run":
        run(sys.argv[2])
    if cmd == "freeze":
        d = Table(tab=TAB)
        b = fit.train(d, [(r, q, w * (FIT["t3w"] if r == "t3code" else 1)) for r, q, w in d.queries("dev")], FEATURES, FIT["l2"])
        (HERE / "model.json").write_text(json.dumps({"fitted on": "semble dev + t3-dev, t3-dev weighs 0.6", "l2": FIT["l2"], "gap": GAP, "weights": {f: round(float(x), 2) for f, x in zip(FEATURES, b)}}, indent=1) + "\n")
        print((HERE / "model.json").read_text())
    if cmd == "dev":
        d = Table(tab=TAB)
        qs = d.queries("dev")
        F = list(FEATURES)
        a = cv(d, qs, F, **FIT)
        print(HEAD + "   (change against 017)")
        old = cv(d, qs, list(r17.FEATURES))
        line("017's features and fit, new candidates", old)
        line("020", a, old)
        print("change against 020")
        blink = {"file_vec", "path_vec"}
        for n, g in [*((f, {f}) for f in F), ("all gated", set(GATED)), ("both models", blink | {"shimmer"}), ("file_vec + path_vec, no 16 MB table", blink)]:
            line("- " + n, cv(d, qs, [f for f in F if f not in g], **FIT), a)
    if cmd == "report":
        part = sys.argv[2]
        d = Table((*DEV, *TEST, "t3code"), tab=TAB)
        qs, tune = d.queries(part), d.queries("dev")
        rows = {"semble, default": baseline("default"), "semble, all content": baseline("all"), "recipe 017": lists017(d)}
        F = [f for f in FEATURES if f not in ("file_vec", "path_vec")]
        b = fit.train(d, [(r, q, w * (FIT["t3w"] if r == "t3code" else 1)) for r, q, w in tune], F, FIT["l2"])
        rows["020 without the 16 MB table"] = fit.evaluate(d, qs, lambda t: fit.design(t, F) @ b, gap=GAP)
        rows["**020**"] = fit.evaluate(d, qs, lambda t: fit.design(t, FEATURES) @ weights(), gap=GAP)
        rows = {n: {(r, q): x[r, q] for r, q, _ in qs} for n, x in rows.items()}
        me = rows["**020**"]
        print(f"part: {part}, {sum(r != 't3code' for r, _ in me)} + {sum(r == 't3code' for r, _ in me)} queries")
        print("| | semble set NDCG@10 | success@1 | t3code file NDCG@10 | success@1 | t3code span NDCG@10 | success@1 | lines top 5 | r100L |\n| --- |" + " ---: |" * 8)
        for n, r in rows.items():
            m = summary(r)
            print(f"| {n} | {m['se']:.4f} | {m['se_s1']:.3f} | {m['t3_file']:.4f} | {m['t3_file_s1']:.3f} | {m['t3_span']:.4f} | {m['t3_span_s1']:.3f} | {m['lines5']:.0f} | {m['r100L']:.3f} |")
        cols = (("se", 0), ("se", 1), ("t3", 0), ("t3", 2), ("t3", 1), ("t3", 3), ("t3", 4), ("t3", 5))
        for n in ("semble, default", "semble, all content", "recipe 017"):
            print(f"| *020 - {n}* | " + " | ".join(("{:+.0f} [{:+.0f}, {:+.0f}]" if c == 4 else "{:+.3f} [{:+.3f}, {:+.3f}]").format(*boot(me, rows[n], s, c)) for s, c in cols) + " |")
        D, B, O = rows["semble, default"], rows["semble, all content"], rows["recipe 017"]
        cat = lambda k: d.r[k[0]][1].c.tasks[k[1]]["category"]  # noqa: E731
        cell = lambda r, ks, n=2: " / ".join(f"{np.mean([r[k][i] for k in ks]):.3f}" for i in range(n))  # noqa: E731
        print("\n| t3code class, file / span | n | semble default | semble all | 017 | 020 |\n| --- | ---: | --- | --- | --- | --- |")
        for c in sorted({cat(k) for k in me if k[0] == "t3code"}):
            ks = [k for k in me if k[0] == "t3code" and cat(k) == c]
            print(f"| {c} | {len(ks)} | " + " | ".join(cell(x, ks) for x in (D, B, O, me)) + " |")
        print("\n| semble category | n | semble default | 017 | 020 | 020 - semble default |\n| --- | ---: | ---: | ---: | ---: | --- |")
        for c in ("symbol", "semantic", "architecture"):
            ks = [k for k in me if k[0] != "t3code" and cat(k) == c]
            x = np.array([me[k][0] - D[k][0] for k in ks])
            s = x[np.random.default_rng(0).integers(0, len(x), (10000, len(x)))].mean(1)
            print(f"| {c} | {len(ks)} | " + " | ".join(cell(r, ks, 1) for r in (D, O, me)) + " | {:+.3f} [{:+.3f}, {:+.3f}] |".format(x.mean(), *np.percentile(s, [2.5, 97.5])))
        lang = {n: x["language"] for n, x in bench.load_specs().items()}
        print("\n| language | repos | semble default | semble all | 017 | 020 |\n| --- | ---: | ---: | ---: | ---: | ---: |")
        for l in sorted({lang[r] for r, _ in me if r != "t3code"}):
            rs = sorted({r for r, _ in me if r != "t3code" and lang[r] == l})
            f = lambda x: f"{np.mean([np.mean([x[k][0] for k in x if k[0] == r]) for r in rs]):.3f}"  # noqa: B023, E731
            print(f"| {l} | {len(rs)} | {f(D)} | {f(B)} | {f(O)} | {f(me)} |")
    if cmd == "lists":
        d, out = Table((*DEV, *TEST, "t3code"), tab=TAB), {}
        for r, (ts, s) in d.r.items():
            for q, t in enumerate(ts):
                out[f"{r}/{s.c.tasks[q].get('id', q)}"] = {"query": s.c.tasks[q]["query"], "hits": d.j[r].hits(fit.order(t, fit.design(t, FEATURES) @ weights(), gap=GAP))}
        (CACHE / "recipe-top10.json").write_text(json.dumps(out))
        for r in ("flask", "gin", "axios", "cobra"):  # proof that the tables and Index.search give the same lists, from the files on disk
            ix = recipe.Index.from_dir(bench.repo_dir(bench.load_specs()[r]))
            print(r, "lists that differ from Index.search:", sum([{k: h[k] for k in ("path", "start_line", "end_line")} for h in ix.search(t["query"])] != out[f"{r}/{q}"]["hits"] for q, t in enumerate(d.r[r][1].c.tasks)))
        ix, ts = load("t3code"), d.r["t3code"][1].c.tasks
        print("t3code", sum([{k: h[k] for k in ("path", "start_line", "end_line")} for h in ix.search(t["query"])] != out[f"t3code/{t['id']}"]["hits"] for t in random.Random(0).sample(ts, 60)), "of 60")
        print(len(out), "lists")
