"""More candidates for a query: documentation files by several signals. `wide()` keeps every signal, `build` chooses."""
from last043 import *  # noqa: F403

KEEP = 64


def prepare043(r, i, V, extra=()):
    """prepare037 of 037 with more files."""
    o = prepare(r, i, extra)
    o["x"][:, F["file_vec"]] = l35.scaled(V[o["ids"]] @ r.direction(i))
    query = bare(o["query"])
    if query != o["query"]:
        o["wanted"] = [*o["wanted"], re.split(r"[.:>\\]", query)[-1]]
        o["x"][:, F["ex_func"]] = [float(any(fn and n in o["wanted"] for n, _, fn in d)) for d in o["defs"]]
    return o


def widen(r):
    """Number of the query -> its wide candidates."""
    V, C = stored(r), l35.unit(r.text @ l35.blink() + r.head @ l35.blink())
    prose = np.array([bool(PROSE.search(p)) for p in r.paths]) & (r.count > 0)
    says = json.loads((r.dir / "said.json").read_text())
    for i in range(len(r.queries)):
        pool, sh, d = prepare037(r, i, V)["ids"], r.shimmer(i), r.direction(i)
        lists = {"bm": r.best(r.scores[i]), "sh": r.best(sh), "fv": V @ d + 1, "cv": r.best(C @ d + 1)}
        rank = {}
        for n, v in lists.items():
            v = np.where(prose, v, -1.0)
            top = np.argsort(-v, kind="stable")[:KEEP]
            rank[n] = {int(f): k for k, f in enumerate(top) if v[f] > 0}
        ids = np.unique(np.concatenate([pool, *[np.array(list(x), int) for x in rank.values()]])).astype(int)
        o = prepare043(r, i, V, ids)
        assert np.array_equal(o["ids"], ids)
        o["pool"], o["ranks"] = np.isin(ids, pool), {n: np.array([x.get(int(f), KEEP) for f in ids]) for n, x in rank.items()}
        o["fv_raw"], o["path_raw"] = V[ids] @ d, r.features[i][ids, F["path_vec"]].astype(float)
        o["sh"], o["cv"] = ([x[r.first[f] : r.first[f + 1]] for f in ids] for x in (sh, C @ d))
        o["read"] = [[int(c - r.first[f]) for c in o["texts"] if r.file_of[c] == f] for f in ids]
        at = {int(f): n for n, f in enumerate(ids)}
        o["prose"], o["quotes"] = prose[ids], [(at[f], c, v) for f, c, _, v in says[i][:64] if f in at]
        yield i, {k: v for k, v in o.items() if k not in ("texts", "raw")}


def wide():
    out = OWN / "wide.pkl"
    if not out.exists():
        made = {(r.name, i): o for r in repos() for i, o in widen(r)}
        pickle.dump(made, out.open("wb"))
    return pickle.load(out.open("rb"))


