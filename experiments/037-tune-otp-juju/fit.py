"""Weights for prose queries, fitted on all sets but one and judged on that one. $P/fit.py"""
from pools import *  # noqa: F403
from scipy.optimize import minimize


def is_prose(o):
    return not o["wanted"] and len(o["query"].split()) >= 5


def rows_of(W, tasks, pool):
    a = {k: pool[k] for k in ("read", "read_more") if k in pool}
    b = {k: v for k, v in pool.items() if k not in a}
    out = []
    for r, i, s, c, t, _ in tasks:
        o = W[r, i]
        if not is_prose(o):
            out.append(None)
            continue
        m = build(o, pick(o, **b), **a)
        gate = 0.0 if m["said"] >= l35.SAID else m["gate"]
        m["x"][:, 8:] *= gate
        m["gate"] = m["said"] = 0.0
        m["gated"] = True
        grade = {}
        for x in t:
            grade[x["path"]] = max(grade.get(x["path"], 0), x.get("grade", 2))
        # semble's labels can be a suffix of the path
        m["y"] = np.array([max((g for p, g in grade.items() if q == p or q.endswith("/" + p) or p.endswith("/" + q)), default=0) for q in m["paths"]], float)
        out.append(m)
    return out


def fit(rows, groups, l2=3.0, start=WEIGHTS, free=range(13)):
    """Listwise softmax; every set counts the same; held near the present weights."""
    free = list(free)
    use = [(m["x"], m["y"] / m["y"].sum(), g) for m, g in zip(rows, groups) if m is not None and m["y"].sum() > 0]
    n = {g: sum(1 for u in use if u[2] == g) for g in set(groups)}
    sizes = np.cumsum([0] + [len(u[0]) for u in use])
    X, P_ = np.concatenate([u[0] for u in use]), np.concatenate([u[1] for u in use])
    at = np.repeat(np.arange(len(use)), np.diff(sizes))
    q = np.array([1 / n[u[2]] for u in use])
    q = q / q.sum() * len(use)

    def loss(v):
        w = start.copy()
        w[free] = v
        z = X @ w
        top = np.maximum.reduceat(z, sizes[:-1])
        e = np.exp(z - top[at])
        s = np.add.reduceat(e, sizes[:-1])
        p = e / s[at]
        value = -(q[at] * P_ * (z - top[at] - np.log(s)[at])).sum()
        g = X.T @ (q[at] * (p - P_))
        return (value + l2 * ((w - start) ** 2).sum()), g[free] + 2 * l2 * (v - start[free])

    best = minimize(loss, start[free], jac=True, method="L-BFGS-B")
    w = start.copy()
    w[free] = best.x
    return w


def judge(rows, tasks, base, weights_of, **last):
    """weights_of(set, repo): the fitted weights for a query of it; queries that are no prose keep their base score."""
    out = base.copy()
    for n, (m, (r, i, s, c, t, _)) in enumerate(zip(rows, tasks)):
        if m is not None:
            w = weights_of(s, r)
            out[n] = measure(s, results({**m, "said": 1.0}, value=lambda o, x, g: m["x"] @ w, **last), t)  # noqa: B023
    return out


if __name__ == "__main__":
    W = wide()
    ready(W)
    S = dict(member=True, kind=True)
    base = run_pool(W, {}, TASKS, S)
    sets = [t[2] for t in TASKS]
    prose = [is_prose(W[t[0], t[1]]) for t in TASKS]
    print("prose", {s: sum(p for p, x in zip(prose, sets) if x == s) for s in set(sets)})
    folds = {t[0]: hash_ % 5 for hash_, t in enumerate(sorted({(t[0],) for t in TASKS}))}
    for pool in (dict(), dict(fv=64, read_more=1), dict(fv=64, read_more=4), dict(fv=128, dens=64, read_more=2), dict(fv=128, cv=64, shim=64, read_more=100)):
        rows = rows_of(W, TASKS, pool)
        compare(f"{pool}, weights as now", judge(rows, TASKS, base, lambda s, r: WEIGHTS, **S), base, classes=False)
        for l2 in (1.0, 10.0):
            # semble: by repository; the others: whole sets
            ws = {}
            for s in ("t3code", *NEW):
                keep = [n for n, x in enumerate(sets) if x != s]
                ws[s] = fit([rows[n] for n in keep], [sets[n] for n in keep], l2)
            for k in range(5):
                keep = [n for n, t in enumerate(TASKS) if not (t[2] == "semble" and folds[t[0]] == k)]
                ws["semble", k] = fit([rows[n] for n in keep], [sets[n] for n in keep], l2)
            new = judge(rows, TASKS, base, lambda s, r: ws["semble", folds[r]] if s == "semble" else ws[s], **S)  # noqa: B023
            compare(f"{pool}, l2 {l2}, held-out fit", new, base, classes=l2 == 1.0)
            print("   ", " ".join(f"{n} {v:.2f}" for n, v in zip(NAMES, ws["otp"])))
