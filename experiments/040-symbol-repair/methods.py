"""The count of the name instead of the vector, only where a candidate defines the name; names with a typo. $P/methods.py"""
from symbols import *  # noqa: F403


def defined(o, names):
    return any(n in names for d in o["defs"] for n, *_ in d)


def one_word(q):
    return bool(l31.IDENTIFIER.match(q))


def near(o):
    """If nobody defines the symbol as it is written: the definitions with the same stems."""
    if not l31.is_symbol(bare(o["query"])) or defined(o, set(o["wanted"])):
        return o
    last = re.split(r"[.:>\\]", bare(o["query"]))[-1]
    best = [f for f, x in enumerate(o["x"]) if x[F["def_name"]] > 1 - 1e-6]
    if not best or last != bare(o["query"]):
        return o
    ratio = lambda a, b: __import__("difflib").SequenceMatcher(None, a.lower().replace("_", ""), b.lower().replace("_", "")).ratio()  # noqa: E731
    names = {n for f in best for n, *_ in o["defs"][f] if ratio(n, last) > 0.8}
    x = o["x"].copy()
    x[:, F["ex_func"]] = [float(any(fn and n in names for n, _, fn in d)) for d in o["defs"]]
    return o | {"wanted": [*o["wanted"], *names], "x": x}


def made(o, how, test, w=1.0):
    q = bare(o["query"])
    names = {re.split(r"[.:>\\]", q)[-1], *o["wanted"]}
    ok = {"symbol": l31.is_symbol(q), "word": l31.is_symbol(q) or one_word(q)}[test] and defined(o, names)
    return with_fv(o, w * mentions(o, how)) if ok else o


if __name__ == "__main__":
    P, Q = candidates(), candidates("probe")
    PT = list(probe_tasks())
    old = run({k: with_fv(o, o["fv1"]) for k, o in P.items()}, **RECIPE)
    base, pn = run(P, **RECIPE), run(Q, PT, **RECIPE)
    pc, cls, sets = np.array([t[3] for t in PT]), np.array([t[3] for t in TASKS]), np.array([t[2] for t in TASKS])
    sym = (cls == "symbol") & (sets == "semble")
    print("symbols of semble, dev: 031", old[sym][:, 0].mean(), "037", base[sym][:, 0].mean())

    def show(name, way, **kw):
        new, p = run({k: way(o) for k, o in P.items()}, **RECIPE | kw), run({k: way(o) for k, o in Q.items()}, PT, **RECIPE | kw) - pn
        for b, what in ((old, "031"), (base, "037")):
            d = new - b
            if what == "031":
                print(f"{name:44} symbols {new[sym][:, 0].mean():.4f}", end="")
                continue
            moved = [f"{TASKS[n][5]} {d[n, 0]:+.2f}/{d[n, 1]:+.2f}" for n in np.flatnonzero(np.abs(d[:, :2]).max(1) > 1e-6)]
            print(f" | on 037: big three {d[sets != 'semble'][:, 0].mean():+.4f}/{d[sets != 'semble'][:, 1].mean():+.4f} semble {d[sets == 'semble'][:, 0].mean():+.4f} | probes "
                  + " ".join(f"{c} {p[pc == c][:, 0].mean():+.4f}/{p[pc == c][:, 1].mean():+.4f}" for c in ("member", "kind")) + "\n      " + ", ".join(moved), flush=True)

    show("typo alone", near)
    for how in ("sum", "lines"):
        for test in ("symbol", "word"):
            for w in (0.5, 0.75, 1.0, 1.25, 1.5):
                show(f"{how} {w}, {test} defined", lambda o: made(o, how, test, w))  # noqa: B023
    show("old vector, symbol defined", lambda o: with_fv(o, o["fv1"]) if l31.is_symbol(bare(o["query"])) and defined(o, set(o["wanted"])) else o)
    show("typo, then sum 1, symbol defined", lambda o: made(near(o), "sum", "symbol"))
    show("typo, then sum 1, word defined", lambda o: made(near(o), "sum", "word"))
