"""Recipe 024 against 017, 020 and the other tools on all six sets, from stored runs; no tool runs. From experiments/bench:

    mise x -- uv run --with numpy python ../028-recipe-024-port/decide.py [NAME]    # NAME: the recipe that is judged, 024 by default

Reads results/<NAME>-<set>.json here, the runs of 017 and of the other tools in bench/results/, and scores all hits again with the fair
labels. Writes unjudged.jsonl: results in the top 5 of NAME that have no label and were not in the pool of 025.
"""
import json
import sys
from collections import defaultdict
from functools import cache
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent / "bench"
sys.path.insert(0, str(BENCH))
import t3  # noqa: E402

NAME = sys.argv[1] if len(sys.argv) > 1 else "024"
HELD = ("juju", "otp", "iggy", "galaxy")
OTHERS = {"semble": "semble default", "semble-all": "semble, all content", "zvec-grep": "zvec-grep, entities", "zvec-grep-short": "zvec-grep, printed lines", "ripgrep": "ripgrep"}
METRICS = [("file", "ndcg10"), ("span", "ndcg10"), ("file", "s1"), ("span", "s1")]
num = lambda v: f"{v:.3f}".replace("0.", ".", 1)  # noqa: E731
ci = lambda m, draws: f"{m:+.3f} [{np.percentile(draws, 2.5):+.3f}, {np.percentile(draws, 97.5):+.3f}]"  # noqa: E731
read = lambda path: json.loads(path.read_text())["queries"]  # noqa: E731


@cache
def rows(scope, tool):
    """(values of METRICS and the lines in the top 5, class) per query."""
    here = HERE / "results" / f"{tool}-{scope}.json"
    if not here.exists():
        here = BENCH / "results" / f"t3-{ {'017': 'neo-grep', '020': 'neo-grep-020'}.get(tool, tool)}-{scope}.json"
    if not here.exists():
        return None
    asked = {q["id"]: q for q in t3.load_queries(t3.scope_of(scope)[2])}
    run = read(here)
    assert [r["id"] for r in run] == list(asked)
    scores = [t3.score(r["hits"], asked[r["id"]]["relevant"]) for r in run]
    return np.array([[*(s[a][b] for a, b in METRICS), s["lines5"]] for s in scores]), [r["class"] for r in run], run, asked


def interval(d):
    return ci(d.mean(), np.random.default_rng(0).choice(d, (10000, len(d))).mean(1))


def by_repo(path):
    out = defaultdict(list)
    for q in read(path):
        out[q["repo"]].append((q["ndcg10"], float(q["mrr10"] == 1), q["category"]))
    return out


def semble_set():
    """Repositories are drawn, then their queries, as in 017 and 022."""
    files = {n: HERE / "results" / f"{n}-semble-bench.json" for n in (NAME, "017", "020")}
    files |= {"semble": BENCH / "results" / "semble-full.json", "ripgrep": BENCH / "results" / "ripgrep-full.json"}
    runs = {n: by_repo(f) for n, f in files.items() if f.exists()}
    mean = lambda r, i: np.mean([np.mean([q[i] for q in qs]) for qs in r.values()])  # noqa: E731
    print("\n## semble's benchmark\n\n| | NDCG@10 | success@1 | symbol | semantic | architecture |\n| --- |" + " ---: |" * 5)
    for n, r in runs.items():
        cats = [num(np.mean([q[0] for qs in r.values() for q in qs if q[2] == c])) for c in ("symbol", "semantic", "architecture")]
        print(f"| {n} | {mean(r, 0):.4f}".replace("0.", ".") + f" | {num(mean(r, 1))} | {' | '.join(cats)} |")
    for n in [x for x in runs if x != NAME]:
        rng, cells = np.random.default_rng(0), []
        for i in (0, 1):
            d = [np.array([a[i] - b[i] for a, b in zip(runs[NAME][r], runs[n][r], strict=True)]) for r in runs[NAME]]
            means = np.array([rng.choice(x, (10000, len(x))).mean(1) for x in d])
            draws = means[rng.integers(0, len(d), (10000, len(d))), rng.integers(0, 10000, (10000, len(d)))].mean(1)
            cells.append(ci(np.mean([x.mean() for x in d]), draws))
        print(f"{NAME} - {n}: NDCG@10 {cells[0]}, success@1 {cells[1]}")


