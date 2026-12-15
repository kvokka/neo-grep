"""recipe.py on the tuning halves and on changed queries and trees. From experiments/bench; * = in `flock ../_cache/heavy.lock`:

  final.py run *      tables of the tuning halves with the features of recipe.py
  final.py freeze     the six new weights on top of 017's, to model.json
  final.py dev        the cross-validated tables
  final.py change *   the check for a benchmark detector: other queries, other roots (tables and semble's lists), then `final.py changed`
  final.py lists      top 10 of every tuning query, to _cache/024/recipe-top10.json, checked against Index.search
"""
import json
import pickle
import random
import re
import sys
from multiprocessing import get_context

import kit  # noqa: F401  import path
import numpy as np
from build import Lab  # noqa: F401  the pickles name it
from common import DEV, Judge, Slim, bench, t3, t3dev
from features import shorten
from kit import CACHE, CATS, CLASSES, F17, HERE, Table, baseline, boot, cat, fit, summary, train_on

import recipe
from recipe import FEATURES, GATED

NEW = ["ex_func", *(f + "*gate" for f in GATED)]
ALL = [*F17, *NEW]
OLD = ["ex_func", *(f + "*idf" for f in GATED)]  # 020 on the same tables
W17 = [1.24, 2.68, 3.43, 2.54, 2.65, 2.12, -3.88]  # 017's model.json, in the order of F17
SPECS = bench.load_specs()


def load(name):
    ix = pickle.load((CACHE.parent / "020" / "index" / f"{name}.pkl").open("rb"))
    ix.__class__ = recipe.Index
    return ix.extend()


def dev_tasks():
    out = {r: [] for r in DEV}
    for t in bench.load_tasks(SPECS):
        if t["repo"] in out:
            out[t["repo"]].append(t)
    out["t3code"] = [{"repo": "t3code", "id": q["id"], "query": q["query"], "category": q["class"], "targets": q["relevant"]} for q in t3.load_queries() if t3dev(q["id"])]
    return out


def table(ix, tasks, name):
    """The file that fitlab.Table reads: X without the gate, the gate next to it."""
    s = Slim()
    s.paths, s.keep, s.n, s.nf = ix.paths, np.ones(len(ix.paths), bool), ix.n, len(ix.paths)
    s.file, s.start, s.end = ix.chunk_file, np.array([c[1] for c in ix.chunks]), np.array([c[2] for c in ix.chunks])
    s.c = Slim()
    s.c.tasks, s.c.name = tasks, name
    out = []
    for t in tasks:
        c = recipe.r20.Index.candidates(ix, t["query"])
        if c is None:
            out.append({"files": [], "names": list(FEATURES), "X": np.zeros((0, len(FEATURES)), np.float32), "chunks": [], "gate": {"gate": 0, "idf": 0, "said": 0, "one definition": False}})
            continue
        chunks = []
        for f in c["files"]:
            a, b = ix.first[f], ix.first[f + 1]
            v = c["score"][a:b] / c["score"][a:b].max()
            dx = np.zeros(b - a)
            for at in c["exact"].get(f, ()):
                dx[(s.start[a:b] <= at) & (at <= s.end[a:b])] = 1
            top = np.argsort(-(v + dx), kind="stable")[:10]
            top = top[v[top] + dx[top] > 0]
            chunks.append({"id": a + top, "bm": v[top], "dx": dx[top]})
        out.append({"files": c["files"], "names": list(FEATURES), "X": np.array([[r[x] for x in FEATURES] for r in c["rows"]], np.float32), "chunks": chunks,
                    "gate": ix.gate(t["query"], c)})
    return out, s


def one(a):
    name, tasks = a
    (CACHE / "final" / f"{name}.pkl").write_bytes(pickle.dumps(table(load(name), tasks, name), protocol=5))
    return name


class Final(Table):
    def __init__(self, where="final", repos=(*DEV, "t3code")):
        self.r = {r: pickle.load((CACHE / where / f"{r}.pkl").open("rb")) for r in repos}
        self.j = {r: Judge(s) for r, (_, s) in self.r.items()}


# ---------------------------------------------------------------- the check: the same labels, other queries and other trees

