"""The vector of the chunks that are read anyway as one more feature, with a budget of texts. Weights by hand, the old ones stay. $P/grid.py"""
from pools import *  # noqa: F403


def is_long(o, least=5):
    return not l31.is_symbol(bare(o["query"])) and len(o["query"].split()) >= least


def more(o, pool, read, read_more):
    """Best vector of a read chunk per file of the pool, scaled like the vector of the file. Files without a read chunk: 0."""
    n = len(o["ids"])
    cv, has = np.full(n, -1.0), np.zeros(n, bool)
    for f, c in o["top"][:read]:
        cv[f], has[f] = max(cv[f], o["cv"][f][c]), True
    if read_more:
        for f in pool:
            if not has[f] and o["rank"]["fv"][f] < read_more[0]:
                cs = np.argsort(-o["s"][f], kind="stable")[: read_more[1]]
                cv[f], has[f] = o["cv"][f][cs].max(initial=-1), True
    got = cv[has]
    lo, hi = got.min(initial=1), got.max(initial=0)
    return np.where(has, (cv - lo) / max(hi - lo, 1e-6), 0)[pool]


def texts(o, pool, read, read_more):
    has = {f for f, _ in o["top"][:read]}
    return min(read, len(o["top"])) + (sum(min(read_more[1], len(o["s"][f])) for f in pool if f not in has and o["rank"]["fv"][f] < read_more[0]) if read_more else 0)


def build2(o, read, fv, per, w_cv=0.0, w_fv=0.0, unsaid=False, pool=None):
    """As pools.build, but only files that the vector brings are read on top of the `read` best chunks."""
    p = pick(o, fv=fv) if pool is None else pool
    m = build(o, p, read=read)
    shim, has = np.zeros(len(o["ids"])), np.zeros(len(o["ids"]), bool)
    for f, c in o["top"][:read]:
        shim[f], has[f] = max(shim[f], o["shim"][f][c]), True
    for f in p:
        if per and not has[f] and o["rank"]["fv"][f] < fv:
            cs = np.argsort(-o["s"][f], kind="stable")[:per]
            shim[f] = o["shim"][f][cs].max(initial=0)
    m["x"][:, F["shimmer"]] = shim[p] / max(shim.max(), 1e-9)
    k = 1 - o["said"] if unsaid else 1.0
    m["plus"] = k * (w_cv * more(o, p, read, (fv, per) if per else None) + w_fv * m["x"][:, F["file_vec"]])
    m["n"] = texts(o, p, read, (fv, per) if per else None)
    return m


def run2(W, tasks=TASKS, least=5, only=None, pre=dict(member=True, kind=True), **kw):  # noqa: B006
    rows, n = [], []
    for r, i, s, c, t, _ in tasks:
        o = W[r, i]
        if is_long(o, least):
            m = build2(o, **kw)
            n.append(m["n"])
            rows.append(measure(s, results(m, value=lambda o, x, g: x @ WEIGHTS + m["plus"], **pre), t))  # noqa: B023
        else:
            rows.append(measure(s, results(build(o, pick(o)), **pre), t))
    return np.array(rows), np.mean(n)


if __name__ == "__main__":
    W = wide()
    ready(W)
    old = run_pool(W, {}, TASKS, dict(member=True, kind=True))
    use(W, "pow.5")
    for read, fv, per in ((64, 64, 2), (64, 64, 1), (48, 32, 1), (32, 32, 1), (32, 64, 1), (64, 32, 2), (32, 32, 2)):
        for w_cv in (0, 1, 2, 3):
            for unsaid in (False, True):
                if w_cv or not unsaid:
                    new, n = run2(W, read=read, fv=fv, per=per, w_cv=w_cv, unsaid=unsaid)
                    line(f"read {read} + {per} of {fv}, cv {w_cv}{' unsaid' if unsaid else ''}, {n:.0f} texts", new, old)
