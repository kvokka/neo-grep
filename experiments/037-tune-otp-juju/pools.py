"""Wider pools of candidates on the wide table. $P/pools.py"""
from wide import *  # noqa: F403


def pick(o, chunks=128, files=64, texts=64, **more):
    """Positions of the pool: the files of the best chunks and the best files by BM25F, and the best by other lists (dens=, fv=, shim=, cv=, pv=, dn=)."""
    mask = np.zeros(len(o["ids"]), bool)
    mask[np.isin(o["ids"], o["of128"][:chunks])] = True
    mask |= (o["rank"]["bm"] < files) & (o["best"] > 0)
    for n, k in more.items():
        mask |= o["rank"][n] < k
    return np.flatnonzero(mask & np.array([len(s) > 0 for s in o["s"]]))


def use(W, way):
    """Makes this vector the one of every file."""
    for o in W.values():
        o["x"][:, F["file_vec"]], o["rank"]["fv"] = o["vec"][way]


def ready(W):
    """Adds what `pick` and `prepared` need."""
    for o in W.values():
        o["best"] = np.array([s.max(initial=0) for s in o["s"]])
        order = np.concatenate([s for s in o["s"]])
        at = np.repeat(np.arange(len(o["ids"])), [len(s) for s in o["s"]])
        top = np.argsort(-order, kind="stable")[:256]
        top = top[order[top] > 0]
        o["of128"] = o["ids"][at[top]]
        first = np.cumsum([0] + [len(s) for s in o["s"]])
        o["top"] = [(int(at[t]), int(t - first[at[t]])) for t in top]


def build(o, pool, read=64, read_more=0):
    """The form of last.prepare for another pool. read: chunks that Shimmer reads, best by BM25F; read_more: and as many of every file of the pool without one."""
    x = o["x"][pool].astype(float)
    shim = np.zeros(len(o["ids"]))
    has = np.zeros(len(o["ids"]), bool)
    for f, c in o["top"][:read]:
        shim[f], has[f] = max(shim[f], o["shim"][f][c]), True
    n = min(read, len(o["top"]))
    if read_more:
        for f in pool:
            if not has[f]:
                cs = np.argsort(-o["s"][f], kind="stable")[:read_more]
                n += len(cs)
                shim[f] = o["shim"][f][cs].max(initial=0)
    x[:, F["shimmer"]] = shim[pool] / max(shim.max(), 1e-9)
    for f in ("file_vec", "path_vec"):
        x[:, F[f]] = l35.scaled(x[:, F[f]])
    get = lambda n: [o[n][f] for f in pool]  # noqa: E731
    return {"query": o["query"], "wanted": o["wanted"], "gate": o["gate"], "said": o["said"], "x": x, "paths": get("paths"), "defs": get("defs"),
            "chunks": get("chunks"), "s": get("s"), "shim": get("shim"), "cv": get("cv"), "read": n, "texts": ()}


def run_pool(W, kw, tasks=TASKS, pre={}, **last):  # noqa: B006
    a = {k: kw[k] for k in ("read", "read_more") if k in kw}
    b = {k: v for k, v in kw.items() if k not in a}
    rows = []
    for r, i, s, c, t, _ in tasks:
        o = W[r, i]
        rows.append(measure(s, results(build(o, pick(o, **b), **a), **pre, **last), t))
    return np.array(rows)


if __name__ == "__main__":
    W = wide()
    ready(W)
    S = dict(member=True, kind=True)
    tasks = [t for t in TASKS if t[2] != "semble"] if "quick" in sys.argv else TASKS
    old = run_pool(W, {}, tasks, S)
    print("table against prepared", np.abs(old - run(prepared(), tasks, **S)).max(0))
    for kw in (dict(chunks=256, files=128), dict(dens=64), dict(shim=64), dict(cv=64), dict(fv=16), dict(fv=32), dict(fv=64), dict(fv=128), dict(fv=32, read_more=1), dict(fv=64, read_more=1), dict(fv=64, read_more=4), dict(fv=64, dens=64, read_more=4), dict(fv=64, dens=64, shim=64, cv=64, read_more=100)):
        compare(str(kw), run_pool(W, kw, tasks, S), old, tasks, classes="quick" in sys.argv)