IDENT = re.compile(r"\w*[a-z0-9][A-Z]\w*|\w+_\w+|[A-Z][a-z]+[A-Z]\w*")
ASK = {"symbol": "where is {} defined and what does it do", "config-error": "which part of the code is responsible for {} and how does it handle it"}


def semble(root, tasks, every):
    s = t3.ADAPTERS["semble-all" if every else "semble"]()
    return [s(root, t["query"], 10) for t in tasks]


def changed_one(a):
    kind, name, root, tasks, every = a
    if root is None:
        ix, root = load(name), t3.FAIR if name == "t3code" else bench.repo_dir(SPECS[name])
    else:
        ix = recipe.Index.from_dir(root).extend()
    if kind == "short":
        tasks = [t | {"query": shorten(ix, t["query"])} for t in tasks]
    f = CACHE / "changed" / f"{kind}--{name}--{root.name if kind == 'subtree' else ''}{hash_(root)}.pkl"
    f.write_bytes(pickle.dumps((kind, name, *table(ix, tasks, name), semble(root, tasks, every)), protocol=5))
    return f"{kind} {name} {len(tasks)} queries, {len(ix.paths)} files"


def hash_(p):
    import hashlib
    return hashlib.sha1(str(p).encode()).hexdigest()[:8]


def changes():
    tasks, jobs = dev_tasks(), []
    src = {r: [t | {"src": (r, q)} for q, t in enumerate(ts)] for r, ts in tasks.items()}
    for r in DEV:
        ids = [t | {"query": m.group()} for t in src[r] if " " in t["query"] and (m := IDENT.search(t["query"]))]
        if ids:
            jobs.append(("identifier", r, None, ids, False))
        sub = SPECS[r].get("benchmark_root")
        if sub:
            jobs.append(("whole repository", r, bench.REPOS_DIR / r, [t | {"targets": [x | {"path": f"{sub}/{x['path']}"} if not x["path"].startswith(sub + "/") else x for x in t["targets"]]} for t in src[r]], False))
    jobs.append(("question", "t3code", None, [t | {"query": ASK[t["category"]].format(t["query"])} for t in src["t3code"] if t["category"] in ASK], True))
    jobs.append(("short", "t3code", None, src["t3code"], True))
    roots = {}
    for t in src["t3code"]:
        p = [x["path"].split("/")[:-1] for x in t["targets"]]
        for n in (3, 2):  # apps/web/src, else apps/web
            if len({tuple(x[:n]) for x in p}) == 1 and len(p[0]) >= n and (n == 2 or p[0][2] == "src"):
                roots.setdefault("/".join(p[0][:n]), []).append(t)
                break
    for root, ts in roots.items():
        jobs.append(("subtree", "t3code", t3.FAIR / root, [t | {"targets": [x | {"path": x["path"][len(root) + 1:]} for x in t["targets"]]} for t in ts], True))
    return jobs


# ---------------------------------------------------------------- weights


def weights(d0, d, qs):
    """(017, 020, 024) fitted on the queries qs, each as it was made. 024: 017's weights, then the six on top."""
    a = fit.train(d0, qs, F17)
    w = [(r, q, x * (0.6 if r == "t3code" else 1)) for r, q, x in qs]
    return {"017": (F17, a), "020": ([*F17, *OLD], fit.train(d, w, [*F17, *OLD], 0.1)), "024": (ALL, np.concatenate([a, train_on(d, w, NEW, a, 0.1)]))}


def by_fold(d0, d, qs):
    f = fit.folds(qs)
    ws = [weights(d0, d, [x for x, i in zip(qs, f) if i != k]) for k in range(f.max() + 1)]
    return {(r, q): ws[i] for (r, q, _), i in zip(qs, f)}


def cell(x):
    return "{:+.3f} [{:+.3f}, {:+.3f}]".format(*x)


