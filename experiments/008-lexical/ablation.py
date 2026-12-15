"""Ablation of the recipe on dev, test and all 63 repos: "-" removes or changes one thing, "+" adds one."""
from recipe import *  # noqa: F403
from lab import *  # noqa: F403
R = RECIPE
V = {"recipe": R}
for c in (1, 2, 3, 5):
    V[f"recipe, {c} chunks per file"] = R | {"per_file": c}
    V[f"shimmer, {c} chunks per file"] = SHIM | {"per_file": c}
one, oneb, sep = opt(R), opt(R), opt(R)
one["w"] = dict.fromkeys(("code", "name", "comment"), 1.0) | {"stem": 2.0, "dirs": 1.0}
oneb["b"] = {"*": 0.75, "stem": 1.0}
sep["w"] = {"body": 1.0, "name": 3.0, "sig": 1.0, "comment": 1.5, "string": 1.0, "stem": 2.0, "dirs": 1.0}
sep["b"] |= {"*": 0.75}
sep["avg"] = {"body": 36, "name": 3, "sig": 8, "comment": 23, "string": 10, "stem": 1.6, "dirs": 1, "scope": 2}
V |= {"- no porter (none)": opt(R, stem="none"), "- s-stemmer": opt(R, stem="s"), "- no joined terms": opt(R, kinds="px", q_adj=0), "- no adjacent query words": opt(R, q_adj=0.0),
      "- no exact-name term": opt(R, q_exact=0.0), "compound parts weight .5": opt(R, q_cpart=0.5), "- no file context": opt(R, file_w=0.0), "- no path": opt(R, path_w=0.0, w_stem=0, w_dirs=0),
      "- path inside the chunk sum (stem 2)": opt(R, path_w=0.0), "- path inside the chunk sum (stem 8)": opt(R, path_w=0.0, w_stem=8), "- no directories": opt(R, w_dirs=0),
      "- no field weights in the chunk": one, "+ body, signature, string as separate fields": sep, "+ the same and scope .5": opt(sep, w_scope=0.5), "- comment 1": opt(R, w_comment=1), "- name 1": opt(R, w_name=1),
      "- one b for all but stem": oneb, "- b 0": opt(R, b_code=0, b_name=0, b_comment=0), "- idf 1": opt(R, idf=1.0), "- idf .5": opt(R, idf=0.5), "- idf 0": opt(R, idf=0.0), "- no stopword list": opt(R, stop=False), "- f32 weights": opt(R, quant=False), "- corpus average lengths": opt(R, avg=None),
      "- file idf": opt(R, idf_on="file"), "+ shimmer norms as prior ^.5": opt(R, prior=0.5, oov=1.0), "+ neighbours potion-code .6": opt(R, exp=0.6, exp_model="potion-code-16M-v2"), "+ neighbours shimmer .6": opt(R, exp=0.6),
      "+ neighbours blink-code .6": opt(R, exp=0.6, exp_model="blink-code-16M"),
      "+ shimmer rrf .7": {"gen": "rrf", "a": R, "b_": SHIM, "mix": 0.7}, "+ shimmer rrf .85": {"gen": "rrf", "a": R, "b_": SHIM, "mix": 0.85}, "+ shimmer sum .7": {"gen": "sum", "a": R, "b_": SHIM, "mix": 0.7}}
if __name__ == "__main__":
    r = run(V, jobs=4)
    for s in ("dev", "test", "all"):
        show(r, s)
