"""The winning recipe with round constants. Every option that is not here is off."""
from lab import BM25F, opt

TUNED = opt(BM25F, stem="porter", kinds="pjwx", idf=0.75, k1=1.2, q_cpart=0.5, q_adj=0.25, q_exact=0.05, path_w=1.2, path_k1=6.0, file_w=0.5, file_k1=2.0, file_b=0.0)
TUNED["w"] = {"body": 1.0, "name": 3.0, "sig": 0.5, "comment": 1.5, "string": 1.0, "scope": 0.5, "stem": 2.0, "dirs": 1.0}
TUNED["b"] = {"*": 0.75, "name": 0.3, "comment": 0.3, "stem": 1.0, "dirs": 0.0}

RECIPE = opt(TUNED, q_cpart=1.0, stop=True, quant=True, path_w=1.0, path_k1=4.0)
RECIPE["w"] = {"code": 1.0, "name": 3.0, "comment": 1.5, "stem": 2.0, "dirs": 1.0}  # code = all but names and comments
RECIPE["b"] = {"code": 0.75, "name": 0.3, "comment": 0.3, "stem": 1.0, "dirs": 0.0}
RECIPE["avg"] = {"code": 54, "name": 3, "comment": 23, "stem": 1.6, "dirs": 1}