def table(title, scopes):
    data = {}
    for tool in (NAME, "017", "020", *OTHERS):
        got = [rows(s, tool) for s in scopes]
        if all(got):
            data[tool] = np.concatenate([g[0] for g in got]), [c for g in got for c in g[1]]
    print(f"\n## {title}, {len(data[NAME][0])} queries\n\n| | file NDCG@10 | span NDCG@10 | file S@1 | span S@1 | lines top 5 |\n| --- |" + " ---: |" * 5)
    for tool, (x, _) in data.items():
        m = x.mean(0)
        cells = [num(v) if tool != "ripgrep" or METRICS[i][0] == "file" else "-" for i, v in enumerate(m[:4])]
        print(f"| {OTHERS.get(tool, tool)} | {' | '.join(cells)} | {f"{m[4]:.0f}" if tool != "ripgrep" else "-"} |")
    print(f"\n| {NAME} minus | " + " | ".join(f"{a} {b}" for a, b in METRICS) + " |\n| --- |" + " --- |" * 4)
    for tool in ("017", "020"):
        if tool in data and tool != NAME:
            print(f"| {tool} | " + " | ".join(interval(data[NAME][0][:, i] - data[tool][0][:, i]) for i in range(4)) + " |")
    best = [max((t for t in OTHERS if t in data), key=lambda t: data[t][0][:, i].mean()) for i in range(4)]
    print("| the best other | " + " | ".join(f"{interval(data[NAME][0][:, i] - data[t][0][:, i])} ({OTHERS[t]})" for i, t in enumerate(best)) + " |")
    classes = np.array(data[NAME][1])
    names = sorted(set(classes))
    print("\n| file / span NDCG@10 | " + " | ".join(f"{c} ({(classes == c).sum()})" for c in names) + " |\n| --- |" + " --- |" * len(names))
    for tool, (x, _) in data.items():
        print(f"| {OTHERS.get(tool, tool)} | " + " | ".join(" / ".join(num(v) for v in x[classes == c][:, :2].mean(0)) if tool != "ripgrep" else num(x[classes == c][:, 0].mean()) + " / -" for c in names) + " |")
    if NAME != "017":
        for i in (0, 1):
            print(f"| {NAME} - 017, {METRICS[i][0]} | " + " | ".join(interval((data[NAME][0] - data["017"][0])[classes == c][:, i]) for c in names) + " |")


def unjudged():
    touch = lambda h, s: h["path"] == s["path"] and h["start_line"] <= s["end_line"] and s["start_line"] <= h["end_line"]  # noqa: E731
    out = []
    for scope in HELD:
        if not (got := rows(scope, NAME)):
            continue
        pool = defaultdict(list)
        for line in (HERE.parent / "025-fair-labels" / f"pooled_{scope}.jsonl").read_text().splitlines():
            pool[json.loads(line)["id"]].append(json.loads(line))
        new = [{"set": scope, "id": r["id"], "rank": k, "path": h["path"], "start_line": h["start_line"], "end_line": h["end_line"]}
               for r in got[2] for k, h in enumerate(r["hits"][:5], 1) if not any(touch(h, s) for s in [*got[3][r["id"]]["relevant"], *pool[r["id"]]])]
        print(f"{scope}: {len(new)} of {sum(len(r['hits'][:5]) for r in got[2])} results in the top 5 without a label and never judged, in {len({x['id'] for x in new})} queries")
        out += new
    if out:
        (HERE / "unjudged.jsonl").write_text("".join(json.dumps(x) + "\n" for x in out))


if __name__ == "__main__":
    semble_set()
    table("t3code", ["fair"])
    for scope in HELD:
        if rows(scope, NAME):
            table(scope, [scope])
    if all(rows(s, NAME) for s in HELD):
        table("juju, otp, iggy, galaxy", HELD)
    print()
    unjudged()