def mean_ci(y):
    y = np.asarray(y, float)
    s = y[np.random.default_rng(0).integers(0, len(y), (10000, len(y)))].mean(1)
    return (y.mean(), *np.percentile(s, [2.5, 97.5]))


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "run":
        (CACHE / "final").mkdir(parents=True, exist_ok=True)
        with get_context("fork").Pool(4, maxtasksperchild=1) as p:
            print(*p.imap_unordered(one, sorted(dev_tasks().items(), key=lambda x: x[0] != "t3code")))
    if cmd == "freeze":
        d = Final()
        qs = [(r, q, w * (0.6 if r == "t3code" else 1)) for r, q, w in d.queries("dev")]
        b = [*W17, *train_on(d, qs, NEW, np.array(W17), 0.1).round(2)]
        (HERE / "model.json").write_text(json.dumps({"fitted on": "semble dev + t3-dev, t3-dev weighs 0.6; the first seven are 017's and were held", "l2": 0.1, "gap": 3.0, "said": recipe.SAID, "idf": recipe.IDF,
                                                     "weights": {f: float(x) for f, x in zip(FEATURES, b)}}, indent=1) + "\n")
        print((HERE / "model.json").read_text())
    if cmd in ("dev", "changed"):
        d0, d = Table((*DEV, "t3code"), tab="tab-0-0"), Final()
        # tab-0-0 has all 240 queries of t3code; both tables are read by the place in the tuning half
        ids = [q for q, t in enumerate(d0.r["t3code"][1].c.tasks) if t3dev(t["id"])]
        d0.r["t3code"] = ([d0.r["t3code"][0][q] for q in ids], d0.r["t3code"][1])
        d0.r["t3code"][1].c.tasks = d.r["t3code"][1].c.tasks
        d0.j["t3code"] = Judge(d0.r["t3code"][1])
        qs = d.queries("dev")
        ws = by_fold(d0, d, qs)
        pick = lambda w, n: w[n][1] if n != "017" else w["017"][1]  # noqa: E731
    if cmd == "dev":
        S = {}
        for n, which in (("semble, default", "default"), ("semble, all content", "all")):
            x = baseline(which)
            S[n] = {(r, q): x[r, ids[q] if r == "t3code" else q] for r, q, _ in qs}
        rows = dict(S)
        for n in ("017", "020", "024"):
            dd = d0 if n == "017" else d
            rows[n] = {(r, q): dd.j[r].score(q, fit.order(dd.r[r][0][q], fit.design(dd.r[r][0][q], ws[r, q][n][0]) @ ws[r, q][n][1], gap=3.0)) for r, q, _ in qs}
        print("| tuning halves, held-out folds | semble set | success@1 | t3code file | success@1 | t3code span | success@1 | lines top 5 | r100L |\n| --- |" + " ---: |" * 8)
        for n, r in rows.items():
            m = summary(r)
            print(f"| {n} | {m['se']:.4f} | {m['se_s1']:.3f} | {m['t3_file']:.4f} | {m['t3_file_s1']:.3f} | {m['t3_span']:.4f} | {m['t3_span_s1']:.3f} | {m['lines5']:.0f} | {m['r100L']:.3f} |")
        for n in ("semble, default", "semble, all content", "017", "020"):
            print(f"| *024 - {n}* | " + " | ".join(cell(boot(rows["024"], rows[n], s, c)) if c != 4 else "{:+.0f}".format(boot(rows["024"], rows[n], s, c)[0]) for s, c in (("se", 0), ("se", 1), ("t3", 0), ("t3", 2), ("t3", 1), ("t3", 3), ("t3", 4), ("t3", 5))) + " |")
        for t3_, names in ((True, CLASSES), (False, CATS)):
            print("\n| " + ("t3code class, file / span" if t3_ else "semble category") + " | n | " + " | ".join(rows) + " | 024 - 017 |\n| --- | ---: |" + " --- |" * (len(rows) + 1))
            for c in names:
                ks = [(r, q) for r, q, _ in qs if (r == "t3code") == t3_ and cat(d, (r, q)) == c]
                v = lambda r, i: f"{np.mean([r[k][i] for k in ks]):.3f}"  # noqa: B023, E731
                print(f"| {c} | {len(ks)} | " + " | ".join(v(r, 0) + (" / " + v(r, 1) if t3_ else "") for r in rows.values()) + " | " + cell(mean_ci([rows["024"][k][0] - rows["017"][k][0] for k in ks])) + " |")
        lang = {n: x["language"] for n, x in SPECS.items()}
        print("\n| language | semble | 017 | 020 | 024 |\n| --- | ---: | ---: | ---: | ---: |")
        for l in sorted({lang[r] for r in DEV}):
            rs = [r for r in DEV if lang[r] == l]
            print(f"| {l} | " + " | ".join(f"{np.mean([np.mean([x[k][0] for k in x if k[0] == r]) for r in rs]):.3f}" for x in (rows["semble, default"], rows["017"], rows["020"], rows["024"])) + " |")
        g = {s: [d.r[r][0][q]["gate"] for r, q, _ in qs if (r == "t3code") == s] for s in (False, True)}
        for s, v in g.items():
            print("t3code" if s else "semble", "gate: mean {:.2f}, 020's mean {:.2f}; shut by the text {:.0%}, by one definition {:.0%}, by the idf sum {:.0%}".format(
                np.mean([x["gate"] for x in v]), np.mean([x["idf"] for x in v]), np.mean([x["said"] >= recipe.SAID for x in v]), np.mean([x["one definition"] for x in v]), np.mean([x["idf"] == 0 for x in v])))
    if cmd == "change":
        (CACHE / "changed").mkdir(parents=True, exist_ok=True)
        with get_context("fork").Pool(2, maxtasksperchild=1) as p:
            for x in p.imap_unordered(changed_one, changes()):
                print(x, flush=True)
    if cmd == "changed":
        got = {}
        for f in sorted((CACHE / "changed").glob("*.pkl")):
            kind, name, ts, s, sem = pickle.loads(f.read_bytes())
            j = Judge(s)
            for q, (t, h) in enumerate(zip(ts, sem)):
                T, res = s.c.tasks[q], {}
                for n in ("017", "020", "024"):
                    feats, b = ws[tuple(T["src"])][n]
                    res[n] = j.score(q, fit.order(t, fit.design(t, feats) @ b, gap=3.0))[:2] if t["files"] else (0.0, 0.0)
                m = t3.score(h, T["targets"]) if name == "t3code" else None
                res["semble"] = (m["file"]["ndcg10"], m["span"]["ndcg10"]) if m else (bench.score_query(h, T["targets"])[0], 0)
                got.setdefault(kind, {})[(*T["src"], T["query"])] = (T, t["gate"], res)
        base = {}
        for kind, rows in got.items():
            big = next(iter(rows))[0] == "t3code"
            col = (0, 1) if big else (0,)
            f = lambda n: " / ".join(f"{np.mean([x[2][n][c] for x in rows.values()]):.3f}" for c in col)  # noqa: B023, E731
            dif = lambda a, b: cell(mean_ci([x[2][a][0] - x[2][b][0] for x in rows.values()]))  # noqa: B023, E731
            print(f"| {kind} | {len(rows)} | {np.mean([x[1]['gate'] for x in rows.values()]):.2f} | {f('semble')} | {f('017')} | {f('020')} | {f('024')} | {dif('024', '017')} | {dif('024', 'semble')} |")
    if cmd == "lists":
        d, out = Final(), {}
        b = np.array([recipe.model()[f] for f in FEATURES])
        for r, (ts, s) in d.r.items():
            for q, t in enumerate(ts):
                out[f"{r}/{s.c.tasks[q].get('id', q)}"] = {"query": s.c.tasks[q]["query"], "gate": t["gate"]["gate"], "hits": d.j[r].hits(fit.order(t, fit.design(t, ALL) @ b, gap=3.0))}
        (CACHE / "recipe-top10.json").write_text(json.dumps(out))
        for r, n in (("flask", 99), ("gin", 99), ("axios", 99), ("t3code", 40)):
            ix = load(r)
            qs = list(enumerate(d.r[r][1].c.tasks))
            qs = random.Random(0).sample(qs, min(n, len(qs)))
            print(r, len(qs), "lists that differ from Index.search:", sum([{k: h[k] for k in ("path", "start_line", "end_line")} for h in ix.search(t["query"])] != out[f"{r}/{t.get('id', q)}"]["hits"] for q, t in qs))
        print(len(out), "lists")
