"""The tables of part 2 of README.md, from the runs of record.py; no tool runs. From experiments/bench:

    mise x -- uv run --with numpy python ../029-search-cost/accuracy.py
"""

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "028-recipe-024-port"))
from decide import repos  # noqa: E402  the paired bootstrap of 022 and 028: repositories are drawn, then their queries

import bench  # noqa: E402

TOOLS = {"neo-grep": "`ng search`", "semble": "semble 0.9.1, default", "zvec-grep": "zvec-grep 0.3.1, whole entities",
         "zvec-grep-short": "zvec-grep 0.3.1, printed lines", "zvec-grep-0.2.1": "zvec-grep 0.2.1"}
METRICS = ("NDCG@10", "recall@10", "MRR@10", "success@1")
num = lambda v: f"{v:.4f}".replace("0.", ".", 1)  # noqa: E731
TASKS = bench.load_tasks(bench.load_specs())


def unique_files(hits):
    """As semble's harness ranks the other tools: files, each at its first hit."""
    return list({h["path"]: h for h in hits}.keys())


def load(tool, by_file):
    """repo -> [(the four METRICS, category)] in the order of the tasks."""
    out, lines = {}, (HERE / "results" / f"bench-{tool}.hits.jsonl").read_text().splitlines()
    tasks = sorted(TASKS, key=lambda t: t["repo"])  # the order in which bench.py runs them
    for task, line in zip(tasks, lines, strict=True):
        row = json.loads(line)
        assert (row["repo"], row["query"]) == (task["repo"], task["query"])
        hits = [dict(zip(("path", "start_line", "end_line"), h)) for h in row["hits"]]
        if by_file:
            hits = [{"path": p, "start_line": None, "end_line": None} for p in unique_files(hits)]
        ndcg, recall, mrr = bench.score_query(hits, task["targets"])
        out.setdefault(task["repo"], []).append((ndcg, recall, mrr, float(mrr == 1), task["category"], task["language"]))
    return out


def mean(run, i):
    return np.mean([np.mean([q[i] for q in qs]) for qs in run.values()])


def table(runs):
    print("| | " + " | ".join(METRICS) + " |\n| --- |" + " ---: |" * len(METRICS))
    for tool, run in runs.items():
        print(f"| {TOOLS[tool]} | " + " | ".join(num(mean(run, i)) for i in range(4)) + " |")


def groups(runs, column, titles):
    """Per category the mean over queries, per language the mean over repositories, as bench.py does."""
    print(f"\n| {titles} | " + " | ".join(TOOLS[t] for t in runs) + " | `ng` minus zvec-grep |\n| --- |" + " ---: |" * (len(runs) + 1))
    first = runs["neo-grep"]
    for name in sorted({q[column] for qs in first.values() for q in qs}):
        part = {t: {r: kept for r, qs in run.items() if (kept := [q for q in qs if q[column] == name])} for t, run in runs.items()}
        if column == 4:
            cell = lambda run, i: np.mean([q[i] for qs in run.values() for q in qs])  # noqa: E731
        else:
            cell = mean
        n = sum(map(len, part["neo-grep"].values()))
        difference = repos(part["neo-grep"], part["zvec-grep"], 0) if column == 4 else f"{cell(part['neo-grep'], 0) - cell(part['zvec-grep'], 0):+.3f}"
        print(f"| {name} ({n}) | " + " | ".join(" / ".join(f"{cell(run, i):.3f}"[1:] if cell(run, i) < 1 else "1.0" for i in range(3)) for run in part.values()) + f" | {difference} |")


def main():
    assert unique_files([{"path": "a"}, {"path": "b"}, {"path": "a"}]) == ["a", "b"]
    runs = {t: load(t, False) for t in TOOLS}
    print("## A hit is a chunk or entity (the rule of bench.py)\n")
    table(runs)
    differ = sum(a[:4] != b[:4] for r in runs["zvec-grep"] for a, b in zip(runs["zvec-grep"][r], runs["zvec-grep-short"][r], strict=True))
    print(f"\nwhole entities against printed lines: {differ} of 1251 queries have another score\n")
    for other in list(TOOLS)[1:]:
        print(f"- `ng` minus {TOOLS[other]}: " + ", ".join(f"{m} {repos(runs['neo-grep'], runs[other], i)}" for i, m in enumerate(METRICS)))
    print("- zvec-grep 0.3.1 minus semble: " + repos(runs["zvec-grep"], runs["semble"], 0))
    ahead = [np.mean([a[0] - b[0] for a, b in zip(runs["neo-grep"][r], runs["zvec-grep"][r], strict=True)]) for r in runs["neo-grep"]]
    print(f"- repositories where `ng` is ahead of zvec-grep, level, behind: {sum(d > 0 for d in ahead)}, {sum(d == 0 for d in ahead)}, {sum(d < 0 for d in ahead)}")
    splits = json.loads((bench.HERE / "splits.json").read_text())
    for half, names in (("dev", splits["dev"]), ("test", splits["test"])):  # the recipe of `ng` was tuned on dev
        part = {t: {r: q for r, q in runs[t].items() if r in names} for t in ("neo-grep", "semble", "zvec-grep")}
        print(f"- {half}, {len(part['neo-grep'])} repositories: " + ", ".join(f"{TOOLS[t]} {num(mean(r, 0))}" for t, r in part.items())
              + f"; `ng` minus zvec-grep {repos(part['neo-grep'], part['zvec-grep'], 0)}")
    shown = {t: runs[t] for t in ("neo-grep", "semble", "zvec-grep")}
    print("\nNDCG@10 / recall@10 / MRR@10:")
    groups(shown, 4, "category (queries)")
    groups(shown, 5, "language (queries)")

    print("\n## A hit is a file (the rule of semble's harness for other tools)\n")
    files = {t: load(t, True) for t in TOOLS}
    table(files)
    print(f"\n- `ng` minus zvec-grep 0.3.1: NDCG@10 {repos(files['neo-grep'], files['zvec-grep'], 0)}")
    published = {r["repo"]: r["ndcg10"] for r in json.loads((bench.HERE.parent / "_data/semble/benchmarks/results/zvecgrep-6bbbd322fd6e.json").read_text())["repos"]}
    for tool in ("zvec-grep-0.2.1", "zvec-grep"):
        gap = np.array([np.mean([q[0] for q in files[tool][r]]) - v for r, v in published.items()])
        print(f"- {TOOLS[tool]} minus the number that semble published, per repository: mean {gap.mean():+.4f}, largest {np.abs(gap).max():.3f}, "
              f"equal to .001 on {(np.abs(gap) < .001).sum()} of {len(gap)}")


if __name__ == "__main__":
    main()
