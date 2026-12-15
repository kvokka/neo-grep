"""Question 5: queries with no identifier. Expansion of the query before BM25F, raw generator only, tuning halves.

prf: terms of the best chunks of the first pass (RM3). near: neighbours of a query word among the words of the repo, by blink's token table.
"""
import math

from fit import np, summary
from lab import BM, DEV, STOP, Corpus, Judge, View, parts, sp, stem, t3dev, token_table, terms


class Full(View):
    """A view whose columns are all single words of the repo, not only those of the queries."""

    def content(self, q):
        if not hasattr(self, "_all"):
            self._all = {w for t in self.c.vocab for k, w in terms(t, "porter") if k == "p"}
        return self._all


def near_table(v, tau, k=5):
    """{query word: [(indexed word, cosine)]}: both must be one token of blink's vocabulary."""
    tok, e = token_table()
    words = sorted({p for t in v.c.vocab for p in parts(t) if len(p) > 2})
    ids = [tok.token_to_id(w) for w in words]
    keep = [(w, i) for w, i in zip(words, ids) if i is not None]
    m = e[[i for _, i in keep]]
    out = {}
    for q in {p for q in v.q for w, *_ in q for p in parts(w)}:
        i = tok.token_to_id(q)
        if i is None or q in STOP:
            continue
        s = m @ e[i]
        s[[stem(w, "porter") == stem(q, "porter") for w, _ in keep]] = 0
        out[q] = [(stem(keep[j][0], "porter"), float(s[j])) for j in np.argsort(-s)[:k] if s[j] > tau]
    return out


def run(name):
    v = Full(Corpus(name), "semble", "all")
    base = v.bm25f(BM)
    inv = {i: w for w, i in v.tv.items()}
    S = v.S.tocsr()
    res = {"none": base}
    first = v.qt
    for m, n, lam in ((10, 10, 0.1), (10, 10, 0.3), (5, 20, 0.1), (20, 20, 0.2), (20, 40, 0.1)):
        v.qt = []
        for qi, qt in enumerate(first):
            top = np.argsort(-base[qi], kind="stable")[:m]
            w = base[qi][top] / max(base[qi][top].sum(), 1e-9)
            t = np.asarray(sp.csr_matrix(w) @ S[top]).ravel() if False else np.asarray((sp.diags(w) @ S[top]).sum(0)).ravel() * v.idf
            best = [j for j in np.argsort(-t)[:n + len(qt)] if inv[j] not in qt and t[j] > 0][:n]
            z = t[best[0]] if best else 1
            v.qt.append(qt | {inv[j]: (lam * t[j] / z) ** 2 for j in best})  # the engine takes the square root
        res[f"feedback: {m} chunks, {n} terms, {lam}"] = v.bm25f(BM)
    for tau, lam in ((0.5, 0.3), (0.5, 0.6), (0.4, 0.3)):
        table, v.qt = near_table(v, tau), []
        for q, qt in zip(v.q, first):
            more = {}
            for w, *_ in q:
                for p in parts(w):
                    for t, s in table.get(p, ()):
                        if t not in qt and t in v.tv:
                            more[t] = max(more.get(t, 0), (lam * s) ** 2)
            v.qt.append(qt | more)
        res[f"neighbours over {tau}, {lam}"] = v.bm25f(BM)
    for a in (0.5, 0.75):  # flatter idf, for queries of common words
        v.qt = first
        o = v.bm25f(BM)
        keep, v.idf = v.idf, v.idf ** a
        out = np.zeros_like(o)
        P = v.P.tocsr()
        for qi, qt in enumerate(first):
            g = np.zeros(len(v.tv), np.float32)
            for w, x in qt.items():
                g[v.tv[w]] = math.sqrt(x) * v.idf[v.tv[w]]
            out[qi] = S @ g + BM["path_w"] * (P @ g)[v.file]
        res[f"idf ^ {a}"], v.idf = out, keep
    j, out = Judge(v), {}
    for n, s in res.items():
        for qi in range(len(s)):
            if name != "t3code" or t3dev(v.c.tasks[qi]["id"]):
                out.setdefault(n, {})[name, qi] = (j.score(qi, np.lexsort((np.arange(v.n), -s[qi]))[:10]), v.c.tasks[qi]["category"])
    return out


if __name__ == "__main__":
    from multiprocessing import get_context
    allr = {}
    with get_context("fork").Pool(3, maxtasksperchild=1) as p:
        for out in p.imap_unordered(run, ["t3code", *(r for r in DEV)]):
            for n, r in out.items():
                allr.setdefault(n, {}).update(r)
    print("| expansion | semble dev | symbol / semantic / architecture | t3-dev file / span | nl-code | docs | config-error | cross-lang |\n| --- |" + " --- |" * 7)
    for n, r in allr.items():
        m = summary({k: x for k, (x, _) in r.items()})
        f = lambda c: " / ".join(f"{np.mean([x[i] for x, k in r.values() if k == c]):.3f}" for i in (0, 1))  # noqa: B023, E731
        g = " / ".join(f"{np.mean([x[0] for x, k in r.values() if k == c]):.3f}" for c in ("symbol", "semantic", "architecture") if c)
        print(f"| {n} | {m['se']:.4f} | {g} | {m['t3_file']:.4f} / {m['t3_span']:.4f} | {f('nl-code')} | {f('docs')} | {f('config-error')} | {f('cross-lang-misc')} |")
