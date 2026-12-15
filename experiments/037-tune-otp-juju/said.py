"""The share of the query that a chunk says word for word, as a feature of its file. $P/said.py"""
from grid import *  # noqa: F403


def attach(W):
    for r in {k[0] for k in W}:
        paths = [f[0] for f in json.loads((CACHE / "dump" / r / "files.json").read_text())["files"]]
        assert paths
        for i, rows in enumerate(json.loads((CACHE / "dump" / r / "said.json").read_text())):
            at = {int(f): n for n, f in enumerate(W[r, i]["ids"])}
            W[r, i]["says"] = [(at[f], c, v) for f, c, v in rows if f in at]


def says(o, depth):
    v = np.zeros(len(o["ids"]))
    for f, _, x in o["says"][:depth]:
        v[f] = max(v[f], x)
    return v


def run4(W, weight, floor=0.0, depth=64, base=None, in_file=0.0, least=2, tasks=TASKS):
    rows = []
    for r, i, s, c, t, _ in tasks:
        o = W[r, i]
        symbol = l31.is_symbol(bare(o["query"]))
        kw = base if base and is_long(o) else dict(read=64, fv=0, per=0)
        p = pick(o, fv=kw["fv"])
        m = build2(o, pool=p, **kw)
        if not symbol and len(o["query"].split()) >= least:
            v = says(o, depth)[p]
            m["plus"] = m["plus"] + weight * np.maximum(v - floor, 0) / (1 - floor)
            if in_file:
                for f, ch, x in o["says"][:depth]:
                    if f in set(p.tolist()):
                        j = int(np.searchsorted(p, f))
                        m["s"][j] = m["s"][j].copy()
                        m["s"][j][ch] *= 1 + in_file * x
        rows.append(measure(s, results(m, value=lambda o, x, g: x @ WEIGHTS + m["plus"], member=True, kind=True), t))  # noqa: B023
    return np.array(rows)


if __name__ == "__main__":
    W = wide()
    ready(W)
    attach(W)
    old = run_pool(W, {}, TASKS, dict(member=True, kind=True))
    for kw in [dict(weight=w) for w in (1, 2, 3, 4, 6)] + [dict(weight=w, floor=f) for w in (2, 4) for f in (0.3, 0.5)] + [dict(weight=2, depth=32), dict(weight=2, depth=128), dict(weight=0, in_file=0.5), dict(weight=2, in_file=0.5)]:
        line(f"said {kw}", run4(W, **kw), old)
