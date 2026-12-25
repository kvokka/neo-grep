"""The two binaries, and the competitors, on every set and class: table.py OUT_OF_BINARY[,OUT_OF_BINARY] [others]. Reads what binary.py
and others.py kept. `others`: also `ng` against each competitor on the same queries."""
import json
import sys

import numpy as np

from common import CLOSED, OWN, Draws, cell
from report import MARGIN


def load(path):
    rows = [json.loads(x) for p in path.split(",") for x in (OWN / f"rows/{p}.jsonl").read_text().splitlines()]
    return rows, {k: np.array([r[k] for r in rows]) for k in ("set", "repo", "class")}


def levels(of, at):
    """(name, queries, column, draws) of a table of queries: the two families, every tree, every class."""
    semble = of["set"] == "semble"
    closed = np.isin(of["repo"], CLOSED)
    families = [("semble's repositories", at & semble, True), ("trees", at & ~semble, False)]
    families += [("the four closed trees", at & closed, False)]
    families += [(f"  {t}", at & (of["repo"] == t), False) for t in dict.fromkeys(of["repo"][~semble])]
    families += [(f"  semble {c}", at & semble & (of["class"] == c), True) for c in dict.fromkeys(of["class"][semble])]
    families += [(f"  {c}", at & ~semble & (of["class"] == c), False) for c in sorted(set(of["class"][~semble]))]
    for name, which, by_group in families:
        which = np.flatnonzero(which)
        if len(which):
            draws = Draws(of["repo"][which], by_group)
            for level, column in (("file", 0),) if by_group else (("file", 0), ("span", 1)):
                yield f"{name} {level}", which, column, draws


def compare(of, new, old, title):
    print(f"\n{title}")
    for name, at, column, draws in levels(of, np.ones(len(new), bool)):
        d = (new - old)[at, column]
        found = draws.interval(d)
        mark = "" if name.startswith("  ") else f"  lower bound {'at or above' if found[1] >= MARGIN else 'BELOW'} {MARGIN}"
        print(f"{name:32}{len(at):5} {draws.mean(old[at, column]):.4f} -> {draws.mean(new[at, column]):.4f}  {cell(found)}  {(d > 1e-9).sum()} better, {(d < -1e-9).sum()} worse{mark}")
    trees = of["set"] != "semble"
    print(f"lines in the top 5 on the trees: {old[trees, 2].mean():.1f} -> {new[trees, 2].mean():.1f}")


if __name__ == "__main__":
    rows, of = load(sys.argv[1])
    main, small = (np.array([r["rows"][b] for r in rows]) for b in ("ng-main", "ng-4bit"))
    compare(of, small, main, "main -> 4 bits")
    for tool in ("semble", "semble-all", "zvec-grep", "zvec-grep-short") if "others" in sys.argv else ():
        path = OWN / f"rows/others-{tool}.jsonl"
        theirs = {r["id"]: r["row"] for r in map(json.loads, path.read_text().splitlines())}
        assert len(theirs) == len(rows), (tool, len(theirs))
        compare(of, main, np.array([theirs[r["id"]] for r in rows]), f"{tool} -> main")
