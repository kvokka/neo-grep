"""BM25/BM25F one factor at a time, dev only."""
from lab import *  # noqa: F403
P = opt(BM25F, kinds="pjw", stem="s")
V = {"parts": BM25F, "parts, idf^0": opt(BM25F, idf=0.0), "parts s-stem": opt(BM25F, stem="s"), "parts porter": opt(BM25F, stem="porter"),
     "s +joined": P, "s +joined +adj .5": opt(P, q_adj=0.5), "s +joined +adj 1": opt(P, q_adj=1.0),
     "porter +joined +adj 1": opt(P, q_adj=1.0, stem="porter")}
P = opt(P, q_adj=1.0)
for x in (0.5, 1, 1.5, 2):
    V[f"prior blink-code ^{x}"] = opt(P, prior=x, prior_model="blink-code-16M") if (CACHE / "codes-blink-code-16M-15-0.4.npz").exists() else opt(P, prior=x, prior_model="shimmer")
    V[f"prior shimmer ^{x}"] = opt(P, prior=x, prior_model="shimmer")
S = opt(P, prior=1.0, prior_model="shimmer")
for x in (0, 0.5):
    V[f"shimmer^1 idf^{x}"] = opt(S, idf=x)
for f, ws in {"name": (2, 4), "sig": (2,), "comment": (0.5, 2), "string": (0.5,), "stem": (0, 4, 6), "dirs": (0, 2), "scope": (1, 2)}.items():
    for w in ws:
        V[f"shimmer^1 w_{f}={w}"] = opt(S, **{f"w_{f}": w})
for k1 in (0.4, 0.8, 2, 4):
    V[f"shimmer^1 k1={k1}"] = opt(S, k1=k1)
for b in (0, 0.25, 0.5, 1):
    V[f"shimmer^1 b={b}"] = opt(S, b_all=b)
for w in (0.3, 1):
    V[f"shimmer^1 file_w={w}"] = opt(S, file_w=w)
show(run(V, SPLITS["dev"]))
