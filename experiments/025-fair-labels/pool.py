"""Blind pool: the top 5 of four systems, without the results that a label already covers, judged without knowing the source.

    uv run python pool.py build juju otp       # _cache/025/<repo>/blind.json (shown to the judge) and sources.json (not shown)
    uv run python pool.py show juju 0 40       # the candidates of queries 0 to 39, shortened; judge from this
    uv run python pool.py full juju 17 203     # candidates 17 and 203 in full
    uv run python pool.py join juju            # verdicts_<repo>.txt -> <set>/queries-fair.jsonl, pooled.jsonl, statistics
A verdict is a line `<candidate> <grade> [first-last]` in verdicts_<repo>.txt. A candidate without a line was rejected.
"""

import json
import random
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "021-heldout-sets"), str(HERE.parent / "bench")]
from build import words  # noqa: E402
from jev import MAX_LINES, definition, window  # noqa: E402
from repos import REPOS, files, lines, set_dir  # noqa: E402

CACHE = HERE.parent / "_cache" / "025"
RESULTS = HERE.parent / "bench" / "results"
SYSTEMS = ("semble-all", "zvec-grep", "neo-grep", "neo-grep-020")
DEPTH, SEED = 5, 25


def queries(repo, name="queries.jsonl"):
    return [json.loads(t) for t in (set_dir(repo) / name).read_text().splitlines()]


def hits(repo, tool):
    return {q["id"]: q["hits"] for q in json.loads((RESULTS / f"t3-{tool}-{repo}.json").read_text())["queries"]}


def touch(a, b):
    return a[0] == b[0] and a[1] <= b[2] and b[1] <= a[2]


def ranges(repo, query, hit, printed):
    """What the judge reads for a hit. An entity of zvec-grep that is too long to read: its printed lines and its best window."""
    s, e = hit["start_line"], hit["end_line"]
    if e - s < MAX_LINES:
        return [(s, e)]
    return [window(repo, query, hit["path"], s, e), *([(printed["start_line"], printed["end_line"])] if printed else [])]


def build(repo):
    runs, short, known = {t: hits(repo, t) for t in SYSTEMS}, hits(repo, "zvec-grep-short"), set(files(repo))
    blind, sources, counts = [], [], {t: [0, 0, 0] for t in SYSTEMS}
    for q in queries(repo):
        labels = [(r["path"], r["start_line"], r["end_line"]) for r in q["relevant"]]
        groups = []
        for tool, run in runs.items():
            for rank, h in enumerate(run[q["id"]][:DEPTH], 1):
                counts[tool][0] += 1
                if any(touch((h["path"], h["start_line"], h["end_line"]), s) for s in labels):
                    counts[tool][1] += 1
                    continue
                if h["path"] not in known:
                    continue
                counts[tool][2] += 1
                printed = short[q["id"]][rank - 1] if tool == "zvec-grep" else None
                for s, e in ranges(repo, q["query"], h, printed):
                    s, e = definition(repo, h["path"], s, e)
                    new = [h["path"], s, e, {(tool, rank)}]
                    for g in [g for g in groups if touch(g, new)]:  # overlapping results are one candidate
                        groups.remove(g)
                        new = [h["path"], min(g[1], new[1]), max(g[2], new[2]), g[3] | new[3]]
                    groups.append(new)
        random.Random(f"{SEED}-{q['id']}").shuffle(groups)
        for path, s, e, found in groups:
            blind.append({"n": len(blind), "id": q["id"], "path": path, "start_line": s, "end_line": e})
            sources.append(sorted(found))
    out = CACHE / repo
    out.mkdir(parents=True, exist_ok=True)
    (out / "blind.json").write_text(json.dumps(blind))
    (out / "sources.json").write_text(json.dumps({"sources": sources, "counts": counts}))
    print(repo, len(blind), "candidates")


def text(repo, c, ask=None, limit=6, width=92):
    """The passage; if it is long, its first 2 lines and the lines that share most words with the query."""
    rows = [(i, t) for i, t in enumerate(lines(repo, c["path"])[c["start_line"] - 1:c["end_line"]], c["start_line"]) if t.strip()]
    if ask is not None and len(rows) > limit:
        best = sorted(rows[2:], key=lambda r: -len(ask & words(r[1])))[: limit - 2]
        rows = rows[:2] + sorted(best)
    pad = min((len(t) - len(t.lstrip()) for _, t in rows), default=0)
    return "\n".join(f" {i} {t[pad:].rstrip()[:width if ask is not None else 400]}" for i, t in rows)


