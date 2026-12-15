"""Stage 3: linear ranker over files on both tuning sets (semble dev and t3-dev weigh the same), files -> chunks, intervals."""
import numpy as np
from scipy.optimize import minimize

from lab import DEV, TEST, Judge, scaled, t3dev

SCALED = ("de_file", "de_path")
KEY = ("se", "se_s1", "t3_file", "t3_span", "t3_file_s1", "t3_span_s1", "lines5", "r100L", "cov5")


def subset(t, keep):
    """The same query with fewer candidate files; the two cosines are scaled over the candidates."""
    i = [k for k, f in enumerate(t["files"]) if keep(f, t["X"][k])]
    X = t["X"][i].copy()
    for n in SCALED:
        c = t["names"].index(n)
        if len(X):
            X[:, c] = scaled(X[:, c])
    return t | {"files": [t["files"][k] for k in i], "X": X, "chunks": [t["chunks"][k] for k in i]}


class Data:
    """Both benchmarks under one recipe of candidates. part: dev or test (the held-out halves)."""

    def __init__(self, se, t3, pool=("bm", "def"), k=128):
        self.raw = {**se, **t3}
        self.j = {r: Judge(s) for r, (_, s) in self.raw.items()}
        self.pool(pool, k)

    def pool(self, pool, k=128):
        """Candidate files: those of BM25F's top k chunks, plus the named pools (def, sh, de, lit, sh-prose)."""
        def one(t):
            r, p = t["names"].index("best_rank"), t["pools"]
            more = set().union(*(p.get(n.removesuffix("-prose"), ()) for n in pool if n != "bm" and not (n.endswith("-prose") and t["want"])))
            return subset(t, lambda f, x: x[r] <= k or f in more)
        self.r = {r: ([one(t) for t in ts], s) for r, (ts, s) in self.raw.items()}
        return self

    def queries(self, part):
        """[(repo, query index, weight)]; weights: each repo counts the same inside semble, t3code as much as all of semble."""
        out = []
        for r in (DEV if part == "dev" else TEST if part == "test" else DEV + TEST):
            if r in self.r:
                n = len(self.r[r][0])
                out += [(r, q, 1 / n) for q in range(n)]
        k = sum(w for *_, w in out)
        if "t3code" in self.r:
            ids = [q for q, t in enumerate(self.r["t3code"][1].c.tasks) if part == "all" or t3dev(t["id"]) == (part == "dev")]
            out += [("t3code", q, (k or 1) / len(ids)) for q in ids]
        return out


def folds(qs, k=8):
    """Held-out folds: whole repos of semble, every k-th query of t3code."""
    repos = list(dict.fromkeys(r for r, *_ in qs if r != "t3code"))
    at = {r: i % k for i, r in enumerate(repos)}
    n, out = 0, []
    for r, q, w in qs:
        if r == "t3code":
            out.append(n % k)
            n += 1
        else:
            out.append(at[r])
    return np.array(out)


# `bm_max*raw` is the BM25F score itself, / 10: unlike the share of the best score it grows with the idf, so with the size of the repo
GATE = {"": lambda t: 1, "sym": lambda t: t["symbol"], "prose": lambda t: not t["want"], "ident": lambda t: bool(t["want"]),
        "raw": lambda t: t["smax"] / 10, "ideal": lambda t: t["ideal"] / 10, "idf": lambda t: t["idf_sum"] / 10}


def design(t, feats):
    """Feature matrix of one query; `a*sym` gates or scales a feature by the query, see GATE."""
    cols = []
    for f in feats:
        n, _, gate = f.partition("*")
        x = t["X"][:, t["names"].index(n)] if len(t["X"]) else np.zeros(0)
        cols.append(x * GATE[gate](t))
    return np.stack(cols, 1) if cols else np.zeros((len(t["files"]), 0))


def train(d, qs, feats, l2=1.0):
    X, sizes, ys, ws = [], [], [], []
    for r, q, w in qs:
        t = d.r[r][0][q]
        y = np.array([d.j[r].gain(q, f) for f in t["files"]], float)
        if not y.any() or y.all():
            continue
        X.append(design(t, feats)); sizes.append(len(y)); ys.append(y / y.sum()); ws.append(w)
    X, y, w = np.vstack(X).astype(float), np.concatenate(ys), np.array(ws)
    w = w * (820 / w.sum())  # the scale of 007's fit, so that its l2 = 1 keeps its meaning
    start = np.concatenate([[0], np.cumsum(sizes)[:-1]])
    qid = np.repeat(np.arange(len(sizes)), sizes)

    def loss(b):
        s = X @ b
        m = np.maximum.reduceat(s, start)
        e = np.exp(s - m[qid])
        z = np.add.reduceat(e, start)
        return -(w[qid] * y * (s - m[qid] - np.log(z)[qid])).sum() + l2 * (b @ b) / 2, X.T @ (w[qid] * (e / z[qid] - y)) + l2 * b

    return minimize(loss, np.zeros(X.shape[1]), jac=True, method="L-BFGS-B", options={"maxiter": 500}).x


