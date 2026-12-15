"""BM25F's constants on the chosen chunker, one at a time, raw generator, tuning halves: tune.py SCOPE CHUNKER [name=value ...]"""
import sys
from multiprocessing import get_context

from fit import J, np, summary
from lab import BM, DEV, Corpus, Judge, View, t3dev

GRID = {"w.head": (0, 0.5, 1.5, 2), "w.name": (3, 4.5, 8), "w.comment": (1, 2), "w.stem": (1, 3), "w.dirs": (0.5, 2), "b.code": (0.25, 0.75), "b.name": (0.4, 1), "b.comment": (0.25, 0.75), "b.stem": (0.5,), "b.head": (0, 1),
        "avg.code": (30, 80), "avg.comment": (12, 40), "avg.head": (4, 16), "avg.name": (2, 5), "k1": (0.3, 0.6, 0.9), "path_w": (0.25, 0.6, 0.9), "path_k1": (4, 16)}


def opt(base, kv):
    o = {k: dict(x) if isinstance(x, dict) else x for k, x in base.items()}
    for k, x in kv.items():
        a, _, b = k.partition(".")
        if b:
            o[a][b] = x
        else:
            o[k] = x
    return o


def run(a):
    name, scope, ch, V = a
    v = View(Corpus(name), ch, scope)
    j, out = Judge(v), {}
    for n, o in V.items():
        s = v.bm25f(o)
        out[n] = {(name, q): j.score(q, np.lexsort((np.arange(v.n), -s[q]))[:10]) for q in range(len(s)) if name != "t3code" or t3dev(v.c.tasks[q]["id"])}
    return out


def sweep(scope, ch, V):
    res = {n: {} for n in V}
    with get_context("fork").Pool(5, maxtasksperchild=1) as p:
        for out in p.imap_unordered(run, [(r, scope, ch, V) for r in ["t3code", "zig", "redis", *(x for x in DEV if x not in ("zig", "redis"))]]):
            for n, r in out.items():
                res[n].update(r)
    return {n: summary(r) for n, r in res.items()}


if __name__ == "__main__":
    scope, ch = sys.argv[1:3]
    base = opt(BM, {"w.head": 1.0} | {k: float(x) for k, x in (a.split("=") for a in sys.argv[3:])})
    V = {"base": base} | {f"{k}={x}": opt(base, {k: x}) for k, xs in GRID.items() for x in xs}
    res = sweep(scope, ch, V)
    b = res["base"]
    for n, m in sorted(res.items(), key=lambda x: -J(x[1])):
        print(f"{n:<16} J={J(m):.4f} {J(m) - J(b):+.4f}  se {m['se']:.4f} {m['se'] - b['se']:+.4f}  t3 {m['t3_file']:.4f} {m['t3_span']:.4f} {(m['t3_file'] + m['t3_span'] - b['t3_file'] - b['t3_span']) / 2:+.4f}")
