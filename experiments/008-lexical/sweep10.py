"""Shimmer plus one exact term per query word that its vocabulary breaks into pieces. sweep10.py semble | t3"""
from t3lab import *  # noqa: F403

V = {"shimmer": SHIM} | {f"shimmer + exact broken words, weight {w}": opt(SHIM, oov_exact=w) for w in (0.5, 1.0, 1.5, 2.5)}
if __name__ == "__main__":
    if sys.argv[1] == "t3":
        T = T3()
        res = {v: T.both(x) for v, x in V.items()}
        t3show(res, T3DEV, "t3-dev")
        t3show(res, ~T3DEV, "t3-test")
    else:
        r = run(V, jobs=4)
        for s in ("dev", "test", "all"):
            show(r, s)
            print({v: ["{:+.4f} [{:+.4f}, {:+.4f}]".format(*boot(r[v], r["shimmer"], REPOS if s == "all" else SPLITS[s], i)) for i in (0, 3)] for v in list(V)[1:]})
