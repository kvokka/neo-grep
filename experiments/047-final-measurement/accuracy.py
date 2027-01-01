"""Compares the runs of this binary with those stored for recipe 043, query by query. Usage: accuracy.py STORED NEW HALVES.json"""
import json, statistics, sys

stored, new = (json.load(open(p))["queries"] for p in sys.argv[1:3])
halves = json.load(open(sys.argv[3]))
bench = "repo" in new[0]
key = (lambda r: (r["repo"], r["query"])) if bench else (lambda r: r["id"])
if [*map(key, stored)] != [*map(key, new)] or any("error" in r for r in new):
    sys.exit("Missing, reordered or failed benchmark queries")
part = (lambda r: r["repo"] if bench else r["id"])  # noqa: E731
levels = {"NDCG@10": lambda r: r["ndcg10"]} if bench else {"file": lambda r: r["file"]["ndcg10"], "span": lambda r: r["span"]["ndcg10"]}
drop = ("ms",)
different = [key(r) for o, r in zip(stored, new) if {k: v for k, v in r.items() if k not in drop} != {k: v for k, v in o.items() if k not in drop}]
for level, score in levels.items():
    for half in ("dev", "test", "all"):
        cells = []
        for rows in (stored, new):
            rows = [r for r in rows if half == "all" or (part(r) in halves["dev"]) == (half == "dev")]
            if bench:  # the mean over repositories, as semble counts
                groups = {}
                for r in rows:
                    groups.setdefault(r["repo"], []).append(score(r))
                cells.append((len(groups), statistics.mean(map(statistics.mean, groups.values()))))
            else:
                cells.append((len(rows), statistics.mean(map(score, rows))))
        print(f"{level} {half}: n={cells[1][0]} stored {cells[0][1]:.6f} now {cells[1][1]:.6f} {'equal' if cells[0] == cells[1] else 'DIFFERENT'}")
print(len(new), "queries,", len(different), "with another row (everything but the time)", different[:5])
if different:
    sys.exit(1)
