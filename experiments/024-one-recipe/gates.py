"""Step 2: gates. Every row but the first three: 017's weights held, ex_func and the five properties fitted on top. Writes to stdout."""
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context

from kit import F17, FIT20, PRIORS, baseline, boot, cv, cv_on, fit, fit_on, fitted, idf_gate, np, soft, summary, tables

d0, d, p = tables()
qs = d.queries("dev")
for dd in (d, p):
    for ts, s in dd.r.values():
        for t in ts:
            if t:
                c = lambda n: t["X"][:, t["names"].index(n)]  # noqa: B023, E731
                b = np.sort(c("bm"))[::-1]
                t["gate"] |= {"margin": b[0] / max(b[1], 1e-9) if len(b) > 1 else 9.0, "all": float(c("cov_chunk").max()), "files": s.nf}
one = lambda t: t["gate"]["sym"] and t["gate"]["defs"] == 1  # noqa: E731
several = lambda t: t["gate"]["sym"] and t["gate"]["defs"] > 1  # noqa: E731
words = lambda t: t["gate"]["parts"] > 1 and t["gate"]["all"] >= .9  # noqa: E731
V = {}


def add(name, f, a=15, b=30):
    g = idf_gate(a, b)
    V[name] = lambda t: float(g(t) * f(t))


add("idf sum alone (020)", lambda t: 1)
add("whole query word for word", lambda t: t["gate"]["parts"] < 2 or not t["gate"]["whole"])
add("longest run >= .5 of the query", soft(.5, .5))
add("longest run >= .65", soft(.65, .65))
add("said >= .7, stopwords left out", lambda t: t["gate"]["pair"] < .7)
add("said >= .7, stems", lambda t: t["gate"]["pair_stem"] < .7)
for x in (.5, .6, .7, .8, .9):
    add(f"said >= {x}", lambda t, x=x: t["gate"]["pair_all"] < x)
Q = lambda t: t["gate"]["pair_all"] < .7 and not one(t)  # noqa: E731
add("one definition alone", lambda t: not one(t))
add("024: said >= .7 or one definition", Q)
add("024, open if several files define it", lambda t: several(t) or Q(t))
for a, b in ((10, 20), (10, 25), (15, 25), (20, 30), (15, 35), (20, 40)):
    add(f"024, idf sum {a} to {b}", Q, a, b)
add("024 without the idf sum", Q, 1e9, 2e9)
add("024, shut if BM25F leads by 1.4", lambda t: Q(t) and t["gate"]["margin"] < 1.4)
add("024, shut if BM25F leads by 1.2", lambda t: Q(t) and t["gate"]["margin"] < 1.2)
add("024, shut if a chunk has all words", lambda t: Q(t) and not words(t))
add("the same over 1000 files only", lambda t: Q(t) and not (words(t) and t["gate"]["files"] > 1000))
fit.GATE.update({f"g{i}": f for i, f in enumerate(V.values())})
at = {n: f"g{i}" for i, n in enumerate(V)}
feats = lambda g, out=(): [x for x in ("ex_func", *(f + "*" + g for f in PRIORS)) if x.split("*")[0] not in out]  # noqa: E731
me = at["024: said >= .7 or one definition"]
jobs = {"020 (all weights refitted)": ("refit", d, feats(at["idf sum alone (020)"])), "024's gate, all weights refitted": ("refit", d, feats(me))}
jobs |= {n: ("on", d, feats(g)) for n, g in at.items()} | {f"024 - {x}": ("on", d, feats(me, (x,))) for x in ("ex_func", *PRIORS)} | {"024, pool of 017": ("on", d0, feats(me))}


def go(n):
    how, dd, f = jobs[n]
    if how == "refit":
        return {k: v for k, v in cv(dd, qs, [*F17, *f], **FIT20).items() if k[0] != "t3short"}, p.run([*F17, *f], fitted(dd, qs, [*F17, *f], **FIT20))
    return cv_on(d0, dd, qs, f), p.run([*F17, *f], fit_on(d0, dd, qs, f))


r17, p17 = {k: v for k, v in cv(d0, qs, F17).items() if k[0] != "t3short"}, p.run(F17, fitted(d0, qs, F17))
S = baseline("default")
with ProcessPoolExecutor(8, get_context("fork")) as ex:
    out = dict(zip(jobs, ex.map(go, jobs)))
print(f"{'tuning halves, held-out folds':<38} semble   - semble default            t3code file/span   - 017 file | span")
for n, (r, _) in {"017": (r17, 0), **out}.items():
    m = summary(r)
    print(f"{n:<38} {m['se']:.4f} " + "{:+.4f} [{:+.4f}, {:+.4f}]".format(*boot(r, S, "se", 0)) + f"  {m['t3_file']:.4f}/{m['t3_span']:.4f}  " + " | ".join("{:+.3f} [{:+.3f}, {:+.3f}]".format(*boot(r, r17, "t3", c)) for c in (0, 1)))
print("\nprobes: change against 017, file and span NDCG@10; * = 95% interval of the file change excludes zero")
p.table({n: x for n, (_, x) in out.items()}, p17)
