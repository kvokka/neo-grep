"""Rounds against `ng` as shipped: report.py ROUND... Differences of NDCG@10 with 95% intervals. For every variant a line with the
weights of today and one with its own weights, fitted on the other sets (`all`: all 14). `even`: its own weights against the
models of today with theirs, fitted in the same way."""
import json
import sys

import numpy as np

from common import OWN, Draws, cell

TASKS = [json.loads(x) for x in (OWN / "tasks.jsonl").read_text().splitlines()]
SET, REPO, CLASS = (np.array([t[k] for t in TASKS]) for k in ("set", "repo", "class"))
SEMBLE = SET == "semble"
MARGIN = -0.005


def rounds(names):
    for name in names:
        for x in (OWN / f"rows/{name}.jsonl").read_text().splitlines():
            yield json.loads(x)


def groups():
    """(name, queries, column, draws): the levels of the threshold, then the classes."""
    s, t = np.flatnonzero(SEMBLE), np.flatnonzero(~SEMBLE)
    yield "semble file", s, 0, Draws(REPO[s], True)
    yield "trees file", t, 0, Draws(REPO[t], False)
    yield "trees span", t, 1, Draws(REPO[t], False)
    for c in dict.fromkeys(CLASS[s]):
        at = s[CLASS[s] == c]
        yield f"semble {c}", at, 0, Draws(REPO[at], True)
    for c in sorted(set(CLASS[t])):
        at = t[CLASS[t] == c]
        for level, column in (("file", 0), ("span", 1)):
            yield f"{c} {level}", at, column, Draws(REPO[at], False)


GROUPS = list(groups())


def verdict(new, old):
    """The intervals of every group, and which of A, B, C hold for accuracy."""
    found = {name: draws.interval((new - old)[at, column]) for name, at, column, draws in GROUPS}
    main = [found[k] for k in ("semble file", "trees file", "trees span")]
    lost = [k for k, v in found.items() if k not in ("semble file", "trees file", "trees span") and v[2] < 0]
    better = main[0][1] > 0 and main[1][1] > 0 and main[2][1] >= MARGIN
    level = min(v[1] for v in main) >= MARGIN
    return found, ("A" if better else "") + ("B" if level else "") + ("C" if not lost else ""), lost


def shipped(key="today"):
    return np.array(next(v for v in rounds(["today"]))[key])


if __name__ == "__main__":
    old = shipped()
    for name, at, column, draws in GROUPS[:3]:
        print(f"shipped, {name}: {draws.mean(old[at, column]):.4f}, {len(at)} queries")
    for v in rounds(sys.argv[1:]):
        print(f"\n{v['name']}   factors {v['whole']}")
        for key in ("today", "fitted", "even", "all"):
            fit = "fitted" if key == "even" else key
            if fit in v:
                new = np.array(v[fit])
                found, letters, lost = verdict(new, shipped("fitted") if key == "even" else old)
                main = " | ".join(cell(found[k]) for k in ("semble file", "trees file", "trees span"))
                lines = new[~SEMBLE, 2].mean() - old[~SEMBLE, 2].mean()
                print(f"  {key:7}{main} | {letters or '-':3} lines {lines:+.1f} | " + ", ".join(f"{k} {cell(found[k])}" for k in lost))