def show(repo, first, last):
    long = "application/src/%s/java/org/opentripplanner/"  # shortened in the view only
    by_query = defaultdict(list)
    for c in json.loads((CACHE / repo / "blind.json").read_text()):
        by_query[c["id"]].append(c)
    for q in queries(repo)[first:last]:
        print(f"\n=== {q['id']}: {q['query']}")
        for r in q["relevant"]:
            if r["grade"] == 2:
                print(f"  = {r['path']}:{r['start_line']}-{r['end_line']}")
        for c in by_query[q["id"]]:
            path = c["path"].replace(long % "main", "@M/").replace(long % "test", "@T/")
            print(f"[{c['n']}] {path}:{c['start_line']}-{c['end_line']}\n{text(repo, c, words(q['query']))}")


def full(repo, *numbers):
    blind = json.loads((CACHE / repo / "blind.json").read_text())
    for n in numbers:
        c = blind[int(n)]
        print(f"\n[{n}] {c['id']} {c['path']}:{c['start_line']}-{c['end_line']}\n{text(repo, c)}")


def join(repo):
    """Adds the accepted candidates to the labels; counts per system what it brought to the pool and what got a label."""
    blind = json.loads((CACHE / repo / "blind.json").read_text())
    hidden = json.loads((CACHE / repo / "sources.json").read_text())
    runs = {t: hits(repo, t) for t in SYSTEMS}
    accepted = {}
    for t in (HERE / f"verdicts_{repo}.txt").read_text().splitlines():
        row = t.split("#")[0].split()
        if row:
            c = blind[int(row[0])]
            s, e = map(int, row[2].split("-")) if len(row) > 2 else (c["start_line"], c["end_line"])
            assert int(row[0]) not in accepted and row[1] in ("1", "2"), t
            assert s <= e <= len(lines(repo, c["path"])) and touch((c["path"], s, e), (c["path"], c["start_line"], c["end_line"])), t
            accepted[int(row[0])] = {"id": c["id"], "path": c["path"], "start_line": s, "end_line": e, "grade": int(row[1]), "by": "pool-025"}
    qs = queries(repo)
    for q in qs:
        q["relevant"] += [{k: v for k, v in a.items() if k != "id"} for a in accepted.values() if a["id"] == q["id"]]
    (set_dir(repo) / "queries-fair.jsonl").write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in qs))
    rows = [{**c, "sources": s, "grade": accepted.get(c["n"], {}).get("grade", 0)} for c, s in zip(blind, hidden["sources"], strict=True)]
    (HERE / f"pooled_{repo}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    stats = {}
    for tool in SYSTEMS:
        n = {1: 0, 2: 0}
        alone = 0
        for a, c in zip(accepted.values(), accepted, strict=True):
            mine = [h for h in runs[tool][a["id"]][:DEPTH] if touch((h["path"], h["start_line"], h["end_line"]), (a["path"], a["start_line"], a["end_line"]))]
            n[a["grade"]] += len(mine)
            alone += bool(mine) and {t for t, _ in hidden["sources"][c]} == {tool}
        shown, labeled, pooled = hidden["counts"][tool]
        own = sum(tool in {t for t, _ in s} for s in hidden["sources"])
        stats[tool] = {"results": shown, "labeled": labeled, "pooled": pooled, "candidates": own, "grade2": n[2], "grade1": n[1], "only": alone}
        print(repo, tool, stats[tool])
    print(repo, len(blind), "candidates,", len(accepted), "accepted,", sum(a["grade"] == 2 for a in accepted.values()), "of them grade 2, in",
          len({a["id"] for a in accepted.values()}), "queries")
    (CACHE / repo / "stats.json").write_text(json.dumps(stats))


if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "build":
        for r in args:
            build(r)
    elif cmd == "show":
        show(args[0], int(args[1]), int(args[2]))
    elif cmd == "full":
        full(*args)
    elif cmd == "join":
        for r in args:
            join(r)
