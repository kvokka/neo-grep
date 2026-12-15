"""All weights fitted on five of the six sets and judged on the sixth, semble's by repository in five folds. On the recipe of 043. $P/refit.py"""
from scipy.optimize import minimize

from wide043 import *  # noqa: F403

FULL = np.append(WEIGHTS, [3.0, 0.0])  # quoted, and whether the file is documentation


def features(o):
    """After the gate, as the last step has them, for a query that is no symbol."""
    has = any(n in o["wanted"] for d in o["defs"] for n, *_ in d)
    x = o["x"].copy()
    x[:, 8:] *= 0.0 if o["said"] >= l35.SAID else o["gate"]
    quoted = np.zeros(len(x))
    for f, _, v in o["quotes"]:
        quoted[f] = max(quoted[f], v)
    return np.column_stack([x, np.maximum(quoted - 0.3, 0) / 0.7, o["prose"]]), has


def fit(items, l2, free):
    sizes = np.cumsum([0] + [len(x) for x, _, _ in items])
    X, Y = np.concatenate([x for x, _, _ in items]), np.concatenate([y / y.sum() for _, y, _ in items])
    at, n = np.repeat(np.arange(len(items)), np.diff(sizes)), defaultdict(int)
    for *_, g in items:
        n[g] += 1
    q = np.array([1 / n[g] for *_, g in items])
    q *= len(items) / q.sum()

    def loss(v):
        w = FULL.copy()
        w[free] = v
        z = X @ w
        top = np.maximum.reduceat(z, sizes[:-1])
        e = np.exp(z - top[at])
        s = np.add.reduceat(e, sizes[:-1])
        g = X.T @ (q[at] * (e / s[at] - Y))
        return -(q[at] * Y * (z - top[at] - np.log(s)[at])).sum() + l2 * ((w - FULL) ** 2).sum(), g[free] + 2 * l2 * (v - FULL[free])

    w = FULL.copy()
    w[free] = minimize(loss, FULL[free], jac=True, method="L-BFGS-B").x
    return w


if __name__ == "__main__":
    P = {k: build(o, (("bm", 32),), 2) for k, o in wide().items()}
    old = run(P, step=step, **KEPT)
    items = []
    for r, i, s, c, targets, _ in TASKS:
        o = P[r, i]
        if l31.is_symbol(bare(o["query"])):
            items.append(None)
            continue
        grade = {t["path"]: t.get("grade", 2) for t in sorted(targets, key=lambda t: t.get("grade", 2))}
        y = np.array([max((g for p, g in grade.items() if q == p or q.endswith("/" + p) or p.endswith("/" + q)), default=0) for q in o["paths"]], float)
        items.append((features(o)[0], y, s))
    folds = {r: n % 5 for n, r in enumerate(sorted({t[0] for t in TASKS}))}
    fold = np.array([f"semble{folds[t[0]]}" if t[2] == "semble" else t[2] for t in TASKS])
    for name, free in (("the 13 of 040 and quoted", list(range(14))), ("with documentation", list(range(15))), ("documentation alone", [14])):
        for l2 in (1.0, 10.0):
            new, ws = old.copy(), {}
            for f in sorted(set(fold)):
                ws[f] = fit([x for x, g in zip(items, fold) if x is not None and g != f and x[1].sum() > 0], l2, free)
            for n, t in enumerate(TASKS):
                if items[n] is not None:
                    x = items[n][0]
                    new[n] = measure(t[2], step(P[t[0], t[1]], **{**KEPT, "says": 0}, value=lambda o, _, g: x @ ws[fold[n]]), t[4])  # noqa: B023
            line(f"{name}, l2 {l2}", new, old)
            print("   weights for velox:", " ".join(f"{n} {v:.2f}" for n, v in zip([*NAMES, "quoted", "doc"], ws["velox"])), flush=True)
