"""New features on top of the vector and the pool of 037, weights fitted without the judged set. $P/fit2.py"""
from fit import *  # noqa: F403


def extras(o, pool, read=64, read_more=2):
    """Per file of the pool, of the chunks that Shimmer reads: the best vector, and of the file: rank of its vector, Shimmer of all its chunks."""
    n = len(o["ids"])
    cv, has = np.full(n, 0.0), np.zeros(n, bool)
    for f, c in o["top"][:read]:
        cv[f], has[f] = max(cv[f], o["cv"][f][c]), True
    for f in pool:
        if not has[f]:
            cs = np.argsort(-o["s"][f], kind="stable")[:read_more]
            cv[f] = o["cv"][f][cs].max(initial=0)
    full = np.array([x.max(initial=0) for x in o["shim"]])
    allcv = np.array([x.max(initial=0) for x in o["cv"]])
    return np.stack([l35.scaled(cv[pool]), full[pool] / max(full.max(), 1e-9), l35.scaled(allcv[pool]),
                     1 / (1 + o["rank"]["fv"][pool] / 8), 1 / (1 + o["rank"]["bm"][pool] / 8), o["best"][pool] / max(o["best"].max(), 1e-9)], 1)


EXTRA = ("cv read", "shim all", "cv all", "fv rank", "bm rank", "bm share")

if __name__ == "__main__":
    W = wide()
    ready(W)
    S = dict(member=True, kind=True)
    old = run_pool(W, {}, TASKS, S)
    use(W, "pow.5")
    sets = [t[2] for t in TASKS]
    folds = {name: n % 5 for n, name in enumerate(sorted({t[0] for t in TASKS}))}
    base = run_pool(W, dict(fv=64, read_more=2), TASKS, S)
    line("vector and pool", base, old)
    for pool in (dict(fv=64, read_more=2), dict(fv=64, pv=32, dens=32, read_more=2)):
        rows = rows_of(W, TASKS, pool)
        b = {k: v for k, v in pool.items() if k != "read_more"}
        for m, (r, i, *_) in zip(rows, TASKS):
            if m is not None:
                m["x"] = np.concatenate([m["x"], extras(W[r, i], pick(W[r, i], **b))], 1)
        start = np.concatenate([WEIGHTS, np.zeros(len(EXTRA))])
        for name, free in {"none": [], "old": range(8), "cv read": [*range(8), 13], "shim all": [*range(8), 14], "cv all": [*range(8), 15], "fv rank": [*range(8), 16], "bm rank": [*range(8), 17], "bm share": [*range(8), 18],
                           "new only": range(13, 19), "all": [*range(8), *range(13, 19)]}.items():
            if name == "none":
                line(f"{b} as now", judge(rows, TASKS, base, lambda s, r: start, **S), old)
                continue
            ws = {}
            for s in ("t3code", *NEW):
                keep = [n for n, x in enumerate(sets) if x != s]
                ws[s] = fit([rows[n] for n in keep], [sets[n] for n in keep], 1.0, start, free)
            for k in range(5):
                keep = [n for n, t in enumerate(TASKS) if not (t[2] == "semble" and folds[t[0]] == k)]
                ws["semble", k] = fit([rows[n] for n in keep], [sets[n] for n in keep], 1.0, start, free)
            line(f"{b} fit {name}", judge(rows, TASKS, base, lambda s, r: ws["semble", folds[r]] if s == "semble" else ws[s], **S), old)  # noqa: B023
            print("      ", " ".join(f"{n} {v:.2f}" for n, v in zip((*NAMES, *EXTRA), ws["otp"])))
