"""What each part gives on top of the others, only for queries that say much (idf sum of 30 or more). $P/ablation.py"""
from combo import *  # noqa: F403


def specific(repo, o, **kw):
    return files_of(repo, o, **kw) if o["gate"] == 0 else build(o, pick(o))


def run6(W, tasks=TASKS, last=dict(member=True, kind=True), **kw):  # noqa: B006
    rows = []
    for r, i, s, c, t, _ in tasks:
        m = specific(r, W[r, i], **kw)
        rows.append(measure(s, results(m, value=lambda o, x, g: x @ WEIGHTS + m.get("plus", 0), **last), t))  # noqa: B023
    return np.array(rows)


def diff(name, a, b):
    sets, cls = np.array([t[2] for t in TASKS]), np.array([t[3] for t in TASKS])
    d = a - b
    big = sets != "semble"
    print(f"{name:34} three sets {interval(d[big][:, 0])} / {interval(d[big][:, 1])} better {(d[big][:, 1] > 1e-9).sum()} worse {(d[big][:, 1] < -1e-9).sum()} | " + " ".join(f"{s} {d[sets == s][:, 0].mean():+.4f}/{d[sets == s][:, 1].mean():+.4f}" for s in ("t3code", *NEW))
          + f" | semble {d[~big][:, 0].mean():+.4f} | " + " ".join(f"{c} {d[big & (cls == c)][:, 0].mean():+.3f}/{d[big & (cls == c)][:, 1].mean():+.3f}" for c in ("nl-code", "docs", "cross-lang-misc", "config-error", "nl-ident")), flush=True)


if __name__ == "__main__":
    W = wide()
    ready(W)
    attach(W)
    none = dict(member=True, kind=True)
    old = run_pool(W, {}, TASKS, none)
    for full in (dict(read=40, fv=24, per=1, w_cv=2, w_said=3), dict(read=64, fv=64, per=1, w_cv=2, w_said=3), dict(read=48, fv=32, per=1, w_cv=2, w_said=3), dict(read=48, fv=32, per=1, w_cv=2, w_said=2)):
        use(W, "pow.5")
        best = run6(W, **full)
        print(full)
        diff("all against none", best, old)
        for part, kw in {"w_cv": dict(w_cv=0), "w_said": dict(w_said=0), "pool": dict(fv=0, per=0, read=64), "reading the pool": dict(per=0)}.items():
            diff(f"{part} on top of the rest", best, run6(W, **(full | kw)))
        use(W, "pow1")
        diff("pow.5 on top of the rest", best, run6(W, **full))
