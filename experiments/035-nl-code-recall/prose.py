"""Variants for questions in plain words, on the tables of table.py. Shared: load, ranked, evaluate, show."""
import pickle
import sys
from functools import cache

from lab import *  # noqa: F403

NEW = ("bm", "shim", "dense", "head", "path", "idf")


def is_prose(q):
    return len(q["query"].split()) >= 6 and not q["wanted"]


@cache
def load(dump):
    """[(repo, query)] of the questions in plain words only: a variant does not touch the others."""
    out = []
    for p in sorted((CACHE / "tab" / dump).glob("*.pkl")):
        d = pickle.load(p.open("rb"))
        for o in d["queries"]:
            if is_prose(o["q"]) and len(o["files"]):
                o["meta"], o["repo"], o["starts"] = d["meta"], d["name"], np.searchsorted(o["place"], np.arange(len(o["files"])))
                o["n"] = np.bincount(o["place"], minlength=len(o["files"]))
                out.append(o)
    return out


def best_of(o, v):
    out = np.full(len(o["files"]), -1.0)
    np.maximum.at(out, o["place"], v)
    return out


def pick(v, k):
    """The k best positions, best first."""
    return np.argsort(-v, kind="stable")[:k]


def features(o, pool=(), texts=64, text_lists=("bm",), bm_chunks=POOL, bm_files=FILE_POOL):
    """(places of the candidate files, their 13 features and what is new). pool: ((list, files), ..) that join."""
    s = o["s"]
    key = (pool, texts, text_lists, bm_chunks, bm_files)
    kept = o.setdefault("kept", {})
    if key in kept:
        return kept[key]
    bests = {n: best_of(o, s[n]) for n in NEW}
    order = pick(s["bm"], max(bm_chunks, texts))
    order = order[s["bm"][order] > 0]
    tops = pick(bests["bm"], bm_files)
    files = [o["place"][order[:bm_chunks]], tops[bests["bm"][tops] > 0]]
    cos = o["x"][:, F["file_vec"]]
    files += [pick(cos if n == "file" else bests[n], k) for n, k in pool]
    files = np.unique(np.concatenate(files)).astype(int)
    x = o["x"][files].copy()
    read = np.unique(np.concatenate([pick(s[n], texts) if n != "bm" else order[:texts] for n in text_lists]))
    read = read[np.isin(o["place"][read], files)]
    shim, dense = np.zeros(len(o["files"])), np.full(len(o["files"]), np.nan)
    np.maximum.at(shim, o["place"][read], s["shim"][read] / max(s["shim"][read].max(initial=0), 1e-9))
    np.fmax.at(dense, o["place"][read], s["head"][read])
    x[:, F["shimmer"]] = shim[files]
    for f in ("file_vec", "path_vec"):
        x[:, F[f]] = scaled(x[:, F[f]])
    x[:, 8:] *= 0.0 if o["q"]["said"] >= SAID else o["q"]["gate"]
    few = np.nan_to_num(dense[files], nan=np.nanmin(dense[files]) if np.isfinite(dense[files]).any() else 0.0)
    all_shim = bests["shim"][files] / max(bests["shim"][files].max(), 1e-9)
    more = np.column_stack([scaled(few), all_shim] + [scaled(bests[n][files]) for n in ("dense", "head", "path", "idf")])
    kept[key] = files, np.column_stack([x, more])
    return kept[key]


MORE = {n: 13 + i for i, n in enumerate(("few", "allshim", "dense", "head", "path", "idf"))}


def ranked(o, files, value, share=None, gap=3.0, k=10):
    """As Search::rank for a query that wants no definition. share(o): the scores that order the chunks of a file."""
    s = o["s"]["bm"] if share is None else share(o)
    items = []
    for n, j in enumerate(np.argsort(-value, kind="stable")[:k]):
        f = files[j]
        a = o["starts"][f]
        v = s[a : a + o["n"][f]]
        for m, c in enumerate(np.argsort(-v, kind="stable")[: k + 4]):
            if v[c] > 0:
                items.append((value[j] - gap * m, n, m, f, int(c)))
    items.sort(key=lambda t: (-t[0], t[1], t[2]))
    meta = {f: o["meta"][o["files"][f]] for f in {t[3] for t in items}}
    return [{**h, "path": meta[h["path"]][0]} for h in l31.hits({f: (None, m[1], None) for f, m in meta.items()}, [(f, c, v) for v, _, _, f, c in items], k, l31.CONTEXT)]


def scores(o, hits):
    t = o["task"]
    if "relevant" in t or "grade" in t["targets"][0]:
        s = t3.score(hits, t.get("relevant") or t["targets"])
        return s["file"]["ndcg10"], s["span"]["ndcg10"], s["span"]["r100L"]
    return (bench.score_query(hits, t["targets"])[0],) * 3


def evaluate(queries, weights=None, share=None, gap=3.0, **kw):
    """weights: {name of a feature: more weight}"""
    w = np.concatenate([WEIGHTS, np.zeros(len(MORE))])
    for n, v in (weights or {}).items():
        w[MORE[n] if n in MORE else F[n]] += v
    out = []
    for o in queries:
        files, x = features(o, **kw)
        out.append(scores(o, ranked(o, files, x @ w, share, gap)))
    return np.array(out)


def groups(queries):
    """Name of a set -> which of the queries. Probes: t3code, the larger dev repositories from their root, and the small trees of semble's benchmark."""
    c, repo = np.array([o["class"] for o in queries]), np.array([o["repo"] for o in queries])
    t3c, whole = repo == "t3code", np.char.startswith(repo, "whole")
    if (c == "probe").all():
        low = np.array([o["task"]["overlap"] for o in queries]) <= 0.25
        return {"t3 low": t3c & low, "t3": t3c & ~low, "whole low": whole & low, "whole": whole & ~low, "small low": ~t3c & ~whole & low, "small": ~t3c & ~whole & ~low}
    return {"nl-code": c == "nl-code", "t3 other": t3c & (c != "nl-code"), "semble": ~t3c}


def show(name, sets):
    """sets: ((queries, new, base), ..). Per group: file NDCG@10, its change; change of the span with its interval."""
    cells = []
    for queries, new, base in sets:
        for g, m in groups(queries).items():
            star = lambda d: (lambda t: t[:6] + ("*" if t[9:10] == t[17:18] and "+0.000" not in t[8:] and "-0.000" not in t[8:] else " "))(interval(d))  # noqa: E731
            cells.append(f"{g} {new[m, 0].mean():.3f} {star(new[m, 0] - base[m, 0])}/{star(new[m, 1] - base[m, 1])}")
    print(f"{name:34}", " | ".join(cells), flush=True)
