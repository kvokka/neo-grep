"""How firm are the comparisons of scores.py, and which first labels does the judge refuse? After `pool.py join`.

    mise x -- uv run --project ../bench --with numpy python check.py > results/check.txt
"""

import json
from collections import Counter

import numpy as np
from scores import HERE, bounds, s36
from repos import is_test  # 036 puts its directory on the path

x, groups = s36.data("fair")
print("neo-grep minus the best other, 200,000 draws, three seeds; queries better / worse / equal; a bound reaches zero without one query: in how many cases")
for repo, cls, level in (("orchard", "", "file"), ("orchard", "", "span"), ("flow", "", "file"), ("flow", "", "span"), ("", "", "file"), ("", "", "span"), ("", "config-error", "file"), ("", "nl-ident", "file"),
                         ("", "nl-ident", "span"), ("", "symbol", "file"), ("", "symbol", "span"), ("orchard", "nl-code", "file"), ("orchard", "cross-lang-misc", "file"), ("orchard", "cross-lang-misc", "span"),
                         ("orchard", "nl-ident", "file"), ("orchard", "nl-ident", "span"), ("orchard", "symbol", "file"), ("orchard", "symbol", "span"), ("flow", "symbol", "span")):
    keep = np.array([g.startswith(repo) and c.startswith(cls) for g, c in groups])
    other = s36.best_of(x, keep, level)
    d = (x[s36.MINE, level, "ndcg10"] - x[other, level, "ndcg10"])[keep]
    weak = [bounds(np.delete(d, i), 1, 20_000) for i in range(len(d))] if cls else []
    print(f"{repo or 'both'} {cls or 'all'}, {level}, {other}: {d.mean():+.4f}", *(f"[{lo:+.4f}, {hi:+.4f}]" for lo, hi in (bounds(d, s) for s in (1, 2, 3))),
          f"{(d > 0).sum()} / {(d < 0).sum()} / {(d == 0).sum()}", f"; {sum(lo <= 0 <= hi for lo, hi in weak)} of {len(d)}" if cls else "")

again = {int(t.split()[0]): int(t.split()[1]) for f in (HERE / "verdicts-again").glob("*.txt") for t in f.read_text().splitlines() if t.strip()}
print("\nsecond judge, (first, second) grade, of the candidates that brought a new label:", dict(sorted(Counter((c["grade"], again[c["n"]]) for c in s36.POOLED if c["new"] and c["n"] in again).items())))
drawn = {c["id"] for c in s36.POOLED if c["n"] in again}
hot = {c["id"] for c in s36.POOLED if c["new"]}
for what, ids in (("queries with a new label", drawn & hot), ("other queries", drawn - hot)):
    pairs = [(c["grade"], again[c["n"]]) for c in s36.POOLED if c["id"] in ids]
    print(f"{what}, {len(ids)}: {len(pairs)} candidates, accepted or not the same {sum(bool(a) == bool(b) for a, b in pairs) / len(pairs):.1%}, same grade {sum(a == b for a, b in pairs) / len(pairs):.1%}")

print("\nfirst labels that the judge gave 0, with the size of the passage")
for c in s36.POOLED:
    if c["first"] and not c["grade"]:
        print(c["n"], c["id"], f"first grade {c['first']}", f"{c['path'].rsplit('/', 1)[-1]}:{c['start_line']}-{c['end_line']}")
print("\ngrades of the candidates by rank of the best result:", {r: dict(Counter(c["grade"] for c in s36.POOLED if min(k for _, k in c["sources"]) == r)) for r in range(1, 6)})
for repo in s36.SETS:
    asked = [json.loads(t) for t in (HERE / repo / "queries-fair.jsonl").read_text().splitlines()]
    spans = [r for q in asked for r in q["relevant"]]
    runs = [json.loads((HERE / f"results/{t}-{repo}.json").read_text())["queries"] for t in (s36.MINE, *s36.OTHERS)]
    lost = [q["class"] for q, *rows in zip(asked, *runs, strict=True) if not any(r["file"]["r10"] for r in rows)]
    print(f"{repo}: {len(spans)} spans with the pool, {sum(r['grade'] == 2 for r in spans)} of grade 2, in {len({r['path'] for r in spans})} files; "
          f"{sum(len(q['relevant']) > 1 for q in asked) / len(asked):.0%} of the queries have more than one; no tool has a labeled file in its top 10 for {len(lost)}: {dict(Counter(lost))}")
    first = [json.loads(t) for t in (HERE / repo / "queries.jsonl").read_text().splitlines()]
    print(f"  first labels: {sum(len(q['relevant']) > 1 for q in first) / len(first):.0%} more than one")
    changed = [q["class"] for q in asked if any(r.get("by") for r in q["relevant"])]
    print(f"  queries with a new label by class: {dict(Counter(changed))}")

print("\nneo-grep minus the best other with fewer labels of the pool")
alone = {(c["id"], c["path"], *c["label"]) for c in s36.POOLED if c["new"] and {t for t, _ in c["sources"]} == {s36.MINE}}
whole_labels = s36.labels
for what, drop in (("without tests of an asked name (symbol, nl-ident)", lambda q, r: q["class"] in ("symbol", "nl-ident") and is_test(r["path"])),
                   ("without the labels that only neo-grep brought", lambda q, r: (q["id"], r["path"], r["start_line"], r["end_line"]) in alone)):
    s36.labels = lambda q, which, drop=drop: [r for r in whole_labels(q, which) if not (r.get("by") and drop(q, r))]
    y, _ = s36.data("fair")
    for repo in (*s36.SETS, ""):
        keep = np.array([g.startswith(repo) for g, _ in groups])
        print(f"{what}, {repo or 'both'}:", "; ".join(f"{level} {' '.join(s36.against(y, keep, other, level))} {other}" for level in ("file", "span") for other in [s36.best_of(y, keep, level)]))
print("new labels in test files:", sum(c["new"] and is_test(c["path"]) for c in s36.POOLED), {t: sum(c["new"] and is_test(c["path"]) and t in {a for a, _ in c["sources"]} for c in s36.POOLED) for t in (s36.MINE, *s36.OTHERS)})
