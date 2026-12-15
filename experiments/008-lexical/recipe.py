"""The winning recipe with round constants, and the earlier one that was tuned on semble's repos only. What is not here is off."""
from lab import BM25F, opt

BASE = opt(BM25F, stem="porter", kinds="pjwx", stop=True, quant=True)
BASE["avg"] = {"code": 54, "name": 3, "comment": 23, "stem": 1.6, "dirs": 1}  # code = all tokens but names and comments

RECIPE = opt(BASE, idf=1.0, k1=0.45, q_adj=0.0625, q_exact=0.0625, path_w=0.4, path_k1=8.0)
RECIPE["w"] = {"code": 1.0, "name": 6.0, "comment": 1.5, "stem": 2.0, "dirs": 1.0}
RECIPE["b"] = {"code": 0.5, "name": 0.75, "comment": 0.5, "stem": 1.0, "dirs": 0.0}

SEMBLE_ONLY = opt(BASE, idf=0.75, k1=1.2, q_adj=0.25, q_exact=0.05, path_w=1.0, path_k1=4.0, file_w=0.5, file_k1=2.0, file_b=0.0)
SEMBLE_ONLY["w"] = {"code": 1.0, "name": 3.0, "comment": 1.5, "stem": 2.0, "dirs": 1.0}
SEMBLE_ONLY["b"] = {"code": 0.75, "name": 0.3, "comment": 0.3, "stem": 1.0, "dirs": 0.0}
