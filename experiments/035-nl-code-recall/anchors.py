"""A definition inherits a share of the score of the best chunk elsewhere that uses its name: s'(c) = max(s(c), share * max s(user of a name that only c defines)).
Per query the inherited score of every chunk of its table, for several ways to count the uses: _cache/035/tab/anchors.pkl. `anchors.py build|sweep`"""
import os
import re
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor

from prose import *  # noqa: F403

WAYS = ("one", "two", "few", "split")


def edges(r):
    """(definition chunk, using chunk, number of names that the using chunk uses, parts of the name, number of files that use it)"""
    where, line = defaultdict(set), {}
    for f, (*_, defs) in enumerate(r.files):
        for d, at, _ in defs:
            where[d].add(f)
            line.setdefault((f, d), at)
    only = {d: next(iter(fs)) for d, fs in where.items() if len(fs) == 1 and len(d) > 4}
    place = {}
    for d, f in only.items():
        a, b = r.first[f], r.first[f + 1]
        c = a + np.searchsorted(r.places[a:b, 2], line[f, d], side="right") - 1
        place[d] = int(max(c, a))
    to, by, many, parts, names = [], [], [], [], []
    number = {d: i for i, d in enumerate(only)}
    n_parts = {d: len(re.findall(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+", d)) for d in only}
    files_of = defaultdict(set)
    for f, p in enumerate(r.paths):
        if not r.count[f]:
            continue
        data = (Path(r.root) / p).read_bytes()
        for c in range(r.first[f], r.first[f + 1]):
            used = {w for w in re.findall(r"\w{5,}", data[r.places[c][0] : r.places[c][1]].decode(errors="replace")) if w in only and only[w] != f}
            for w in used:
                to.append(place[w]), by.append(c), many.append(len(used)), parts.append(n_parts[w]), names.append(number[w])
                files_of[w].add(f)
    spread = np.array([len(files_of[d]) for d in only]) if only else np.zeros(0)
    return tuple(np.array(x, int) for x in (to, by, many, parts)) + (spread[np.array(names, int)].astype(int),)


def go(a):
    name, dump = a
    r, out = Repo(name, dump), {}
    to, by, many, parts, spread = edges(r)
    test = np.array([bool(re.search(r"(^|[/_.-])(tests?|testing|specs?)([/_.-]|$)", p.lower())) for p in r.paths])[r.file_of]
    for o in pickle.load((CACHE / "tab" / dump / f"{name}.pkl").open("rb"))["queries"]:
        if not is_prose(o["q"]):
            continue
        s, found = r.scores[o["i"]], {}
        for way in WAYS:
            m = {"one": parts > 0, "two": parts > 1, "few": (parts > 1) & (spread <= 8), "split": (parts > 1) & ~test[by]}[way]
            v = np.zeros(r.n, np.float32)
            np.maximum.at(v, to[m], s[by[m]])
            found[way] = v[o["chunks"]]
        out[o["i"]] = found
    return a, out


def load_anchors():
    return pickle.load((CACHE / "tab/anchors.pkl").open("rb"))


def attach(Q):
    A = load_anchors()
    for o in Q:
        o["a"] = A[o["repo"], "probe" if o["class"] == "probe" else "dump"][o["i"]]


def inherit(Q, way="two", share=0.85, a=2.5, chunk=True, pool=0):
    """a: weight of what the best score of a file gains, instead of 1.24. chunk: the inherited score also chooses the chunk. pool: as many files join by it."""
    out = []
    for o in Q:
        s, v = o["s"]["bm"], share * o["a"][way]
        files, x = features(o)
        gain = np.maximum(best_of(o, v) / 10 - best_of(o, s) / 10, 0)
        if pool:
            more = pick(best_of(o, v), pool)
            files = np.unique(np.concatenate([files, more]))
            x = given(o, files)
        hits = ranked(o, files, x[:, :13] @ WEIGHTS + a * gain[files], (lambda o: np.maximum(s, v)) if chunk else None)  # noqa: B023
        out.append(scores(o, hits))
    return np.array(out)


def given(o, files, texts=64):
    s, x = o["s"], o["x"][files].copy()
    read, shim = pick(s["bm"], texts), np.zeros(len(o["files"]))
    np.maximum.at(shim, o["place"][read], s["shim"][read] / max(s["shim"][read].max(initial=0), 1e-9))
    x[:, F["shimmer"]] = shim[files]
    for f in ("file_vec", "path_vec"):
        x[:, F[f]] = scaled(x[:, F[f]])
    x[:, 8:] *= 0.0 if o["q"]["said"] >= SAID else o["q"]["gate"]
    return x


if __name__ == "__main__":
    if sys.argv[1] == "build":
        jobs = [(p.stem, d) for d in ("dump", "probe") for p in (CACHE / "tab" / d).glob("*.pkl")]
        with ProcessPoolExecutor(3) as pool:
            pickle.dump(dict(pool.map(go, jobs)), (CACHE / "tab/anchors.pkl").open("wb"))
    D, P = load("dump"), load("probe")
    attach(D), attach(P)
    base = {id(q): evaluate(q) for q in (D, P)}
    show("031", [(Q, base[id(Q)], base[id(Q)]) for Q in (D, P)])
    for kw in [dict(way=w) for w in WAYS] + [dict(chunk=False), dict(share=0.7), dict(share=1.0), dict(a=1.24), dict(a=4), dict(pool=32), dict(share=0.7, a=4), dict(way="split", share=1.0, a=1.24)]:
        show(str(kw), [(Q, inherit(Q, **kw), base[id(Q)]) for Q in (D, P)])
