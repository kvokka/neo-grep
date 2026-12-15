"""Question 5 on the tuning half: per language the share of code files without a definition, and 020 with documents, config and data removed
from its candidates (semble's scope), which bounds what any prior for the kind of file can gain there. Also recall of the candidates (6)."""
import pickle
from collections import defaultdict

import numpy as np
from build import Lab  # noqa: F401
from common import CACHE, DEV, bench
from features import kind
from fitlab import Table, baseline, cv
from final import FIT, TAB
from recipe import FEATURES

d, lang = Table(tab=TAB), {n: x["language"] for n, x in bench.load_specs().items()}
qs = d.queries("dev")
a = cv(d, qs, list(FEATURES), **FIT)
for r in DEV:
    for t in d.r[r][0]:
        i = [k for k, f in enumerate(t["files"]) if kind(d.r[r][1].paths[f]) == "code"]
        if i:
            t |= {"files": [t["files"][k] for k in i], "X": t["X"][i], "chunks": [t["chunks"][k] for k in i]}
b, S = cv(d, qs, list(FEATURES), **FIT), baseline("default")
by = defaultdict(list)
for r in DEV:
    ix = pickle.load((CACHE / "index" / f"{r}.pkl").open("rb"))
    code = [f for f, p in enumerate(ix.paths) if kind(p) == "code"]
    n = range(len(d.r[r][0]))
    by[lang[r]].append([np.mean([S[r, q][0] for q in n]), np.mean([a[r, q][0] for q in n]), np.mean([b[r, q][0] for q in n]), len(code), sum(not ix.defs[f] for f in code), len(ix.paths) - len(code)])
print("| language | repos | semble | 020 | 020, code files only | code files | without a function or type | other files |\n| --- |" + " ---: |" * 7)
for l, v in sorted(by.items()):
    v = np.array(v)
    print(f"| {l} | {len(v)} | {v[:, 0].mean():.3f} | {v[:, 1].mean():.3f} | {v[:, 2].mean():.3f} | {v[:, 3].sum():.0f} | {v[:, 4].sum() / v[:, 3].sum():.0%} | {v[:, 5].sum():.0f} |")
m = np.vstack(list(by.values())).mean(0)
print(f"| all | {len(DEV)} | {m[0]:.4f} | {m[1]:.4f} | {m[2]:.4f} | | | |")
d = Table(tab=TAB)
for name, rs in (("semble dev", DEV), ("t3-dev", ["t3code"])):
    z = []
    for r, q, _ in qs:
        if r in rs:
            t, want = d.r[r][0][q], set(d.j[r].lab[q])
            z.append((len(want & set(t["files"])) / max(len(want), 1), len(t["files"])))
    print(name, "recall of target files in the candidates %.4f, candidate files mean %.0f" % tuple(np.mean(z, 0)), "p95", np.percentile([x[1] for x in z], 95))
