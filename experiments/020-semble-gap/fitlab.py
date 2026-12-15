"""Shared by the fits: 017's training, folds, metrics and intervals on the tables of features.py. Gates: `is_docs*!askdoc`."""
import os
import pickle
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import common  # noqa: E402, F401  sets the import path
import fit  # noqa: E402
from common import CACHE, DEV, Judge, r17  # noqa: E402
from fit import Data, baseline, boot, summary  # noqa: E402, F401

BASE = r17.FEATURES


class Gates(dict):
    def __missing__(self, g):
        if g.startswith("info"):  # info20: 1 up to 20 nats of idf in the query, then 20 / nats
            return lambda t: min(1.0, float(g[4:]) / max(t["gate"]["isum"], 1e-9))
        if g.startswith("sq"):  # the same, squared
            return lambda t: min(1.0, float(g[2:]) / max(t["gate"]["isum"], 1e-9)) ** 2
        if g.startswith("drop"):  # drop20-60: 1 up to 20 nats, down to 0 at 60
            a, b = map(float, g[4:].split("-"))
            return lambda t: min(max((b - t["gate"]["isum"]) / (b - a), 0), 1)
        n = g.removeprefix("!")
        return (lambda t: not t["gate"][n]) if g[0] == "!" else (lambda t: t["gate"][n])


fit.GATE = Gates({"": lambda t: 1})


class Table(Data):
    def __init__(self, repos=(*DEV, "t3code", "t3short"), tab="tab-0-0"):
        self.r = {r: pickle.load((CACHE / tab / f"{r}.pkl").open("rb")) for r in repos}
        self.j = {r: Judge(s) for r, (_, s) in self.r.items()}


def cv(d, qs, feats, l2=1.0, t3w=1.0, **kw):
    """Held-out metrics of every tuning query; a shortened t3code query is scored by the fold that has not seen its long form."""
    f, out, kw = fit.folds(qs), {}, {"gap": 3.0} | kw
    short = {q: i for i, q in enumerate(q for r, q, _ in qs if r == "t3code")} if "t3short" in d.r else {}
    for k in range(f.max() + 1):
        b = fit.train(d, [(r, q, w * (t3w if r == "t3code" else 1)) for (r, q, w), i in zip(qs, f) if i != k], feats, l2)
        for (r, q, _), i in zip(qs, f):
            if i == k:
                for r_, q_ in [(r, q)] + ([("t3short", short[q])] if r == "t3code" and short else []):
                    t = d.r[r_][0][q_]
                    out[r_, q_] = d.j[r_].score(q_, fit.order(t, fit.design(t, feats) @ b, **kw))
    return out


def three(res):
    """(semble NDCG, t3 file, t3 span, shortened t3 file, span)"""
    m = summary({k: v for k, v in res.items() if k[0] != "t3short"})
    s = [v[:2] for k, v in res.items() if k[0] == "t3short"]
    return m["se"], m["t3_file"], m["t3_span"], *((sum(x) / len(s) for x in zip(*s)) if s else (0, 0))


def boots(a, b):
    cut = lambda r, n: {("t3code" if n == "t3short" else k[0], k[1]): v for k, v in r.items() if (k[0] == n if n else k[0] not in ("t3code", "t3short"))}  # noqa: E731
    return [boot(cut(a, None), cut(b, None), "se", 0), *(boot(cut(a, n), cut(b, n), "t3", c) for n in ("t3code", "t3short") for c in (0, 1))]


HEAD = f"{'':<46}  semble  t3 file/span  short file/span | change: semble | t3 file | t3 span | short file | short span"


def line(name, res, base=None, w=46):
    m = three(res)
    d = " | ".join("{:+.4f} [{:+.3f},{:+.3f}]".format(*x) for x in boots(res, base)) if base is not None else ""
    print(f"{name:<{w}} {m[0]:.4f} {m[1]:.4f}/{m[2]:.4f} {m[3]:.4f}/{m[4]:.4f} | {d}", flush=True)


_state = {}


def _go(feats):
    d, qs, kw = _state["x"]
    return cv(d, qs, feats, **kw)


def many(d, qs, sets, **kw):
    _state["x"] = (d, qs, kw)
    with ProcessPoolExecutor(8, get_context("fork")) as ex:
        return list(ex.map(_go, sets))
