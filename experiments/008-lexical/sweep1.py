"""Baselines: exact semble, its old BM25, and checks that the lab reproduces Shimmer."""
from lab import *  # noqa: F403
V = {"shimmer (semble's own index)": {"gen": "shimmer_exact"}, "dense only": {"gen": "dense_only"},
     "old BM25": {"gen": "old_bm25"}, "shimmer, lab re-implementation": SHIM, "bm25 parts": BM25F}
r = run(V, jobs=4)
for s in ("dev", "test", "all"):
    show(r, s)
