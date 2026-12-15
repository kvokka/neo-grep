"""Simplifications that matter for a Rust port, dev only."""
from recipe import *  # noqa: F403
from lab import *  # noqa: F403
AVG = {"body": 36, "name": 3, "sig": 8, "comment": 23, "string": 10, "stem": 1.6, "dirs": 1, "scope": 2}
R = opt(TUNED, b_dirs=0)
A = opt(R, stop=True, q_cpart=1.0)
V = {"recipe": TUNED, "b_dirs 0": R, "A = stop, q_cpart 1": A, "A avg fixed": opt(A, avg=AVG), "A quant": opt(A, quant=True), "A avg fixed, quant": opt(A, avg=AVG, quant=True)}
F = opt(A, avg=AVG, quant=True)
V |= {"F scope 0": opt(F, w_scope=0), "F scope 1": opt(F, w_scope=1), "F sig 1": opt(F, w_sig=1), "F comment 1": opt(F, w_comment=1), "F sig 1 comment 1": opt(F, w_sig=1, w_comment=1),
      "F exact .1": opt(F, q_exact=0.1), "F exact 0": opt(F, q_exact=0.0), "F adj .5": opt(F, q_adj=0.5), "F adj 1": opt(F, q_adj=1.0), "F q_whole 2": opt(F, q_whole=2.0),
      "F idf 1": opt(F, idf=1.0), "F b .5": opt(F, b_all=0.5), "F path_w 1.6": opt(F, path_w=1.6), "F path_w 1.0 k 4": opt(F, path_w=1.0, path_k1=4.0), "F path_k1 10": opt(F, path_k1=10.0, path_w=1.6), "F file .7": opt(F, file_w=0.7), "F file .35": opt(F, file_w=0.35), "F file k 1": opt(F, file_k1=1.0),
      "F file k 4": opt(F, file_k1=4.0),
      "F + neighbours potion-code .6": opt(F, exp=0.6, exp_model="potion-code-16M-v2"), "F + neighbours potion-code 1": opt(F, exp=1.0, exp_model="potion-code-16M-v2"), "F + neighbours potion-code .6 cos>.6": opt(F, exp=.6, exp_tau=0.6, exp_model="potion-code-16M-v2"),
      "F + neighbours blink-code .6": opt(F, exp=.6, exp_model="blink-code-16M"), "F + shimmer rrf .85": {"gen": "rrf", "a": F, "b_": SHIM, "mix": 0.85}}
if __name__ == "__main__":
    show(run(V, SPLITS["dev"], jobs=4))
