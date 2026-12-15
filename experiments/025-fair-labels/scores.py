"""Scores of the stored hits of every system with the hand labels and with the fair ones, and paired bootstrap intervals.

    cd ../bench && uv run --with numpy python ../025-fair-labels/scores.py juju otp
"""

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "021-heldout-sets"), str(HERE.parent / "bench")]
import t3  # noqa: E402
from pool import RESULTS, queries  # noqa: E402

SYSTEMS = ("ripgrep", "semble", "semble-all", "zvec-grep", "zvec-grep-short", "neo-grep", "neo-grep-020")
MINE = "neo-grep"
METRICS = (("file", "ndcg10"), ("span", "ndcg10"), ("file", "s1"), ("span", "s1"))
LABELS = {"old": "queries.jsonl", "fair": "queries-fair.jsonl"}


def rows(repo, tool, labels):
    spans = {q["id"]: q["relevant"] for q in queries(repo, LABELS[labels])}
    run = json.loads((RESULTS / f"t3-{tool}-{repo}.json").read_text())["queries"]
    assert [r["id"] for r in run] == list(spans)
    return [{"class": r["class"], **t3.score(r["hits"], spans[r["id"]])} for r in run]


def cell(v):
    return f"{v:.3f}".replace("0.", ".", 1) if abs(v) < 1 else f"{v:.2f}"


def main(repos):
    data = {(repo, t, l): rows(repo, t, l) for repo in repos for t in SYSTEMS for l in LABELS}
    groups = [*((r, [r]) for r in repos), *([("all", repos)] if len(repos) > 1 else [])]
    col = lambda rs, m: np.array([r[m[0]][m[1]] for r in rs])  # noqa: E731
    for name, part in groups:
        both = {(t, l): [r for repo in part for r in data[repo, t, l]] for t in SYSTEMS for l in LABELS}
        print(f"\n## {name} ({len(both[MINE, 'old'])} queries), old -> fair labels")
        print("| system | file NDCG@10 | span NDCG@10 | file S@1 | span S@1 | lines top 5 |\n| --- | --- | --- | --- | --- | ---: |")
        for t in SYSTEMS:
            vals = [f"{cell(col(both[t, 'old'], m).mean())} -> {cell(col(both[t, 'fair'], m).mean())}" if t != "ripgrep" or m[0] == "file" else "-" for m in METRICS]
            print(f"| {t} | {' | '.join(vals)} | {np.mean([r['lines5'] for r in both[t, 'old']]):.0f} |")
        rng = np.random.default_rng(0)
        print("\n| neo-grep minus the best other tool | old | fair |\n| --- | --- | --- |")
        for m in METRICS:
            out = []
            for l in LABELS:
                best = max((t for t in SYSTEMS if not t.startswith(MINE)), key=lambda t: col(both[t, l], m).mean())
                d = col(both[MINE, l], m) - col(both[best, l], m)
                draws = rng.choice(d, (10000, len(d))).mean(1)
                out.append(f"{d.mean():+.3f} [{np.percentile(draws, 2.5):+.3f}, {np.percentile(draws, 97.5):+.3f}] ({best})")
            print(f"| {m[0]} {m[1]} | {' | '.join(out)} |")
        d = [col(both["neo-grep-020", "fair"], m) - col(both[MINE, "fair"], m) for m in METRICS]
        print("020 minus 017, fair:", ", ".join(f"{m[0]} {m[1]} {x.mean():+.3f} [{np.percentile(b := rng.choice(x, (10000, len(x))).mean(1), 2.5):+.3f}, "
                                                f"{np.percentile(b, 97.5):+.3f}]" for m, x in zip(METRICS, d)))
        classes = sorted({r["class"] for r in both[MINE, "old"]})
        print(f"\nPer class, file / span NDCG@10, fair labels (old in brackets):\n| system | {' | '.join(classes)} |\n| --- |{' --- |' * len(classes)}")
        for t in SYSTEMS:
            cells = []
            for c in classes:
                v = {l: [col([r for r in both[t, l] if r["class"] == c], m).mean() for m in METRICS[:2]] for l in LABELS}
                cells.append(f"{cell(v['fair'][0])} / {cell(v['fair'][1])} ({cell(v['old'][0])} / {cell(v['old'][1])})" if t != "ripgrep" else f"{cell(v['fair'][0])} / -")
            print(f"| {t} | {' | '.join(cells)} |")


if __name__ == "__main__":
    main(sys.argv[1:])
