"""BM25F with Porter: expansion, file idf, prior cap. Dev only."""
from lab import *  # noqa: F403
P = opt(BM25F, stem="porter", kinds="pjw")
V = {"porter joined": P, "q_whole 2": opt(P, q_whole=2.0), "q_join .5": opt(P, q_join=0.5), "q_cpart .5": opt(P, q_cpart=0.5), "adj .5": opt(P, q_adj=0.5),
     "file idf": opt(P, idf_on="file")}
for c in (1.0, 99):
    for p in (0.5, 1):
        for i in (0.5, 1):
            V[f"prior {p} cap {c} idf {i}"] = opt(P, prior=p, cap=c, idf=i)
for e in (0.3, 0.6, 1):
    V[f"exp {e}"] = opt(P, exp=e)
    V[f"exp {e} idf .5 prior .5"] = opt(P, exp=e, prior=0.5, idf=0.5)
V["exp .6 file idf"] = opt(P, exp=0.6, idf_on="file")
P = opt(P, exp=0.6)
V |= {"exp .6 stem 4": opt(P, w_stem=4), "exp .6 stem 8": opt(P, w_stem=8), "exp .6 scope 1": opt(P, w_scope=1), "exp .6 name 3": opt(P, w_name=3), "exp .6 k1 3": opt(P, k1=3), "exp .6 string .5": opt(P, w_string=.5),
      "exp .6 comment 2": opt(P, w_comment=2)}
show(run(V, SPLITS["dev"], jobs=4))
