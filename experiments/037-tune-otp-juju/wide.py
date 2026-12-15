"""Per query, every file that any signal has among its best 200, with all signals of its chunks: _cache/037/wide.pkl. $P/wide.py builds it."""
from filevec import *  # noqa: F403

DEEP = 200
VECTORS = ("pow1", "pow.7", "pow.6", "pow.5", "pow.4", "pow.3", "log", "n1 m1 c.4 pow.7 split prose2", "n1 m1 c.4 pow.5 split prose2", "pow.5 head", "pow.5 path3", "pow.5 center")


STOP = set("a an and are as at be been by can could do does for from had has have how if in into is it its of on or over should so that the their then there these this those to under use used uses using via was were what when where which who why will with within without would".split())
TOKEN = {i: t for t, i in json.loads((EXP.parent / "models/blink-code-16M-int8/tokenizer.json").read_text())["model"]["vocab"].items()}


def directions(r, i, df):
    """Of the query: as it is, without stopwords, and by idf of its tokens among the files."""
    ids = np.array(r.queries[i]["blink"], int)
    B = l35.blink()
    if not len(ids):
        return {"": np.zeros(256, np.float32)} | {w: np.zeros(256, np.float32) for w in (" q-stop", " q-idf", " q-sqrtidf")}
    keep = np.array([TOKEN[t].strip("\u2581\u0120#").lower() not in STOP for t in ids])
    idf = np.log(1 + len(r.files) / (1 + df[ids]))
    go = lambda w: l35.unit((B[ids] * w[:, None]).sum(0, keepdims=True))[0].astype(np.float32)  # noqa: E731
    return {"": go(np.ones(len(ids))), " q-stop": go(keep.astype(float)) if keep.any() else go(np.ones(len(ids))), " q-idf": go(idf), " q-sqrtidf": go(np.sqrt(idf))}


def widen(r, i, made, df):
    s, shim, d = r.scores[i], r.shimmer(i).astype(np.float32), r.direction(i)
    cv = (r.chunk_vectors @ d).astype(np.float32)
    raw = r.features[i]
    lists = [s_ for s_ in (r.best(s), raw[:, F["dens"]], r.best(shim), r.best(cv), r.vectors @ d, raw[:, F["path_vec"]], raw[:, F["def_name"]])]
    qs = directions(r, i, df)
    cos = {w + k: (v @ e).astype(np.float32) for w, v in made.items() for k, e in qs.items() if not k}
    files = np.unique(np.concatenate([l35.top(np.asarray(v), DEEP) for v in (*lists, *cos.values())])).astype(int)
    q = r.queries[i]
    return {"query": q["query"].strip(), "wanted": q["wanted"], "gate": q["gate"], "said": q["said"], "ids": files, "x": raw[files].astype(np.float32),
            "rank": {n: rank_in(v, files) for n, v in zip(("bm", "dens", "shim", "cv", "fv", "pv", "dn"), lists)},
            "paths": [r.paths[f] for f in files], "defs": [r.files[f][4] for f in files], "lines": r.lines[files],
            "chunks": [r.places[r.first[f] : r.first[f + 1], 2:] for f in files],
            **{n: [v[r.first[f] : r.first[f + 1]] for f in files] for n, v in (("s", s), ("shim", shim), ("cv", cv))},
            "vec": {w: (v[files], rank_in(v, files)) for w, v in cos.items()}}


def rank_in(v, files):
    order = np.empty(len(v), int)
    order[np.argsort(-np.asarray(v), kind="stable")] = np.arange(len(v))
    return order[files].astype(np.int32)


def wide(dump="dump"):
    out = CACHE / f"wide-{dump}.pkl"
    if not out.exists():
        made = {}
        for d in sorted((CACHE / dump).iterdir()):
            r = Repo(d.name, dump)
            vs = {w: vectors(r, w) for w in VECTORS}
            g = sp.csr_matrix((np.ones(r.n, np.float32), (r.file_of, np.arange(r.n))), (len(r.files), r.n))
            df = np.bincount((g @ r.text).tocsr().indices, minlength=62500)
            for i in range(len(r.queries)):
                made[d.name, i] = widen(r, i, vs, df)
        pickle.dump(made, out.open("wb"))
    return pickle.load(out.open("rb"))


if __name__ == "__main__":
    W = wide()
    print(len(W), np.mean([len(o["ids"]) for o in W.values()]))
