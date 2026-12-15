"""Step 1: which part of recipe 020 does the damage, where, and what tells the cases apart. Writes results/analysis.txt."""
import re

from kit import BASE, CATS, CLASSES, F17, F20, FIT20, G20, PRIORS, PROBES, baseline, boot, cat, cv, fit, fitted, keys, many, np, query, table, tables

d0, d, p = tables()
qs = d.queries("dev")
B = [*BASE, "ex_func"]
b17, b20 = fitted(d0, qs, F17), fitted(d, qs, F20, **FIT20)
r17, r20 = cv(d0, qs, F17), cv(d, qs, F20, **FIT20)
p17, p20 = p.run(F17, b17), p.run(F20, b20)

sets = {"017 refit, pool of 020": F17, "+ ex_func": B} | {f"+ ex_func + {x}": [*B, x + G20] for x in PRIORS} | {"020 without a gate": [*B, *PRIORS], "020": F20} | {f"020 - {x}": [f for f in F20 if f != x + G20] for x in PRIORS}
rows = dict(zip(sets, many(d, qs, list(sets.values()), **FIT20)))
print("TUNING HALVES, held-out folds; last: change against 017, semble set | t3code file | span")
S, A = baseline("default"), baseline("all")
table(d, {"semble, default": {k: S[k] for k in r17 if k in S}, "semble, all content": {k: A[k] for k in r17 if k in A}, "017": r17} | rows, r17)
print("\nPROBES, change against 017, file and span")
p.table({n: p.run(f, fitted(d, qs, f, **FIT20)) for n, f in sets.items()}, p17)

print("\nCHANGE 020 - 017 (file NDCG@10) BY WHAT THE CANDIDATES SAY, (queries)")
col = lambda t, n: t["X"][:, t["names"].index(n)]  # noqa: E731


def margin(t):
    b = np.sort(col(t, "bm"))[::-1]
    return b[0] / max(b[1], 1e-9) if len(b) > 1 else 9.0


g = {"semble, all": [(d.r[k[0]][0][k[1]], r20[k][0] - r17[k][0]) for k in keys(d, r17, False)], "t3code, all": [(d.r[k[0]][0][k[1]], r20[k][0] - r17[k][0]) for k in keys(d, r17, True)]}
g |= {f"semble {c}": [(d.r[k[0]][0][k[1]], r20[k][0] - r17[k][0]) for k in keys(d, r17, False, c)] for c in CATS}
g |= {f"t3code {c}": [(d.r[k[0]][0][k[1]], r20[k][0] - r17[k][0]) for k in keys(d, r17, True, c)] for c in CLASSES}
g |= {f"probe {c}, {'t3code' if big else 'semble repos'}": [(p.r[k[0]][0][k[1]], p20[k][0] - p17[k][0]) for k in p.ks if cat(p, k) == c and (k[0] == "t3code") == big] for c in PROBES for big in (True, False)}
for title, f, cuts in (("share of the query that stands word for word in one text (-1: one word)", lambda t: t["gate"]["pair_all"] if t["gate"]["parts"] > 1 else -1, (0, .2, .4, .6, .7, .999)),
                       ("best BM25F score of a file / the second best", margin, (1.05, 1.1, 1.2, 1.4, 1.8)), ("share of the query's words in one chunk, any order", lambda t: col(t, "cov_chunk").max(), (.4, .6, .8, .99)),
                       ("candidate files that define the name asked for", lambda t: t["gate"]["defs"], (1, 2, 3))):
    print(f"\n{title}: below {cuts[0]}, then from " + ", ".join(map(str, cuts)))
    for n, v in g.items():
        b, y = np.digitize([f(t) for t, _ in v], cuts), np.array([x for _, x in v])
        print(f"{n:<32}" + " ".join(f"{y[b == i].mean() if (b == i).any() else 0:+.3f} ({(b == i).sum():>3})" for i in range(len(cuts) + 1)))

print("\nSYMBOL QUERIES: what the label is")
norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())  # noqa: E731
for big in (False, True):
    v = []
    for k in keys(d, r17, big, "symbol"):
        s, t = d.r[k[0]][1], d.r[k[0]][0][k[1]]
        good = [i for i, f in enumerate(t["files"]) if d.j[k[0]].gain(k[1], f)]
        if good:
            n = col(t, "n_lines")
            v.append((norm(query(d, k).split()[0]) in norm(s.paths[t["files"][good[0]]].split("/")[-1]), (n < n[good].max()).mean(), np.expm1(n[good].max() * 8), t["gate"]["isum"]))
    v = np.array(v, float)
    print(f"{'t3code' if big else 'semble'}: {len(v)} queries, file named after the symbol {v[:, 0].mean():.0%}, longer than {v[:, 1].mean():.0%} of the candidates, median {np.median(v[:, 2]):.0f} lines, idf sum {np.median(v[:, 3]):.1f}")


def top(dd, k, f, b):
    t, s = dd.r[k[0]][0][k[1]], dd.r[k[0]][1]
    return ", ".join(f"{s.paths[t['files'][i]]} ({np.expm1(col(t, 'n_lines')[i] * 8):.0f} lines)" for i in np.argsort(-(fit.design(t, f) @ b), kind="stable")[:3])


print("\nEXAMPLES: every semble symbol query and t3code query that 020 changes by more than .1; t3code probes: the 6 largest losses per kind")
for k in [k for k in r17 if abs(r17[k][0] - r20[k][0]) > .1 and (k[0] == "t3code" or cat(d, k) == "symbol")]:
    print(f"{k[0]} {cat(d, k)} {query(d, k)!r}: {r17[k][0]:.2f} > {r20[k][0]:.2f}, label {[x['path'] for x in d.r[k[0]][1].c.tasks[k[1]]['targets']][:3]}\n    017: {top(d0, k, F17, b17)}\n    020: {top(d, k, F20, b20)}")
for c in ("words", "key", "message"):
    for k in sorted((k for k in p.ks if k[0] == "t3code" and cat(p, k) == c), key=lambda k: p20[k][0] - p17[k][0])[:6]:
        print(f"probe {c} {query(p, k)!r}: {p17[k][0]:.2f} > {p20[k][0]:.2f}, label {p.r[k[0]][1].c.tasks[k[1]]['targets'][0]['path']}\n    020: {top(p, k, F20, b20)}")
print("\n020 - semble", boot({k: v for k, v in r20.items() if k[0] != "t3short"}, S, "se", 0))
