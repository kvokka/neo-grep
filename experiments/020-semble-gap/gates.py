"""The comparisons behind the README: what separates the two benchmarks, gates, kinds of file, candidates. Tuning halves, held-out folds."""
import sys

import numpy as np
from fitlab import BASE, HEAD, Table, fit, line, many

B, FIT = list(BASE), {"l2": 0.1, "t3w": 0.6}
PRIORS = ("extra_frac", "depth_frac", "n_lines", "path_vec", "doc75")
G = "*drop15-30"
full = lambda g=G: [*B, "ex_func", *(p + g for p in PRIORS)]  # noqa: E731
d0, d = Table(tab="tab-0-0"), Table(tab="tab-64-0")
qs = d.queries("dev")
base = many(d0, qs, [B])[0]


def show(title, sets, tab=d, against=base, **kw):
    print(f"\n{title}\n{HEAD}")
    for n, r in zip(sets, many(tab, qs, list(sets.values()), **({**FIT, **kw}))):
        line(n, r, against)


print("weights of separate fits; n = words of the query\n")
C = [*B, "extra_frac", "depth", "n_lines", "is_docs", "path_vec"]
se, t3 = [x for x in qs if x[0] != "t3code"], [x for x in qs if x[0] == "t3code"]
length = lambda x: d.r[x[0]][0][x[1]]["gate"]["n"]  # noqa: E731
for n, q in {"semble": se, "semble, n <= 3": [x for x in se if length(x) <= 3], "semble, n 4 to 6": [x for x in se if 4 <= length(x) <= 6], "semble, n >= 7": [x for x in se if length(x) >= 7],
             "semble, up to 100 files": [x for x in se if d.r[x[0]][1].nf <= 100], "semble, over 250 files": [x for x in se if d.r[x[0]][1].nf > 250], "t3code": t3}.items():
    print(f"{n:<26}{len(q):>4} " + " ".join(f"{f} {w:+.1f}" for f, w in zip(C, fit.train(d, q, C))))
for n, q in (("semble", se), ("t3code", t3)):
    print(n, "n words, quartiles", np.percentile([length(x) for x in q], [25, 50, 75]), "idf sum", np.percentile([d.r[x[0]][0][x[1]]["gate"]["isum"] for x in q], [25, 50, 75]).round(1))

show("gates, l2 1 and equal weights as in 017, five priors (extra_frac depth n_lines is_docs path_vec)", {"017": B} | {f"all five {g or 'ungated'}": B + [p + ("*" if g else "") + g for p in C[7:]] for g in ("", "b7", "brief", "info10", "sq15", "drop15-30", "drop20-40")}, d0, l2=1, t3w=1)
show("the recipe, other gates", {g or "ungated": full("*" + g if g else "") for g in ("", "sq10", "sq15", "sq20", "drop10-25", "drop15-25", "drop15-30", "drop15-35", "drop20-35", "drop20-40")})
show("steps", {"017's features, new pool and fit": B, "+ ex_func": [*B, "ex_func"]} | {"+ " + p: [*B, "ex_func", *(x + G for x in PRIORS[:i + 1])] for i, p in enumerate(PRIORS)})
me = many(d, qs, [full()], **FIT)[0]
show("pool of 017 (files of the 128 best chunks), change against 020", {"020": full()}, d0, me)
kinds = [*("is_" + k + g for k in ("docs", "config", "data") for g in ("", "*!person", "*how", "*askdoc", G)), "is_meta", "is_gen", "is_header", "is_example", "is_compat", "is_reexport"]
show("one more feature: kind of file, change against 020", {k: [*full(), k] for k in kinds}, against=me)
more = ["bm_sum3", "cov_chunk", "cov_file", "d_cov", "ex_type", "exi_func", "exi_type", "stem_sym", "stem_def", "bm_rr", "sh_rr", "fv_rr", "head_bm", "sh_sum3", "extra_any", "name_prod", "extra_dirs"]
show("one more feature: the rest, change against 020", {k + g: [*full(), k + g] for k in more for g in ("", G)}, against=me)
for g in (2.5, 3.5, 4, 5):
    show(f"gap {g}, change against 020", {"020": full()}, against=me, gap=g)
sys.stdout.flush()
