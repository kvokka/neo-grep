"""NDCG@10 of the runs in results/ with the labels of this round, and neo-grep minus the others with the paired bootstrap of 025 and 034, but 100,000 draws:
10,000 put the lower bound of `gravitino` at file level on the wrong side of zero.

    mise x -- uv run --project ../bench --with numpy python scores.py > results/scores.txt
"""

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "bench"), str(HERE.parent / "021-heldout-sets")]
import t3  # noqa: E402
from repos import set_dir  # noqa: E402

SETS, MINE, OTHERS = ("gravitino", "velox"), "neo-grep", ("semble", "semble-all", "zvec-grep", "zvec-grep-short")
METRICS = (("file", "ndcg10"), ("span", "ndcg10"), ("file", "s1"), ("span", "s1"))
POOLED = [json.loads(t) for s in SETS for t in (HERE / f"pooled_{s}.jsonl").read_text().splitlines()]
number = lambda v: f"{v:.3f}".replace("0.", ".", 1)  # noqa: E731


def labels(q, which):
    if which == "first":
        return [r for r in q["relevant"] if not r.get("by")]
    if which == "strict":  # of the pool only grade 2
        return [r for r in q["relevant"] if not r.get("by") or r["grade"] == 2]
    if which == "judge":  # a first label that the judge saw whole and gave 0 is out, unless it is the last one
        refused = [c for c in POOLED if c["id"] == q["id"] and c["first"] and not c["grade"]]
        kept = [r for r in q["relevant"] if not any(c["path"] == r["path"] and c["start_line"] <= r["end_line"] and r["start_line"] <= c["end_line"] for c in refused)]
        return kept if any(r["grade"] == 2 for r in kept) else q["relevant"]
    return q["relevant"]


def data(which):
    """{(tool, level, metric): one value per query}, and the set and the class of each query."""
    out, groups = {}, []
    for repo in SETS:
        asked = t3.load_queries(set_dir(repo) / "queries-fair.jsonl")
        groups += [(repo, q["class"]) for q in asked]
        for tool in (MINE, *OTHERS):
            run = json.loads((HERE / f"results/{tool}-{repo}.json").read_text())["queries"]
            assert [r["id"] for r in run] == [q["id"] for q in asked] and not any("error" in r for r in run), (tool, repo)
            for r, q in zip(run, asked, strict=True):
                s = t3.score(r["hits"], labels(q, which))
                for level, metric in METRICS:
                    out.setdefault((tool, level, metric), []).append(s[level][metric])
                out.setdefault((tool, "lines5", ""), []).append(s["lines5"])
    return {k: np.array(v) for k, v in out.items()}, np.array(groups)


def best_of(x, keep, level, metric="ndcg10"):
    return max(OTHERS, key=lambda t: x[t, level, metric][keep].mean())


def against(x, keep, other, level, metric="ndcg10"):
    d = x[MINE, level, metric][keep] - x[other, level, metric][keep]
    rng = np.random.default_rng(0)
    lo, hi = np.percentile(np.concatenate([rng.choice(d, (10_000, len(d))).mean(1) for _ in range(10)]), (2.5, 97.5))
    return f"{d.mean():+.3f} [{lo:+.3f}, {hi:+.3f}]", "won" if lo > 0 else "lost" if hi < 0 else "tie"


def main():
    x, groups = data("fair")
    classes = sorted(set(groups[:, 1]))
    everything = np.ones(len(groups), bool)
    cuts = [*((r, groups[:, 0] == r) for r in SETS), (f"both, {len(groups)}", everything), *((c, groups[:, 1] == c) for c in classes),
            *((f"{r} {c}", (groups[:, 0] == r) & (groups[:, 1] == c)) for r in SETS for c in classes)]
    tools = (MINE, *OTHERS)
    for level in ("file", "span"):
        print(f"\n## {level} NDCG@10\n\n| queries | {' | '.join(tools)} |\n| --- |{' ---: |' * 5}")
        for name, keep in cuts:
            print(f"| {name} | " + " | ".join(number(x[t, level, "ndcg10"][keep].mean()) for t in tools) + " |")
        print(f"\n## {level} NDCG@10, neo-grep minus the best other\n\n| queries | difference | best other | |\n| --- | --- | --- | --- |")
        for name, keep in cuts:
            other = best_of(x, keep, level)
            diff, word = against(x, keep, other, level)
            print(f"| {name} | {diff} | {other} | {word} |")
        print(f"\n## {level} NDCG@10, neo-grep minus every other\n\n| queries | {' | '.join(OTHERS)} |\n| --- |{' --- |' * 4}")
        for name, keep in cuts:
            print(f"| {name} | " + " | ".join(" ".join(against(x, keep, t, level)) for t in OTHERS) + " |")
    print("\n## Success at 1 and size\n\n| queries | metric | " + " | ".join(tools) + " | neo-grep minus the best other |\n| --- | --- |" + " ---: |" * 5 + " --- |")
    for name, keep in cuts[:3]:
        for level in ("file", "span"):
            other = best_of(x, keep, level, "s1")
            print(f"| {name} | {level} S@1 | " + " | ".join(number(x[t, level, "s1"][keep].mean()) for t in tools) + f" | {' '.join(against(x, keep, other, level, 's1'))} {other} |")
        print(f"| {name} | lines in top 5 | " + " | ".join(f"{x[t, 'lines5', ''][keep].mean():.0f}" for t in tools) + " | |")
    for which, what in (("first", "the first labels only"), ("strict", "of the pool only grade 2"), ("judge", "without the first labels that the judge refuses")):
        y, _ = data(which)
        print(f"\n## With other labels: {what}\n\n| queries | level | {' | '.join(tools)} | neo-grep minus the best other |\n| --- | --- |" + " ---: |" * 5 + " --- |")
        for name, keep in cuts[:9]:
            for level in ("file", "span"):
                other = best_of(y, keep, level)
                print(f"| {name} | {level} | " + " | ".join(number(y[t, level, "ndcg10"][keep].mean()) for t in tools) + f" | {' '.join(against(y, keep, other, level))} {other} |")


if __name__ == "__main__":
    main()
