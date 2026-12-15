"""Why recipe 017 loses to semble on the semble tuning half: each lost query gets the first class that fits, from the best wrong file
above the first target. The last columns: how many are no longer behind semble with 020 (held-out folds), and the language."""
import json
from collections import Counter, defaultdict

import numpy as np
from fitlab import Table, cv
from common import CACHE, HERE, bench
from final import FIT, TAB
from losses import semble_lists
from recipe import FEATURES

d, new, S = Table(tab="tab-0-0"), Table(tab=TAB), semble_lists()
R = json.loads((CACHE.parent / "017" / "recipe-top10.json").read_text())
qs = d.queries("dev")
ours = cv(new, qs, list(FEATURES), **FIT)
col = {n: i for i, n in enumerate(d.r["flask"][0][0]["names"])}
count, lost, fixed, overlap = Counter(), Counter(), Counter(), Counter()
lang, net, rows = defaultdict(Counter), defaultdict(list), []
for r, q, _ in qs:
    if r == "t3code":
        continue
    s, t = d.r[r][1], d.r[r][0][q]
    T = s.c.tasks[q]
    a, b = (bench.score_query(x, T["targets"])[0] for x in (R[f"{r}/{q}"]["hits"], S[f"{r}/{q}"]))
    net[T["language"]].append((a, b, ours[r, q][0]))
    if a > b - 1e-9:
        continue
    at = {p: i for i, p in enumerate(s.paths)}
    x = {f: t["X"][i] for i, f in enumerate(t["files"])}
    top = list(dict.fromkeys(at[h["path"]] for h in R[f"{r}/{q}"]["hits"]))
    good = {f for f in d.j[r].lab[q]}
    want = [f for f in good if f in x]
    above = []
    for f in top:
        if f in good:
            break
        above.append(f)
    if not want:
        c = "target is not a candidate"
    elif not above:
        more = len(good) > 1
        c = "first file right, a second target too low" if more else "right file, wrong lines"
    else:
        w = above[0]
        g = max(want, key=lambda f: x[f][col["n_lines"]])
        v = lambda f, n: x[f][col[n]]  # noqa: B023, E731
        tests = {
            "document, config or data file first": s.kind[w] != "code",
            "test or example first": v(w, "test_any") or v(w, "is_example"),
            "the target defines the name asked for, the first file does not": any(v(f, "ex_any") for f in want) and not v(w, "ex_any"),
            "the query explains the target's file name better": min(v(f, "extra_frac") for f in want) < v(w, "extra_frac") - 0.01,
            "small file before the large central one": s.lines[g] > 1.5 * s.lines[w],
            "deeper file first": min(v(f, "depth") for f in want) < v(w, "depth") - 0.01,
        }
        for n, z in tests.items():
            overlap[n] += bool(z)
        c = next((n for n, z in tests.items() if z), "sibling with the same vocabulary")
    count[c] += 1
    lost[c] += b - a
    fixed[c] += ours[r, q][0] > b - 1e-9
    lang[T["language"]][c] += 1
    rows.append((c, f"{r}/{q}", T["query"], f"{a:.2f}", f"{b:.2f}", f"{ours[r, q][0]:.2f}"))
out = [f"{sum(count.values())} of {sum(r != 't3code' for r, *_ in qs)} queries", "| class | queries | true of, overlapping | NDCG lost | no longer behind with 020 |", "| --- | ---: | ---: | ---: | ---: |"]
for c, n in count.most_common():
    out.append(f"| {c} | {n} | {overlap.get(c, '')} | {lost[c]:.1f} | {fixed[c]} |")
out += ["", "| language, dev | semble | 017 | 020 | lost queries by class |", "| --- | ---: | ---: | ---: | --- |"]
for l in sorted(net, key=lambda l: np.mean([x[0] - x[1] for x in net[l]])):
    m = np.mean(net[l], 0)
    out.append(f"| {l} | {m[1]:.3f} | {m[0]:.3f} | {m[2]:.3f} | " + ", ".join(f"{n} {c}" for c, n in lang[l].most_common(3)) + " |")
(HERE / "results" / "loss-classes.txt").write_text("\n".join(out) + "\n")
(HERE / "results" / "losses-dev.tsv").write_text("\n".join("\t".join(r) for r in [("class", "query id", "query", "017", "semble", "020"), *sorted(rows)]) + "\n")
print("\n".join(out))
