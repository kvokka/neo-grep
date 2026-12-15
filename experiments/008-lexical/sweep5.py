"""Structure checks around the tuned start: exact-name term, stopwords, fusion with Shimmer. Dev only."""
from lab import *  # noqa: F403
B = opt(BM25F, stem="porter", kinds="pjw", k1=2, idf=0.75, prior=0.0, q_adj=0.25, path_w=1.2, path_k1=4, w_stem=2, w_name=3, b_comment=0.3, b_name=0.3, b_stem=1,
        b_dirs=0.5, file_w=0.5, file_b=0)
X = opt(B, kinds="pjwx")
V = {"base": B, "stop": opt(B, stop=True), "stop idf 1": opt(B, stop=True, idf=1.0), "idf 1": opt(B, idf=1.0), "idf .5": opt(B, idf=0.5), "stop idf .5": opt(B, stop=True, idf=0.5)}
for q in (0.1, 0.25, 0.5, 1):
    V[f"exact {q}"] = opt(X, q_exact=q)
V["s-stem"] = opt(B, stem="s")
V["no joined"] = opt(B, kinds="p", q_adj=0)
for m in (0.3, 0.5, 0.7, 0.85):
    V[f"base + shimmer rrf {m}"] = {"gen": "rrf", "a": B, "b_": SHIM, "mix": m}
    V[f"base + shimmer sum {m}"] = {"gen": "sum", "a": B, "b_": SHIM, "mix": m}
S8 = opt(SHIM, split=True, w_stem=0, w_dirs=0)
for m in (0.5, 0.7, 0.85):
    V[f"base + shimmer split, body only, sum {m}"] = {"gen": "sum", "a": B, "b_": S8, "mix": m}
for e, m in ((0.3, "shimmer"), (0.6, "shimmer"), (0.3, "potion-code-16M-v2"), (0.6, "potion-code-16M-v2"), (0.3, "blink-code-16M"), (0.6, "blink-code-16M")):
    V[f"neighbours {m} {e}"] = opt(B, exp=e, exp_model=m)
    V[f"neighbours {m} {e} cos > .7"] = opt(B, exp=e, exp_model=m, exp_tau=0.7)
show(run(V, SPLITS["dev"], jobs=4))
