"""What replaces the vector of a file when the query is one symbol, or one word. $P/symbols.py"""
from lab040 import *  # noqa: F403


def mentions(o, how):
    """Per file: how much of it is about the query. `s`: BM25F of its chunks."""
    top = max(s.max() for s in o["s"])
    near = [s[s > 0.5 * s.max()] for s in o["s"]]
    v = {"sum": lambda: np.array([s.sum() / top for s in o["s"]]),
         "chunks": lambda: np.array([float((s >= 0.5 * top).sum()) for s in o["s"]]),
         "near": lambda: np.array([len(s) for s in near], float),
         "lines": lambda: o["lines"].astype(float)}[how.split()[0]]()
    return l35.scaled(np.log1p(v))


FVS = {"031, the old vector": lambda o: o["fv1"], "none": lambda o: 0 * o["fv1"], "half": lambda o: 0.5 * o["x"][:, 3]}
for how in ("sum", "chunks", "lines"):
    for w in (0.25, 0.5, 1.0, 1.5, 2.0):
        FVS[f"{how} {w}, no vector"] = lambda o, how=how, w=w: w * mentions(o, how)
        if w <= 1:
            FVS[f"{how} {w} + the vector"] = lambda o, how=how, w=w: w * mentions(o, how) + o["x"][:, 3]
            FVS[f"{how} {w} + half"] = lambda o, how=how, w=w: w * mentions(o, how) + 0.5 * o["x"][:, 3]


def on(P, fv, test):
    return {k: with_fv(o, fv(o)) if test(bare(o["query"])) else o for k, o in P.items()}


TESTS = {"symbol": l31.is_symbol, "symbol or one word": lambda q: l31.is_symbol(q) or len(q.split()) == 1}

if __name__ == "__main__":
    P, Q = candidates(), candidates("probe")
    PT = list(probe_tasks())
    T = [t for t in TASKS if t[3] == "symbol"]
    sem = np.array([t[2] == "semble" for t in T])
    old = run({k: with_fv(o, o["fv1"]) for k, o in P.items()}, T, **RECIPE)[:, 0]
    new = run(P, T, **RECIPE)[:, 0]
    pn = run(Q, PT, **RECIPE)
    pc = np.array([t[3] for t in PT])
    print("031 vector", old[sem].mean(), old[~sem].mean(), "037", new[sem].mean(), new[~sem].mean())
    for tn, test in TESTS.items():
        for name, fv in FVS.items():
            v = run(on(P, fv, test), T, **RECIPE)[:, 0]
            p = run(on(Q, fv, test), PT, **RECIPE) - pn
            d = v - old
            print(f"{tn[:10]:10} {name:28} semble {v[sem].mean():.4f} ({d[sem].mean():+.4f}, {(d[sem] > 1e-9).sum()}/{(d[sem] < -1e-9).sum()}) others {v[~sem].mean():.4f} ({(d[~sem] > 1e-9).sum()}/{(d[~sem] < -1e-9).sum()})"
                  + " probes " + " ".join(f"{c} {p[pc == c][:, 0].mean():+.4f}/{p[pc == c][:, 1].mean():+.4f}" for c in ("member", "kind")), flush=True)
