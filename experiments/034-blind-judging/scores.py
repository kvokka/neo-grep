"""NDCG@10 of the runs in results/ before and after the labels of this round, with the paired bootstrap of 025 and 031 (10,000 draws, seed 0).

    mise x -- uv run --project ../bench --with numpy python scores.py > results/scores.txt
"""

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "bench"), str(HERE.parent / "021-heldout-sets")]
import t3  # noqa: E402
from repos import REPOS  # noqa: E402

REPOS = {r: REPOS[r] for r in ("juju", "otp", "iggy", "galaxy")}  # the sets of this round, there are more now
MINE, OTHERS = "neo-grep", ("semble", "semble-all", "zvec-grep", "zvec-grep-short")
POOLED = [json.loads(t) for t in (HERE / "pooled.jsonl").read_text().splitlines()]
number = lambda v: f"{v:.3f}".replace("0.", ".", 1)  # noqa: E731


def label(c):
    return {"path": c["path"], "start_line": c["label"][0], "end_line": c["label"][1], "grade": c["grade"]}


def data(labels):
    """{(tool, level): one NDCG@10 per query}, and the class and the set of each query."""
    out, groups = {}, []
    for repo in REPOS:
        asked = t3.load_queries(t3.scope_of(repo)[2])
        for q in asked:
            q["relevant"] = [r for r in q["relevant"] if labels != "before" or r.get("by") != "pool-034"]
            if labels == "strict":  # only what this round grades 2
                q["relevant"] = [r for r in q["relevant"] if r.get("by") != "pool-034" or r["grade"] == 2]
            if labels == "same judge":  # also what 021 and 025 refused and this judge accepts
                q["relevant"] += [label(c) for c in POOLED if c["id"] == q["id"] and not c["new"] and c["grade"] and not c["earlier"]]
            groups.append((repo, q["class"]))
        for tool in (MINE, *OTHERS):
            run = json.loads((HERE / f"results/{tool}-{repo}.json").read_text())["queries"]
            assert [r["id"] for r in run] == [q["id"] for q in asked] and not any("error" in r for r in run)
            for r, q in zip(run, asked, strict=True):
                s = t3.score(r["hits"], q["relevant"])
                for level in ("file", "span"):
                    out.setdefault((tool, level), []).append(s[level]["ndcg10"])
    return {k: np.array(v) for k, v in out.items()}, np.array(groups)


def against(x, keep, level, other=None):
    best = other or max(OTHERS, key=lambda t: x[t, level][keep].mean())
    d = x[MINE, level][keep] - x[best, level][keep]
    lo, hi = np.percentile(np.random.default_rng(0).choice(d, (10000, len(d))).mean(1), (2.5, 97.5))
    return f"{d.mean():+.3f} [{lo:+.3f}, {hi:+.3f}] {best}", "won" if lo > 0 else "lost" if hi < 0 else "tie"


def main():
    x = {k: data(k) for k in ("before", "after", "strict", "same judge")}
    groups = x["after"][1]
    x = {k: v[0] for k, v in x.items()}
    everything = np.ones(len(groups), bool)
    cuts = [*((r, groups[:, 0] == r) for r in REPOS), ("all 600", everything), *((c, groups[:, 1] == c) for c in sorted(set(groups[:, 1])))]
    cuts += [(f"{r} {c}", (groups[:, 0] == r) & (groups[:, 1] == c)) for r in REPOS for c in sorted(set(groups[:, 1]))]
    for level in ("file", "span"):
        print(f"\n## {level} NDCG@10, before -> after\n\n| queries | {' | '.join((MINE, *OTHERS))} |\n| --- |{' --- |' * 5}")
        for name, keep in cuts:
            print(f"| {name} | " + " | ".join(f"{number(x['before'][t, level][keep].mean())} -> {number(x['after'][t, level][keep].mean())}" for t in (MINE, *OTHERS)) + " |")
        print(f"\n## {level} NDCG@10, neo-grep minus the best other tool\n\n| queries | before | | after | |\n| --- | --- | --- | --- | --- |")
        for name, keep in cuts:
            print(f"| {name} | " + " | ".join(" | ".join(against(x[k], keep, level)) for k in ("before", "after")) + " |")
        print(f"\n## {level} NDCG@10, after, with other labels\n\n| queries | only grade 2 of this round | | this judge for the earlier results too | |\n| --- | --- | --- | --- | --- |")
        for name, keep in cuts[:11]:
            print(f"| {name} | " + " | ".join(" | ".join(against(x[k], keep, level)) for k in ("strict", "same judge")) + " |")


if __name__ == "__main__":
    main()
