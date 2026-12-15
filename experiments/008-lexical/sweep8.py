"""Why the first recipe loses on t3code: length normalisation and saturation. t3-dev and semble dev."""
from recipe import SEMBLE_ONLY as RECIPE
from t3lab import *  # noqa: F403

L = opt(RECIPE, len=80, b_code=0.75, b_name=0.75, b_comment=0.75)
V = {"shimmer": SHIM, "recipe": RECIPE, "chunk length b .75": L}
for b in (0.3, 0.5):
    V[f"chunk length b {b}"] = opt(L, b_code=b, b_name=b, b_comment=b)
M = opt(L, b_code=0.5, b_name=0.5, b_comment=0.5)
V |= {"b .5 k1 .6": opt(M, k1=0.6), "b .5 k1 2": opt(M, k1=2.0), "b .5 file .25": opt(M, file_w=0.25), "b .5 file 0": opt(M, file_w=0.0), "b .5 no exact": opt(M, q_exact=0.0), "b .5 adj 0": opt(M, q_adj=0.0),
      "b .5 path .6": opt(M, path_w=0.6), "b .5 no dirs": opt(M, w_dirs=0), "b .5 name 1.5": opt(M, w_name=1.5), "b .5 comment 1": opt(M, w_comment=1.0), "b .5 porter off": opt(M, stem="none"), "b .5 s-stem": opt(M, stem="s"),
      "b .5 prior .5": opt(M, prior=0.5, oov=1.0), "b .5 prior 1": opt(M, prior=1.0, oov=1.0), "b .5 stop off": opt(M, stop=False), "b .5 corpus len": opt(M, len=0, avg=None)}
if __name__ == "__main__":
    if "t3" in sys.argv:
        R = T3()
        t3show({v: R.both(x) for v, x in V.items()}, T3DEV, "t3-dev")
    else:
        show(run(V, SPLITS["dev"], jobs=4))
