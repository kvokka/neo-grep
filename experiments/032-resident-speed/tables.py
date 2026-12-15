"""The tables of README.md from results/*.json; no tool runs.

    python3 tables.py
"""

import json
import random
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "029-search-cost"))
from tables import REPOS, low_high, mb, ms, p95, rounds, row, total_cpu  # noqa: E402

RESULTS = Path(__file__).resolve().parent / "results"
median = statistics.median
TOOLS = {"ng-mcp": "**`ng mcp`**", "ng-mcp-main": "`ng mcp` before", "semble": "semble, default", "semble-all": "semble, all content",
         "zvec-server": "zvec-grep daemon", "ng": "**`ng search`**, one process each", "ng-main": "`ng search` before"}


def load(repo, stage):
    return json.loads((RESULTS / f"{repo}-{stage}.json").read_text())


def walls(rows):
    return [r["wall"] for r in rows]


def head(title, columns=REPOS):
    print(f"\n| {title} |" + "".join(f" {c} |" for c in columns) + "\n| --- |" + " ---: |" * len(columns))


def versus(samples, ours, theirs):
    """The difference of the medians of all calls, with a 95% interval from 10,000 draws of the queries, and for how many queries ours is faster."""
    by = [[walls(r for r in samples[t] if r["query"] == q) for q in range(30)] for t in (ours, theirs)]
    rng = random.Random(32)

    def difference(queries):
        a, b = (median(w for q in queries for w in side[q]) for side in by)
        return a - b

    drawn = sorted(difference([rng.randrange(30) for _ in range(30)]) for _ in range(10000))
    faster = sum(median(a) < median(b) for a, b in zip(*by, strict=True))
    return f"{difference(range(30)):+.1f} ms [{drawn[249]:+.1f}, {drawn[9749]:+.1f}], {faster} of 30"


def main():
    data = {r: load(r, "latency") for r in REPOS}
    head("median (p95), 150 calls")
    for tool, title in TOOLS.items():
        row(title, *(f"{ms(median(walls(d['samples'][tool])))} ({ms(p95(walls(d['samples'][tool])))})" for d in data.values()))
    head("difference of the medians [95% interval], queries where the first is faster")
    for ours, theirs in (("ng-mcp", "semble"), ("ng-mcp", "semble-all"), ("ng-mcp", "ng-mcp-main"), ("ng", "semble"), ("ng", "ng-main")):
        row(f"{TOOLS[ours]} against {TOOLS[theirs]}", *(versus(d["samples"], ours, theirs) for d in data.values()))
    head("medians of the 5 rounds")
    for tool, title in TOOLS.items():
        row(title, *(rounds(d["samples"][tool]) for d in data.values()))
    for tool in ("ng-mcp", "ng-mcp-main"):
        row(f"{TOOLS[tool]}, round 1 only: every query is new", *(ms(median(x["wall"] for x in d["samples"][tool] if x["round"] == 0)) for d in data.values()))
    head("CPU per call, mean")
    for tool, title in TOOLS.items():
        row(title, *(ms(total_cpu(d["samples"][tool])) for d in data.values()))
    head("RSS between calls (anonymous), peak")
    for tool in ("ng-mcp", "semble", "semble-all", "zvec-server"):
        row(TOOLS[tool], *(f"{mb(d['idle'][tool]['rss'])} ({mb(d['idle'][tool]['anon'])}), {mb(d['idle'][tool]['peak'])}" for d in data.values()))
    for repo, d in data.items():
        print(f"\n{repo}: load {d['load'][0][0]:.1f} to {d['load'][1][0]:.1f}", end="")
    print()

    pause = {r: load(r, "pause")["samples"] for r in REPOS}
    head("one second without work before every call, 60 calls: median (p95)")
    for tool, title in TOOLS.items():
        row(title, *(f"{ms(median(walls(d[tool])))} ({ms(p95(walls(d[tool])))}), CPU {ms(total_cpu(d[tool]))}" for d in pause.values()))
    row("`ng mcp` against semble, default", *(versus(d, "ng-mcp", "semble") for d in pause.values()))

    edits = {r: load(r, "edit")["rows"] for r in REPOS}
    head("median (minimum to maximum), shows the edit")
    for tool, call, title in (("ng-mcp", 1, "**`ng mcp`**, first call"), ("ng-mcp", 2, "second call, right after it"), ("ng-mcp", 3, "first call 2.5 s later"),
                              ("ng-mcp", 4, "every call from then on"), ("ng", 1, "`ng search`, first process"), ("semble", 1, "semble, default, as it is"),
                              ("semble, loaded again", 1, "semble, default, loads its index again")):
        cells = [[r for r in rows if (r["tool"], r["call"]) == (tool, call)] for rows in edits.values()]
        row(title, *(f"{low_high(rows, 'wall')}, {sum(r['seen'] for r in rows)} of {len(rows)}" for rows in cells))

    memories = {r: load(r, "memory") for r in REPOS}
    head("RSS (anonymous): before -> now")
    for i, at in enumerate(x["calls"] for x in memories["juju"]["rows"]):
        if at in (0, 1, 10, 100, 500, 1100):
            row(f"after {at:,} calls", *(" -> ".join(f"{mb(m[side][i]['rss'])} ({mb(m[side][i]['anon'])})" for side in ("before", "rows")) for m in memories.values()))

    stages = {r: load(r, "stages") for r in REPOS}
    head("mean, ms: before -> now")
    names = dict.fromkeys(name for d in stages.values() for side in ("before", "rows") for x in d[side] for name in x)
    for name in names:
        mean = lambda rows: statistics.mean(x.get(name, 0) for x in rows)  # noqa: B023, E731
        row(name, *(f"{mean(d['before']):.2f} -> {mean(d['rows']):.2f}" for d in stages.values()))

    together = {r: load(r, "together")["rows"] for r in REPOS}
    head("three calls at once, median until the answer: before -> now")
    for call in ("ast", "search", "grep"):
        of = lambda rows, tool: ms(median(r["wall"] for r in rows if (r["tool"], r["call"]) == (tool, call)))  # noqa: B023, E731
        row(f"`{call}`", *(f"{of(rows, 'ng-mcp-main')} -> {of(rows, 'ng-mcp')}" for rows in together.values()))

    turns = load("galaxy", "turns")
    head("one server, a call in galaxy", ("before", "now"))
    for count in (1, 2, 3):
        cells = []
        for tool in ("ng-mcp-main", "ng-mcp"):
            rows = [r for r in turns["rows"] if (r["tool"], r["directories"]) == (tool, count)]
            rss = next(m["rss"] for m in turns["memory"] if (m["tool"], m["directories"]) == (tool, count))
            cells.append(f"{ms(median(walls(rows)))}, CPU {ms(total_cpu(rows))}, {mb(rss)}")
        row(f"{count} directories in turns" if count > 1 else "always the same directory", *cells)

    rows = load("t3code", "child")["rows"]
    head("median on t3code", ("tool of the server", "command"))
    for call in dict.fromkeys(r["call"] for r in rows):
        row(f"`ng {call}`", *(ms(median(r["wall"] for r in rows if (r["call"], r["kind"]) == (call, kind))) for kind in ("server", "command")))


if __name__ == "__main__":
    main()
