"""Ablation of the recipe on semble dev / test / all and on t3code (t3-dev / t3-test): "-" removes or changes one thing, "+" adds one.
ablation.py semble | ablation.py t3"""
from recipe import RECIPE, SEMBLE_ONLY
from t3lab import *  # noqa: F403

R = RECIPE
one = opt(R)
one["w"] = dict.fromkeys(("code", "name", "comment"), 1.0) | {"stem": 2.0, "dirs": 1.0}
V = {"shimmer": SHIM, "dense only": {"gen": "dense_only"}, "old semble BM25": {"gen": "old_bm25"}, "BM25 split + porter + joined": opt(BM25F, stem="porter", kinds="pjw", q_adj=0.25), "tuned on semble dev only": SEMBLE_ONLY, "RECIPE": R,
     "- no stemming": opt(R, stem="none"), "- S-stemmer": opt(R, stem="s"), "- no joined terms": opt(R, kinds="px", q_adj=0), "- no adjacent query words": opt(R, q_adj=0.0), "- no exact-name term": opt(R, q_exact=0.0),
     "- no path": opt(R, path_w=0.0, w_stem=0, w_dirs=0), "- path weight 1": opt(R, path_w=1.0), "- no directories": opt(R, w_dirs=0), "- path inside the chunk sum": opt(R, path_w=0.0), "+ file context .25": opt(R, file_w=0.25),
     "- field weights 1": one, "- name weight 3": opt(R, w_name=3.0), "- comment weight 1": opt(R, w_comment=1.0), "- b 0": opt(R, b_code=0, b_name=0, b_comment=0), "- b .75": opt(R, b_code=0.75, b_comment=0.75),
     "- k1 1.2": opt(R, k1=1.2), "- idf 0": opt(R, idf=0.0), "- idf over files": opt(R, idf_on="file"), "- corpus average lengths": opt(R, avg=None), "- no stopword list": opt(R, stop=False), "+ longer stopword list": opt(R, stop=2), "- f32 weights": opt(R, quant=False),
     "+ shimmer norms ^.5": opt(R, prior=0.5, oov=1.0), "+ neighbours shimmer .6": opt(R, exp=0.6), "+ neighbours potion-code .6": opt(R, exp=0.6, exp_model="potion-code-16M-v2"), "+ neighbours blink-code .6": opt(R, exp=0.6, exp_model="blink-code-16M"),
     "+ shimmer rrf .7": {"gen": "rrf", "a": R, "b_": SHIM, "mix": 0.7}, "+ shimmer rrf .5": {"gen": "rrf", "a": R, "b_": SHIM, "mix": 0.5}, "+ shimmer sum .7": {"gen": "sum", "a": R, "b_": SHIM, "mix": 0.7}}
for c in (1, 3):
    V |= {f"{n}, {c} chunk(s) per file": x | {"per_file": c} for n, x in (("shimmer", SHIM), ("RECIPE", R))}
if __name__ == "__main__":
    if sys.argv[1] == "t3":
        T = T3()
        res = {v: T.both(x) for v, x in V.items()}
        rng = np.random.default_rng(0)
        for mask, title in ((T3DEV, "t3-dev"), (~T3DEV, "t3-test"), (T3DEV | True, "t3 all")):
            t3show(res, mask, title)
            for a, b in (("RECIPE", "shimmer"), ("RECIPE", "old semble BM25"), ("RECIPE", "tuned on semble dev only"), ("+ shimmer rrf .5", "shimmer"), ("+ shimmer rrf .5", "RECIPE"), ("+ neighbours potion-code .6", "RECIPE")):
                d = (res[a] - res[b])[mask]
                q = d[rng.integers(0, len(d), (10000, len(d)))].mean(1)
                print(f"  {a} - {b}: " + "  ".join(f"{n} {d[:, i].mean():+.3f} [{np.percentile(q[:, i], 2.5):+.3f}, {np.percentile(q[:, i], 97.5):+.3f}]" for i, n in enumerate(("file", "file rec128", "span", "span rec128"))))
    else:
        r = run(V, jobs=4)
        for s in ("dev", "test", "all"):
            show(r, s)
