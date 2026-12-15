"""The methods that 035 and 037 parked or rejected for `nl-code`, once more on 119 labelled queries (19 of t3code, 25 each of juju, otp, gravitino, velox), on top of the recipe of 043. $P/nlcode.py"""
from functools import lru_cache

from wide043 import *  # noqa: F403

PART = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+")
BASE = (("bm", 32),)


def widest():
    """As `wide`, with the 64 best files of any kind by the vector of the file, by vectors of chunks and by Shimmer. Large sets, no symbols."""
    out = OWN / "widest.pkl"
    if out.exists():
        return pickle.load(out.open("rb"))
    made = {}
    for r in repos():
        if r.name not in LARGE:
            continue
        V, C = stored(r), l35.unit(r.text @ l35.blink() + r.head @ l35.blink())
        prose = np.array([bool(PROSE.search(p)) for p in r.paths]) & (r.count > 0)
        says = json.loads((r.dir / "said.json").read_text())
        for i, q in enumerate(r.queries):
            if l31.is_symbol(bare(q["query"].strip())):
                continue
            sh, d = r.shimmer(i), r.direction(i)
            cv, best = C @ d, r.best(r.scores[i])
            lists = {"bm": np.where(prose, best, 0), "all fv": V @ d + 1, "all cv": r.best(cv + 1), "all sh": r.best(sh)}
            rank = {n: {int(f): k for k, f in enumerate(l35.top(np.asarray(v, float), KEEP))} for n, v in lists.items()}
            pool = prepare043(r, i, V)["ids"]
            ids = np.unique(np.concatenate([pool, *[np.array(list(x), int) for x in rank.values()]])).astype(int)
            o = prepare043(r, i, V, ids)
            o["pool"], o["ranks"] = np.isin(ids, pool), {n: np.array([x.get(int(f), KEEP) for f in ids]) for n, x in rank.items()}
            o["fv_raw"], o["path_raw"] = V[ids] @ d, r.features[i][ids, F["path_vec"]].astype(float)
            o["sh"], o["cv"] = ([x[r.first[f] : r.first[f + 1]] for f in ids] for x in (sh, cv))
            at = {int(f): n for n, f in enumerate(ids)}
            o["read"] = [[int(c - r.first[f]) for c in o["texts"] if r.file_of[c] == f] for f in ids]
            o["prose"], o["quotes"] = prose[ids], [(at[f], c, v) for f, c, _, v in says[i][:64] if f in at]
            made[r.name, i] = {k: v for k, v in o.items() if k not in ("texts", "raw")}
    pickle.dump(made, out.open("wb"))
    return made


ROOTS = {}


@lru_cache(None)
def names_in(repo, path, a, b):
    if repo not in ROOTS:
        ROOTS[repo] = Path(json.loads((OWN / "dump" / repo / "files.json").read_text())["root"])
    text = "\n".join((ROOTS[repo] / path).read_text(errors="replace").split("\n")[a - 1 : b])
    return frozenset(w for w in re.findall(r"\w{5,}", text) if len(PART.findall(w)) > 1)


def inherit(repo, m, share=0.85, weight=2.5):
    """035: a definition gets `share` of the score of the best read chunk that uses its name, if one candidate defines it."""
    where = defaultdict(set)
    for j, d in enumerate(m["defs"]):
        for name, line, _ in d:
            where[name].add((j, line))
    s = [x.copy() for x in m["s"]]
    for f, read in enumerate(m["read"]):
        for c in read:
            a, b = m["chunks"][f][c]
            for w in names_in(repo, m["paths"][f], int(a), int(b)):
                at = where.get(w)
                if at and len({j for j, _ in at}) == 1 and min(at)[0] != f:
                    j, line = min(at)
                    k = max(int(np.searchsorted(m["chunks"][j][:, 0], line, side="right")) - 1, 0)
                    s[j][k] = max(s[j][k], share * m["s"][f][c])
    gain = np.array([max(x.max(initial=0) - y.max(initial=0), 0) / 10 for x, y in zip(s, m["s"])])
    return m | {"s": s, "plus": weight * gain}


def chunk_vector(m, weight):
    best = np.array([c.max(initial=-1.0) for c in m["cv"]])
    return m | {"plus": weight * l35.scaled(best)}


def rows(P):
    value = lambda o, x, gate: x @ WEIGHTS + o.get("plus", 0)  # noqa: E731
    return np.array([measure(s, step(P[r, i], **KEPT, value=value), t) if (r, i) in P else np.zeros(5) for r, i, s, c, t, _ in TASKS])


if __name__ == "__main__":
    W = widest()
    base = {k: build(o, BASE, 2) for k, o in W.items()}
    old = rows(base)
    nl = BIG & (CLASS == "nl-code")
    print("nl-code now", old[nl].mean(0).round(4), nl.sum())
    for name, P in (
        ("inherited score", lambda: {k: inherit(k[0], o) for k, o in base.items()}),
        ("64 files by their vector, 1 chunk read", lambda: {k: build(o, (*BASE, ("all fv", 64)), 2, also=1) for k, o in W.items()}),
        ("64 files by their vector, 2 chunks read", lambda: {k: build(o, (*BASE, ("all fv", 64)), 2) for k, o in W.items()}),
        ("vector per chunk, weight 2", lambda: {k: chunk_vector(o, 2) for k, o in base.items()}),
        ("the same, its 64 best files join", lambda: {k: chunk_vector(build(o, (*BASE, ("all cv", 64)), 2), 2) for k, o in W.items()}),
        ("64 files by Shimmer, with its best chunk", lambda: {k: build(o, (*BASE, ("all sh", 64)), 2, also="sh") for k, o in W.items()}),
        ("all three", lambda: {k: chunk_vector(build(o, (*BASE, ("all fv", 64), ("all cv", 64), ("all sh", 64)), 2, also="sh"), 2) for k, o in W.items()}),
    ):
        new = rows(P())
        line(name, new, old)
        d = (new - old)[nl]
        print(f"   nl-code {cell(d[:, 0])} / {cell(d[:, 1])}, better {(d[:, 1] > 1e-9).sum()} worse {(d[:, 1] < -1e-9).sum()}", flush=True)
