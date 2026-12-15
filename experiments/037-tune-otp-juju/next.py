"""After the freeze, tuning data only: new weights just for queries that say much (idf sum of 30 or more, no symbol), fitted without the judged set, against recipe 037. $P/next.py"""
from fit import *  # noqa: F403
from ablation import diff
from grid import more, texts
from maxsim import run7

if __name__ == "__main__":
    W = wide()
    ready(W)
    use(W, "pow.5")
    base = run7(W)
    sets = [t[2] for t in TASKS]
    folds = {name: n % 5 for n, name in enumerate(sorted({t[0] for t in TASKS}))}
    for read, fv, per in ((64, 0, 0), (64, 64, 2), (64, 64, 1), (40, 24, 1)):
        rows, n = [], []
        for r, i, s, c, t, _ in TASKS:
            o = W[r, i]
            if o["gate"] > 0 or l31.is_symbol(bare(o["query"])):
                rows.append(None)
                continue
            p = pick(o, fv=fv)
            m = build(o, p, read=read, read_more=per)
            grade = {}
            for x in t:
                grade[x["path"]] = max(grade.get(x["path"], 0), x.get("grade", 2))
            m["x"][:, 8:] = 0
            m["x"] = np.concatenate([m["x"], more(o, p, read, (fv, per) if per else None)[:, None]], 1)
            m["y"] = np.array([max((g for q, g in grade.items() if q == f or f.endswith("/" + q) or q.endswith("/" + f)), default=0) for f in m["paths"]], float)
            rows.append(m)
            n.append(texts(o, p, read, (fv, per) if per else None))
        start = np.append(WEIGHTS, 0.0)
        for free, name in (([*range(8), 13], "all weights"), ([0, 1, 2, 3, 13], "bm dens shimmer vectors")):
            for l2 in (1.0, 4.0):
                ws = {s: fit([m for m, x in zip(rows, sets) if x != s], [x for x in sets if x != s], l2, start, free) for s in ("t3code", *NEW)}
                for k in range(5):
                    keep = [j for j, t in enumerate(TASKS) if not (t[2] == "semble" and folds[t[0]] == k)]
                    ws["semble", k] = fit([rows[j] for j in keep], [sets[j] for j in keep], l2, start, free)
                new = judge(rows, TASKS, base, lambda s, r: ws["semble", folds[r]] if s == "semble" else ws[s], member=True, kind=True)  # noqa: B023
                diff(f"{np.mean(n):.0f} texts ({read}+{per}x{fv}), {name}, l2 {l2}", new, base)
        print("    ", " ".join(f"{n} {v:.2f}" for n, v in zip((*NAMES, "cv"), ws["otp"])))
