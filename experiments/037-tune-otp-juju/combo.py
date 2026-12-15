"""All that 037 found, together. $P/combo.py"""
from said import *  # noqa: F403

NOW = dict(read=64, fv=0, per=0, w_cv=0.0, w_said=0.0, floor=0.3, gated=True, pool_gated=False, least=5)


def files_of(repo, o, read=64, fv=0, per=0, w_cv=0.0, w_said=0.0, floor=0.3, gated=True, pool_gated=False, least=5, w_fv=0.0, unsaid=True):
    """The candidates of a query under these settings, ready for `results`."""
    query = bare(o["query"])
    if l31.is_symbol(query):
        return build(o, pick(o))
    gate = 0.0 if o["said"] >= l35.SAID else o["gate"]
    k = 1 - gate if gated else 1.0
    long = len(query.split()) >= least and not (pool_gated and gate > 0)
    p = pick(o, fv=fv) if long else pick(o)
    m = build2(o, pool=p, read=read if long else 64, fv=fv if long else 0, per=per if long else 0, w_cv=w_cv * k * (1 - o["said"] if unsaid else 1) if long else 0, w_fv=w_fv if long else 0)
    if w_said and len(o["query"].split()) > 1:
        m["plus"] = m["plus"] + w_said * k * np.maximum(says(o, read if long else 64)[p] - floor, 0) / (1 - floor)
    return m


def run5(W, tasks=TASKS, last=dict(member=True, kind=True), **kw):  # noqa: B006
    rows = []
    for r, i, s, c, t, _ in tasks:
        m = files_of(r, W[r, i], **kw)
        rows.append(measure(s, results(m, value=lambda o, x, g: x @ WEIGHTS + m.get("plus", 0), **last), t))  # noqa: B023
    return np.array(rows)


if __name__ == "__main__":
    W = wide()
    ready(W)
    attach(W)
    old = run_pool(W, {}, TASKS, dict(member=True, kind=True))
    for kw in [dict(w_said=w, floor=f) for w in (2, 3, 4) for f in (0.0, 0.2, 0.3, 0.4)]:
        line(f"{kw}", run5(W, **kw), old)
    use(W, "pow.5")
    print()
    both = dict(w_said=3, floor=0.3)
    for kw in (dict(), dict(read=64, fv=64, per=1), dict(read=64, fv=64, per=1, w_cv=2), dict(read=32, fv=32, per=1), *(dict(read=32, fv=32, per=1, w_cv=w) for w in (1, 2, 3)), dict(read=32, fv=32, per=1, w_cv=2, pool_gated=True),
               dict(read=40, fv=24, per=1, w_cv=2), dict(read=48, fv=16, per=1, w_cv=2), dict(read=24, fv=40, per=1, w_cv=2), dict(read=32, fv=32, per=1, w_cv=2, unsaid=False), dict(read=32, fv=32, per=1, w_cv=2, least=3), dict(read=64, fv=0, per=0, w_cv=2)):
        line(f"said 3 {kw}"[:52], run5(W, **both, **kw), old)
