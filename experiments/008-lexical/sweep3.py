"""Shimmer variants one factor at a time, dev only: table, camel split, corpus idf, stem weight, tau, k."""
from lab import *  # noqa: F403
V = {"shimmer": SHIM}
for m in ("shimmer", "blink-code-16M", "potion-code-16M-v2"):
    B, S = opt(SHIM, model=m), opt(SHIM, model=m, split=True)
    V |= {m: B, f"{m} idf^.3": opt(B, idf=0.3), f"{m} idf^1": opt(B, idf=1.0), f"{m} split": S, f"{m} split idf^.3": opt(S, idf=0.3), f"{m} split idf^1": opt(S, idf=1.0),
          f"{m} split stem 8": opt(S, w_stem=8), f"{m} split stem 8 idf .5 a .6": opt(S, w_stem=8, idf=0.5, alpha=0.6)}
    if m != "shimmer":
        V[f"{m} split, no neighbours"] = opt(S, hard=1.0)
        V[f"{m} split, neighbours > .7"] = opt(S, hard=0.7)
show(run(V, SPLITS["dev"], jobs=4))
