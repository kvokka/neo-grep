"""How much can any linear mix of all signals gain for questions in plain words? Softmax over the candidate files, held-out repositories. `fitfile.py`"""
import os
from concurrent.futures import ProcessPoolExecutor

from fitchunk import chunk_table, fit as fit_chunk  # noqa: F401
from links import tests_of, uses_of
from prose import *  # noqa: F403

LINKS = CACHE / "tab/links.pkl"


def links_of(a):
    """Per query and file of its table: best score of its tests, best and mean of the 3 best of the chunks that use its names; BM25F and dense."""
    name, dump = a
    r, out = Repo(name, dump), {}
    tests, uses = tests_of(r), {f: np.array(sorted(c)) for f, c in uses_of(r).items()}
    whole = unit((r.text + r.head) @ blink())
    for o in pickle.load((CACHE / "tab" / dump / f"{name}.pkl").open("rb"))["queries"]:
        if not is_prose(o["q"]):
            continue
        s, d, x = r.scores[o["i"]], whole @ r.direction(o["i"]), np.zeros((len(o["files"]), 5))
        b = r.best(s)
        for j, f in enumerate(o["files"]):
            if f in tests:
                x[j, 0] = b[tests[f]].max() / 10
            if f in uses:
                v = np.sort(s[uses[f]])[::-1]
                x[j, 1:] = v[0] / 10, v[:3].sum() / 30, np.log1p((v > 10).sum()), d[uses[f]].max()
        out[o["i"]] = x
    return a, out


def links():
    if not LINKS.exists():
        jobs = [(p.stem, d) for d in ("dump", "probe") for p in (CACHE / "tab" / d).glob("*.pkl")]
        with ProcessPoolExecutor(3) as pool:
            pickle.dump(dict(pool.map(links_of, jobs)), LINKS.open("wb"))
    return pickle.load(LINKS.open("rb"))


COLUMNS = [*NAMES, *MORE, "tests", "use1", "use3", "uses", "usedense"]


def matrix(o, extra, **kw):
    files, x = features(o, **kw)
    return files, np.column_stack([x, extra[files]])


def fit(rows, start, l2=0.02, steps=300, lr=0.05):
    """rows: (x, gain per file, weight of the query). Stays near `start`."""
    X = np.concatenate([x for x, *_ in rows])
    n = [len(x) for x, *_ in rows]
    seg, at = np.repeat(np.arange(len(rows)), n), np.concatenate([[0], np.cumsum(n)])[:-1]
    y, c = np.concatenate([g / g.sum() for _, g, _ in rows]), np.array([w for *_, w in rows])
    c = c / c.sum()
    w, m, v = start.copy(), 0, 0
    for t in range(1, steps + 1):
        s = X @ w
        s -= np.maximum.reduceat(s, at)[seg]
        e = np.exp(s)
        grad = X.T @ ((e / np.add.reduceat(e, at)[seg] - y) * c[seg]) + l2 * (w - start) / 10
        m, v = 0.9 * m + 0.1 * grad, 0.999 * v + 0.001 * grad**2
        w = w - lr * (m / (1 - 0.9**t)) / (np.sqrt(v / (1 - 0.999**t)) + 1e-9)
    return w


if __name__ == "__main__":
    D, P, L = load("dump"), load("probe"), links()
    Q = D + P
    start = np.concatenate([WEIGHTS, np.zeros(len(COLUMNS) - 13)])
    size = {}
    for o in Q:
        size[o["repo"], o["class"] == "probe"] = size.get((o["repo"], o["class"] == "probe"), 0) + 1
    repos = sorted({o["repo"] for o in Q})
    fold = {r: i % 6 for i, r in enumerate(repos)}
    # t3code is one repository: its queries are folded one by one.
    of = np.array([hash((o["i"], 7)) % 6 if o["repo"] == "t3code" else fold[o["repo"]] for o in Q])
    base = evaluate(Q)
    nd = len(D)
    both = lambda name, new: [show(name if q is D else "", q, new[m], base[m]) for q, m in ((D, slice(0, nd)), (P, slice(nd, None)))]  # noqa: E731
    wide = {"pool": (("head", 64), ("shim", 64)), "bm_chunks": 256, "bm_files": 128}
    off = lambda *names: np.array([n not in names for n in COLUMNS])  # noqa: E731
    dense, use = ("few", "allshim", "dense", "head", "path", "idf"), ("tests", "use1", "use3", "uses", "usedense")
    for name, kw, on in (("old features, refit", {}, off(*dense, *use)), ("+ dense, same pool", {}, off(*use)), ("+ links, same pool", {}, off(*dense)),
                         ("everything, wide pool", wide, off()), ("everything, very wide", {**wide, "pool": (("head", 200), ("shim", 200)), "bm_files": 200}, off())):
        data = []
        for o in Q:
            files, x = matrix(o, L[o["repo"], "probe" if o["class"] == "probe" else "dump"][o["i"]], **kw)
            gain = np.isin(o["files"][files], o["targets"][0]).astype(float)
            # Every repository counts the same, t3code as much as all others, labelled queries as much as probes.
            k = size[o["repo"], o["class"] == "probe"]
            data.append((x * on, gain, (1 if o["repo"] == "t3code" else 1 / 40) / k, files))
        new = np.zeros_like(base)
        for f in range(6):
            w = fit([d[:3] for d, g in zip(data, of) if g != f and d[1].sum()], start)
            for j in np.flatnonzero(of == f):
                new[j] = scores(Q[j], ranked(Q[j], data[j][3], data[j][0] @ w))
        both(name, new)
        print("   ", " ".join(f"{n} {v:.2f}" for n, v, k in zip(COLUMNS, w, on) if k), flush=True)
