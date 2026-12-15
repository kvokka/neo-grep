"""Question 3: which chunks of the ranked files to return, and how many. chunks.py SCOPE-TAG  (file scores: held-out folds)"""
import sys

from fit import Data, baseline, cv_scores, rank, show
from lab import load

from refine import TEN as FEATS

if __name__ == "__main__":
    tag = sys.argv[1]
    d, B = Data(load(f"se-{tag}"), load(f"t3-{tag}"), k=500), baseline("all")
    s = cv_scores(d, d.queries("dev"), FEATS)
    f = lambda name, **kw: show(name, rank(d, s, **({"gap": 3} | kw)), B)  # noqa: E731
    f("BM25F only", cw={"bm": 1})
    for n, cw in {"+ definition of a wanted name": {"dx": 1}, "+ any wanted name (values too)": {"dx": 1, "dv": 1}, "+ same, 0.3": {"dx": 0.3, "dv": 0.3}, "+ best definition name 0.2": {"dx": 1, "dv": 1, "db": 0.2}, "+ best definition name 0.5": {"dx": 1, "dv": 1, "db": 0.5},
                  "+ coverage 0.2": {"dx": 1, "dv": 1, "cov": 0.2}, "+ coverage 0.5": {"dx": 1, "dv": 1, "cov": 0.5}, "+ MaxSim 0.3": {"dx": 1, "dv": 1, "ms": 0.3}, "+ MaxSim 1": {"dx": 1, "dv": 1, "ms": 1}, "+ MaxSim 2": {"dx": 1, "dv": 1, "ms": 2},
                  "+ Shimmer 0.2": {"dx": 1, "dv": 1, "sh": 0.2}, "+ Shimmer 0.5": {"dx": 1, "dv": 1, "sh": 0.5}, "+ phrase 0.5": {"dx": 1, "phrase": 0.5}, "+ phrase 1": {"dx": 1, "phrase": 1}, "+ phrase 2": {"dx": 1, "phrase": 2}, "+ literal 0.3": {"dx": 1, "lit": 0.3}, "+ literal 1": {"dx": 1, "lit": 1}, "+ dense 0.2": {"dx": 1, "dv": 1, "der": 0.2}, "+ dense 0.5": {"dx": 1, "dv": 1, "der": 0.5}}.items():
        f(n, cw={"bm": 1} | cw)
    cw = {"bm": 1, "dx": 1, "dv": 1}
    for g in (1, 1.5, 2, 2.5, 3, 4, 5, 10):
        f(f"n-th chunk pays {g} n", cw=cw, gap=g)
    for a in (0, 1, 2, 3):
        for b in (3, 6, 10):
            f(f"n-th pays {a} n + {b} * (share lost to the first)", cw=cw, second=lambda v, n, a=a, b=b: a * n + b * (v[0] - v[n]))
    for a in (1.5, 2, 3):
        f(f"second pays {a}, no third", cw=cw, second=lambda v, n, a=a: a * n if n < 2 else 99)
        f(f"n-th pays {a} log2(n+1)", cw=cw, second=lambda v, n, a=a: a * __import__("math").log2(n + 1))
