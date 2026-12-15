"""How firm is the result on otp, and do the new labels lie on the results they were judged for? After `pool.py join`.

    mise x -- uv run --project ../bench --with numpy python check.py > results/check.txt
"""

import numpy as np
from scores import HERE, MINE, OTHERS, POOLED, REPOS, data, json, label, t3

(before, groups), (after, _), (same, _) = data("before"), data("after"), data("same judge")
otp = groups[:, 0] == "otp"
ids = [q["id"] for q in t3.load_queries(t3.scope_of("otp")[2])]


def bounds(d, seed=1, draws=200_000):
    rng = np.random.default_rng(seed)
    return np.percentile(np.concatenate([rng.choice(d, (20_000, len(d))).mean(1) for _ in range(draws // 20_000)]), (2.5, 97.5))


print("otp, file NDCG@10, neo-grep minus semble-all, 200,000 draws, three seeds")
for name, x in (("before", before), ("after", after), ("same judge", same)):
    d = (x[MINE, "file"] - x["semble-all", "file"])[otp]
    print(f"{name}: {d.mean():+.4f}", *(f"[{lo:+.4f}, {hi:+.4f}]" for lo, hi in (bounds(d, s) for s in (1, 2, 3))))
d, old = ((x[MINE, "file"] - x["semble-all", "file"])[otp] for x in (after, before))
print("queries whose difference the new labels change:", {ids[i]: f"{old[i]:+.3f} -> {d[i]:+.3f}" for i in np.flatnonzero(abs(d - old) > 1e-9)})
print("neo-grep better / worse / equal:", (d > 0).sum(), (d < 0).sum(), (d == 0).sum())
low = [bounds(np.delete(d, i), draws=20_000)[0] for i in range(len(d))]
print(f"lower bound at or below zero when one query is left out: {sum(x <= 0 for x in low)} of {len(low)} queries")

print("\nneo-grep minus every other tool, after: the comparisons that are not won")
everything = np.ones(len(groups), bool)
for name, keep in [*((r, groups[:, 0] == r) for r in REPOS), ("all 600", everything), *((c, groups[:, 1] == c) for c in sorted(set(groups[:, 1])))]:
    for level in ("file", "span"):
        for t in OTHERS:
            d = (after[MINE, level] - after[t, level])[keep]
            lo, hi = np.percentile(np.random.default_rng(0).choice(d, (10000, len(d))).mean(1), (2.5, 97.5))
            if lo <= 0:
                print(f"{name}, {level}, {t}: {d.mean():+.3f} [{lo:+.3f}, {hi:+.3f}]")

print("\naccepted new candidates: does the label touch the result that brought it, and does it end right before an older label?")
for c in (c for c in POOLED if c["new"] and c["grade"]):
    repo = c["part"][:-2]
    relevant = next(q for q in t3.load_queries(t3.scope_of(repo)[2]) if q["id"] == c["id"])["relevant"]
    next_ = any(r.get("by") != "pool-034" and r["path"] == c["path"] and r["start_line"] == c["label"][1] + 1 for r in relevant)
    for tool, rank in c["sources"]:
        run = json.loads((HERE / f"results/{tool}-{repo}.json").read_text())["queries"]
        h = next(q for q in run if q["id"] == c["id"])["hits"][rank - 1]
        print(c["n"], c["id"], f"grade {c['grade']}", f"{tool}#{rank}", f"result {h['start_line']}-{h['end_line']}, label {label(c)['start_line']}-{label(c)['end_line']}:",
              "touches" if t3._overlap(h, label(c)) else "does not touch", "| ends right before an older label" if next_ else "")

print("\notp, file, after, without the label of candidate 519 (its result shows lines 10-17, the answer is in 66-73)")
c = next(c for c in POOLED if c["n"] == 519)
d = (after[MINE, "file"] - after["semble-all", "file"])[otp]
q = next(q for q in t3.load_queries(t3.scope_of("otp")[2]) if q["id"] == c["id"])
kept = [r for r in q["relevant"] if r != {**label(c), "by": "pool-034"}]
assert len(kept) == len(q["relevant"]) - 1
one = [t3.score(next(x for x in json.loads((HERE / f"results/{t}-otp.json").read_text())["queries"] if x["id"] == c["id"])["hits"], kept)["file"]["ndcg10"]
       for t in (MINE, "semble-all")]
d[ids.index(c["id"])] = one[0] - one[1]
print(f"{d.mean():+.4f} [{bounds(d)[0]:+.4f}, {bounds(d)[1]:+.4f}]")