def build(o, lists=(), per=1, by="bm", symbols=False, least=1, w_sh=0.0, w_cv=0.0, also=None):
    """The candidates of 040 plus, for every (signal, n) of lists, the n best documentation files by it, with `per` chunks of each read by Shimmer."""
    if l31.is_symbol(bare(o["query"])) and not symbols or len(o["query"].split()) < least:
        lists = ()
    more = np.zeros(len(o["ids"]), bool)
    for n, k in lists:
        more |= o["ranks"][n] < k
    keep = np.flatnonzero(o["pool"] | more)
    m = {k: [o[k][j] for j in keep] for k in ("paths", "defs", "chunks", "s", "sh", "cv", "read")}
    m |= {k: o[k] for k in ("query", "wanted", "gate", "said", "terms")}
    m["ids"], m["prose"], m["x"] = o["ids"][keep], o["prose"][keep], o["x"][keep].copy()
    new = {int(j): n for n, j in enumerate(keep)}
    m["quotes"] = [(new[f], c, v) for f, c, v in o["quotes"] if f in new]
    texts, pick = 0, list(m["s"])
    by_text = np.zeros(len(keep))
    for n, j in enumerate(keep):
        read = set(m["read"][n])
        if more[j]:
            # also: for files that only a list over all files brings, the number of chunks, or the signal that chooses one
            rest = also is not None and not any(o["ranks"][a][j] < b for a, b in lists if not a.startswith("all"))
            score = m["sh"][n] if rest and also == "sh" or by == "sh" else m["s"][n]
            read |= {int(c) for c in np.argsort(-score, kind="stable")[: 1 if rest else per] if score[c] > 0}
        texts += len(read)
        m["read"][n] = sorted(read)
        if (w_sh or w_cv) and m["prose"][n] and len(read) > 1:
            # Which section of a document: BM25F and what else is known of the sections that were read
            c, share = sorted(read), m["s"][n] / max(m["s"][n].max(), 1e-9)
            share = share.copy()
            share[c] += w_sh * m["sh"][n][c] / max(m["sh"][n][c].max(), 1e-9) + w_cv * m["cv"][n][c]
            pick[n] = share
        by_text[n] = max((m["sh"][n][c] for c in read), default=0.0)
    m["n_texts"] = texts
    m["x"][:, F["shimmer"]] = by_text / max(by_text.max(initial=0), 1e-9)
    for f, raw in (("file_vec", o["fv_raw"]), ("path_vec", o["path_raw"])):
        m["x"][:, F[f]] = l35.scaled(raw[keep])
    m = recipe(m)
    return m | {"pick": pick} if w_sh or w_cv else m


def deeper(o, per=2, more=(), **kw):
    """Only documentation that is a candidate anyway is read deeper. more: lists as in `build` that bring more of it."""
    return build(o | {"ranks": o["ranks"] | {"own": np.where(o["pool"] & o["prose"], 0, KEEP)}}, (("own", 1), *more), per, **kw)


KEPT = dict(pair="only", pair_any=True, says=3, says_from=0.3, body=True)

if __name__ == "__main__":
    W = wide()
    base = {k: build(o) for k, o in W.items()}
    old = run(base, step=step, **KEPT)
    was = run(candidates())
    line("pair + says, against 040 with the grammar", old, was)
    for lists, per, by in (
        *(((("bm", n),), per, "bm") for n, per in ((8, 2), (16, 1), (16, 2), (32, 1), (32, 2), (32, 4), (64, 2))),
        *(((("bm", 16), ("fv", 16)), per, "bm") for per in (1, 2, 4)),
        *((((s, 32),), 2, "bm") for s in ("fv", "cv", "sh")),
        ((("sh", 16),), 2, "bm"),
        ((("sh", 32), ("cv", 32)), 1, "sh"),
    ):
        P = {k: build(o, lists, per, by) for k, o in W.items()}
        line(f"{lists} per {per} by {by}, texts {np.mean([p['n_texts'] for p in P.values()]):.0f}", run(P, step=step, **KEPT), old)
    L = (("bm", 32),)
    base = run({k: build(o, L, 2) for k, o in W.items()}, step=step, **KEPT)
    for per, kw in ((2, dict(w_sh=1)), (4, dict(w_sh=1)), (4, dict(w_cv=1))):
        line(f"bm 32 per {per}, the section by {kw}, against bm 32 per 2", run({k: build(o, L, per, **kw) for k, o in W.items()}, step=step, **KEPT), base)
    mine = {k: deeper(o) for k, o in W.items()}
    base = run(mine, step=step, **KEPT)
    for per in (1, 2, 3, 4):
        P = {k: deeper(o, per) for k, o in W.items()}
        line(f"documentation among the candidates, read {per} deep, texts {np.mean([p['n_texts'] for p in P.values()]):.0f}", run(P, step=step, **KEPT), old)
    for more in ((("bm", 32),), (("fv", 16),), (("fv", 32),), (("cv", 16),), (("sh", 16),)):
        new = run({k: deeper(o, 2, more) for k, o in W.items()}, step=step, **KEPT)
        line(f"that, and {more}, against that alone", new, base)
        d = (new - base)[BIG & (CLASS == "docs")]
        print(f"   docs {cell(d[:, 0])} / {cell(d[:, 1])}", flush=True)