CHUNK = {"bm": 1.0, "dx": 1.0}  # chunk order inside a file: best BM25F share + 1 if a wanted function or type starts here


def order(t, s, cw=CHUNK, gap=10.0, k=10, second=None):
    """Top k chunks. The n-th chunk of a file pays gap * n; `second` overrides it for files a rule picks."""
    out = []
    top = np.argsort(-s, kind="stable")[:k]
    for i in top:
        c = t["chunks"][i]
        if not len(c["id"]):
            continue
        v = sum(w * c[n] for n, w in cw.items())
        o = np.argsort(-v, kind="stable")[:k]
        for n, j in enumerate(o):
            out.append((s[i] - (gap * n if second is None else second(v[o], n)), -len(out), int(c["id"][j])))
    out.sort(key=lambda x: (-x[0], -x[1]))
    return [j for *_, j in out[:k]]


def evaluate(d, qs, score, **kw):
    """{(repo, q): metrics}; score(table) -> value per file"""
    return {(r, q): d.j[r].score(q, order(d.r[r][0][q], score(d.r[r][0][q]), **kw)) for r, q, _ in qs}


def cv_scores(d, qs, feats, l2=1.0):
    """{(repo, q): held-out score of every candidate file}"""
    f, out = folds(qs), {}
    for k in range(f.max() + 1):
        b = train(d, [x for x, i in zip(qs, f) if i != k], feats, l2)
        out |= {(r, q): design(d.r[r][0][q], feats) @ b for (r, q, _), i in zip(qs, f) if i == k}
    return out


def cv(d, qs, feats, l2=1.0, **kw):
    """Held-out metrics of every tuning query."""
    return rank(d, cv_scores(d, qs, feats, l2), **kw)


def rank(d, scores, **kw):
    return {(r, q): d.j[r].score(q, order(d.r[r][0][q], s, **kw)) for (r, q), s in scores.items()}


def summary(res):
    se = {}
    for (r, _), m in res.items():
        if r != "t3code":
            se.setdefault(r, []).append(m)
    a = np.mean([np.mean(v, 0) for v in se.values()], 0) if se else np.zeros(2)
    t = [m for (r, _), m in res.items() if r == "t3code"]
    b = np.mean(t, 0) if t else np.zeros(7)
    return dict(zip(KEY, [*map(float, a), *map(float, b)]))


def J(m):
    """The number that decides: half semble's benchmark, half t3code (mean of file and span level)."""
    return (m["se"] + (m["t3_file"] + m["t3_span"]) / 2) / 2


def show(name, res, base=None):
    m = summary(res)
    extra = ""
    if base is not None:
        extra = " | " + " ".join("{}{:+.3f}[{:+.3f},{:+.3f}]".format(n, *boot(res, base, s, c)) for n, s, c in (("se", "se", 0), ("file", "t3", 0), ("span", "t3", 1)))
    print(f"{name:<44} J={J(m):.4f} se={m['se']:.4f}/{m['se_s1']:.3f} t3 file={m['t3_file']:.4f} span={m['t3_span']:.4f} s1={m['t3_file_s1']:.3f}/{m['t3_span_s1']:.3f} "
          f"lines5={m['lines5']:.0f} r100L={m['r100L']:.3f}{extra}", flush=True)
    return m


def boot(a, b, which, col, n=10000, seed=0):
    """Paired difference a - b with its 95% interval: repos are resampled, then queries in each (t3code: queries)."""
    by = {}
    for k in a:
        if (k[0] == "t3code") == (which == "t3") and k in b:
            by.setdefault(k[0], []).append(a[k][col] - b[k][col])
    if not by:
        return 0.0, 0.0, 0.0
    d = [np.array(v) for v in by.values()]
    rng = np.random.default_rng(seed)
    inner = np.stack([v[rng.integers(0, len(v), (n, len(v)))].mean(1) for v in d])
    pick = rng.integers(0, len(d), (n, len(d)))
    st = inner[pick, rng.integers(0, n, (n, len(d)))].mean(1)
    return float(np.mean([v.mean() for v in d])), *map(float, np.percentile(st, [2.5, 97.5]))


def baseline(which="all"):
    """semble's stored results as {(repo, q): metrics}; which: all content types, or its default (code only)."""
    import json

    from lab import CACHE, EXP
    res = EXP / "bench" / "results"
    rows = json.loads((CACHE / "semble-all.json").read_text()) if which == "all" else json.loads((res / "semble-full.json").read_text())["queries"]
    out, n = {}, {}
    for r in rows:
        q = n[r["repo"]] = n.get(r["repo"], -1) + 1
        out[r["repo"], q] = (r["ndcg10"], float(r["mrr10"] == 1))
    rows = json.loads((res / f"t3-semble-{'all-' if which == 'all' else ''}fair.json").read_text())["queries"]
    for q, r in enumerate(rows):
        out["t3code", q] = (r["file"]["ndcg10"], r["span"]["ndcg10"], r["file"]["s1"], r["span"]["s1"], r["lines5"], r["span"]["r100L"], r["span"]["cov5"])
    return out
