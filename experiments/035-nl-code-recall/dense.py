"""Recall of a dense table alone: share of the queries with the target file / chunk among the first 10 and 64. `dense.py NAME..`; `blink` is the bundled one."""
import sys

from lab import *  # noqa: F403
from where import rank_in, targets


def table_of(name):
    """(rows, weight of a token in a query, which tokens of a chunk)"""
    base, _, side = name.partition(":")
    if base == "blink":
        return blink(), np.ones(62500, np.float32), side or "code"
    d = np.load(CACHE / f"tables/{base}.npz")
    return d["table"].astype(np.float32), d["weight"].astype(np.float32), side or str(d["side"])


def chunk_rows(r, name):
    e, _, side = table_of(name)
    return unit((r.counts("split", 62500) if side == "split" else r.text + r.head) @ e)


def question(r, i, name):
    e, w, _ = table_of(name)
    ids = r.queries[i]["blink"]
    return unit((w[ids, None] * e[ids]).sum(0, keepdims=True))[0] if ids else np.zeros(256, np.float32)


if __name__ == "__main__":
    ask = [(p, "probe", json.loads(p.read_text())["tasks"]) for d in ("probeask", "probeaskwhole") for p in sorted((CACHE / d).glob("*.json"))]
    sets = {}
    for name in sys.argv[1:]:
        rows = []
        e, w, _ = table_of(name)
        for p, dump, tasks in ask:
            if p.stem == "t3code" or p.stem.startswith("whole") or len(tasks) > 55:
                r = sets.setdefault(p.stem, Repo(p.stem, dump)) if p.stem == "t3code" else Repo(p.stem, dump)
                v = chunk_rows(r, name)
                for i, t in enumerate(tasks):
                    ids = r.queries[i]["blink"]
                    s = v @ unit((w[ids, None] * e[ids]).sum(0, keepdims=True))[0]
                    f, c = targets(r, t)
                    rows.append(("t3" if p.stem == "t3code" else "whole" if p.stem.startswith("whole") else "small", t["overlap"] <= 0.25, rank_in(r.best(s), f) or 1e9, rank_in(s, c) or 1e9))
        r, v = None, None
        r = Repo("t3code")
        v = chunk_rows(r, name)
        for repo, i, c, t in asked():
            if repo == "t3code" and c in ("nl-code", "docs", "cross-lang-misc"):
                s, (f, ch) = v @ question(r, i, name), targets(r, t)
                rows.append((c, False, rank_in(r.best(s), f) or 1e9, rank_in(s, ch) or 1e9))
        print(f"{name:20}", end="")
        for g in ("t3", "whole", "small", "nl-code", "docs", "cross-lang-misc"):
            for low in (True, False) if g in ("t3", "whole", "small") else (False,):
                x = np.array([z[2:] for z in rows if z[0] == g and z[1] == low])
                print(f"{g}{' low' if low else ''} {np.mean(x[:, 0] <= 10):.2f} {np.mean(x[:, 0] <= 64):.2f}/{np.mean(x[:, 1] <= 10):.2f} {np.mean(x[:, 1] <= 64):.2f}", end=" | ")
        print(flush=True)
