"""The tables of README.md from results/*.json; no tool runs.

    python3 tables.py
"""

import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "029-search-cost"))
from tables import REPOS, low_high, mb, ms, p95, rounds, row, total_cpu  # noqa: E402

RESULTS = Path(__file__).resolve().parent / "results"
median = statistics.median


def load(repo, stage):
    return json.loads((RESULTS / f"{repo}-{stage}.json").read_text())


def walls(rows):
    return [r["wall"] for r in rows]


def main():
    tools = {"ng-mcp": "**`ng mcp`**", "semble": "semble, default", "semble-all": "semble, all content", "zvec-server": "zvec-grep daemon",
             "ng": "`ng search`, one process each", "ng-main": "the same, before this change"}
    print("### Latency\n\n| median (p95), 150 calls |" + "".join(f" {r} |" for r in REPOS) + "\n| --- |" + " ---: |" * 3)
    data = {r: load(r, "latency") for r in REPOS}
    for tool, title in tools.items():
        row(title, *(f"{ms(median(walls(d['samples'][tool])))} ({ms(p95(walls(d['samples'][tool])))})" for d in data.values()))
    print("\n| medians of the 5 rounds |" + "".join(f" {r} |" for r in REPOS) + "\n| --- |" + " ---: |" * 3)
    for tool, title in tools.items():
        row(title, *(rounds(d["samples"][tool]) for d in data.values()))
    first = lambda d: median(x["wall"] for x in d["samples"]["ng-mcp"] if x["round"] == 0)  # noqa: E731
    row("`ng mcp`, round 1 only: every query is new", *(ms(first(d)) for d in data.values()))
    print("\n| CPU per call, mean |" + "".join(f" {r} |" for r in REPOS) + "\n| --- |" + " ---: |" * 3)
    for tool, title in tools.items():
        row(title, *(ms(total_cpu(d["samples"][tool])) for d in data.values()))
    print("\n| RSS between calls (anonymous), peak |" + "".join(f" {r} |" for r in REPOS) + "\n| --- |" + " ---: |" * 3)
    for tool, title in list(tools.items())[:4]:
        row(title, *(f"{mb(d['idle'][tool]['rss'])} ({mb(d['idle'][tool]['anon'])}), {mb(d['idle'][tool]['peak'])}" for d in data.values()))
    print("\n| one second without work before every call, 60 calls: median (p95) |" + "".join(f" {r} |" for r in REPOS) + "\n| --- |" + " ---: |" * 3)
    pause = {r: load(r, "pause")["samples"] for r in REPOS}
    for tool, title in tools.items():
        row(title, *(f"{ms(median(walls(d[tool])))} ({ms(p95(walls(d[tool])))}), CPU {ms(total_cpu(d[tool]))}" for d in pause.values()))
    for repo, d in data.items():
        print(f"\n{repo}: load {d['load'][0][0]:.1f} to {d['load'][1][0]:.1f}", end="")
    if not (RESULTS / "galaxy-edit.json").exists():
        return
    print("\n\n### After an edit\n\n| median (minimum to maximum), shows the edit |" + "".join(f" {r} |" for r in REPOS) + "\n| --- |" + " ---: |" * 3)
    edits = {r: load(r, "edit")["rows"] for r in REPOS}
    for tool, call, title in (("ng-mcp", 1, "**`ng mcp`**, first call"), ("ng-mcp", 2, "second call, right after it"), ("ng-mcp", 3, "first call 2.5 s later"),
                              ("ng-mcp", 4, "every call from then on"), ("ng", 1, "`ng search`, first process"), ("semble", 1, "semble, default, as it is"),
                              ("semble, loaded again", 1, "semble, default, loads its index again"), ("semble-all, loaded again", 1, "semble, all content, the same")):
        cells = []
        for rows in edits.values():
            rows = [r for r in rows if (r["tool"], r["call"]) == (tool, call)]
            cells.append(f"{low_high(rows, 'wall')}, {sum(r['seen'] for r in rows)} of {len(rows)}")
        row(title, *cells)
    print("\n### Memory of `ng mcp`\n\n| RSS (anonymous) |" + "".join(f" {r} |" for r in REPOS) + "\n| --- |" + " ---: |" * 3)
    memories = {r: load(r, "memory") for r in REPOS}
    for i, at in enumerate(x["calls"] for x in memories["juju"]["rows"]):
        if at in (0, 1, 10, 100, 200, 500, 1000, 1100):
            row(f"after {at:,} calls", *(f"{mb(m['rows'][i]['rss'])} ({mb(m['rows'][i]['anon'])})" for m in memories.values()))
    row("peak", *(mb(m["rows"][-1]["peak"]) for m in memories.values()))
    print("\n### Where the time goes\n\n| mean, ms |" + "".join(f" {r} |" for r in REPOS) + "\n| --- |" + " ---: |" * 3)
    stages = {r: load(r, "stages")["rows"] for r in REPOS}
    for name in dict.fromkeys(name for rows in stages.values() for x in rows for name in x):
        row(name, *(f"{statistics.mean(x.get(name, 0) for x in rows):.2f}" for rows in stages.values()))
    print("\n### `grep` and `ast`\n\n| median on t3code | tool of the server | command |\n| --- | ---: | ---: |")
    rows = load("t3code", "child")["rows"]
    for call in dict.fromkeys(r["call"] for r in rows):
        row(f"`ng {call}`", *(ms(median(r["wall"] for r in rows if (r["call"], r["kind"]) == (call, kind))) for kind in ("server", "command")))


if __name__ == "__main__":
    main()
