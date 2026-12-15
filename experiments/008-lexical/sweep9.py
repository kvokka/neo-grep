"""What makes Shimmer good at docs on t3code: take it apart, and move BM25F towards it. t3-dev only."""
from recipe import SEMBLE_ONLY as RECIPE
from t3lab import *  # noqa: F403

M = opt(RECIPE, len=80, b_code=0.5, b_name=0.5, b_comment=0.5)
V = {"shimmer": SHIM, "shimmer, no neighbours": opt(SHIM, hard=1.0), "shimmer, gamma 1": opt(SHIM, gamma=1.0), "shimmer, k1 1": opt(SHIM, k1=1.0), "shimmer, alpha 0": opt(SHIM, alpha=0.0), "shimmer, p 0": opt(SHIM, p=0.0),
     "shimmer, idf .5": opt(SHIM, idf=0.5), "shimmer, idf 1": opt(SHIM, idf=1.0), "shimmer, no path": opt(SHIM, w_stem=0, w_dirs=0), "shimmer, split": opt(SHIM, split=True), "shimmer, split, no neighbours, idf 1": opt(SHIM, split=True, hard=1.0, idf=1.0),
     "old semble BM25": {"gen": "old_bm25"}, "M": M, "M k1 .3": opt(M, k1=0.3), "M k1 .3 file 0": opt(M, k1=0.3, file_w=0), "M k1 .3 file 0 path .5": opt(M, k1=0.3, file_w=0, path_w=0.5), "M k1 .3 file 0 path 0": opt(M, k1=0.3, file_w=0, w_stem=0, w_dirs=0, path_w=0),
     "M k1 .3 file 0 path 0 name 1 comment 1": opt(M, k1=0.3, file_w=0, w_stem=0, w_dirs=0, path_w=0, w_name=1, w_comment=1), "M cpart .25": opt(M, q_cpart=0.25), "M cpart .1": opt(M, q_cpart=0.1), "M no exact, no adj, cpart .25, file 0": opt(M, q_exact=0, q_adj=0, q_cpart=0.25, file_w=0),
     "M + neighbours shimmer": opt(M, exp=0.6), "M + neighbours potion-code": opt(M, exp=0.6, exp_model="potion-code-16M-v2"), "M k1 .3 file 0 + neighbours potion-code": opt(M, k1=0.3, file_w=0, exp=0.6, exp_model="potion-code-16M-v2")}
R = T3()
t3show({v: R.both(x) for v, x in V.items()}, T3DEV, "t3-dev")
