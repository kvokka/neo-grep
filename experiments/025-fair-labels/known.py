"""How much do juju and otp depend on the results that the judge had read about in 022's unlabeled.md, before judging?

    cd ../bench && uv run --with numpy python ../025-fair-labels/known.py
Drops every new label that overlaps such a result, prints the scores without it.
"""

import json
import re

import numpy as np
from pool import RESULTS, queries
from scores import HERE, METRICS, MINE, t3

KNOWN, id_ = {}, None
for line in (HERE.parent / "022-recipe-020-port/unlabeled.md").read_text().splitlines():
    if m := re.match(r"\| (?:((?:juju|otp)-[\w-]+?): .*?)? ?\| (\d+) \| `([^`]+):(\d+)-(\d+)` \| (\w+)", line):
        id_ = m[1] or id_
        KNOWN.setdefault(id_, []).append((m[3], int(m[4]), int(m[5])))


def known(id_, r):
    return any(r["path"] == p and r["start_line"] <= e and s <= r["end_line"] for p, s, e in KNOWN.get(id_, []))


print(sum(map(len, KNOWN.values())), "known results in", len(KNOWN), "queries")
data = {}
for repo in ("juju", "otp"):
    fair = queries(repo, "queries-fair.jsonl")
    new = [(q["id"], r) for q in fair for r in q["relevant"] if r.get("by") == "pool-025"]
    print(f"{repo}: {sum(known(*n) for n in new)} of {len(new)} new labels overlap a known result")
    spans = {q["id"]: [r for r in q["relevant"] if not (r.get("by") == "pool-025" and known(q["id"], r))] for q in fair}
    for tool in ("zvec-grep", "semble-all", MINE):
        run = json.loads((RESULTS / f"t3-{tool}-{repo}.json").read_text())["queries"]
        data[repo, tool] = [t3.score(r["hits"], spans[r["id"]]) for r in run]
for group in (["juju"], ["otp"], ["juju", "otp"]):
    for level, metric in METRICS[:2]:
        v = {t: np.array([r[level][metric] for g in group for r in data[g, t]]) for t in ("zvec-grep", "semble-all", MINE)}
        d = np.random.default_rng(0).choice(v[MINE] - v["zvec-grep"], (10000, len(v[MINE]))).mean(1)
        print("+".join(group), level, ", ".join(f"{t} {x.mean():.3f}" for t, x in v.items()),
              f"| {MINE} minus zvec-grep {(v[MINE] - v['zvec-grep']).mean():+.3f} [{np.percentile(d, 2.5):+.3f}, {np.percentile(d, 97.5):+.3f}]")
