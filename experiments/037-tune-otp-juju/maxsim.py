"""Soft match of the words of the query with the tokens of the 64 read chunks: for every query token the closest token of the chunk, weighted by idf. $P/maxsim.py"""
import scipy.sparse as sp
from ablation import *  # noqa: F403


def made():
    out = CACHE / "maxsim.pkl"
    if not out.exists():
        all_ = {}
        B = l35.unit(l35.blink())
        for d in sorted((CACHE / "dump").iterdir()):
            r = Repo(d.name)
            T = (r.text + r.head).tocsr()
            T.sort_indices()
            df = np.bincount(T.indices, minlength=62500)
            for i, q in enumerate(r.queries):
                top = l35.top(r.scores[i], 64)
                ids = [t for t in dict.fromkeys(q["blink"]) if re.search(r"\w", TOKEN[t]) and TOKEN[t].lstrip("#") not in STOP]
                if not ids or not len(top):
                    all_[d.name, i] = {}
                    continue
                w = np.log(1 + r.n / (1 + df[ids]))
                rows = {}
                for c in top:
                    toks = T.indices[T.indptr[c] : T.indptr[c + 1]]
                    toks = toks[[bool(x) for x in (WORDY[toks] > 0)]]
                    S = B[ids] @ B[toks].T if len(toks) else np.zeros((len(ids), 1))
                    m = S.max(1)
                    exact = np.isin(ids, toks)
                    soft = np.where(exact, 0, np.maximum(m - 0.4, 0))
                    rows[int(r.file_of[c]), int(c - r.first[r.file_of[c]])] = (float((w * m).sum() / w.sum()), float((w * m).sum() / w.sum() - (w * exact).sum() / w.sum()), float((w * soft).sum() / w.sum()), float((w * m**3).sum() / w.sum()))
                all_[d.name, i] = rows
        pickle.dump(all_, out.open("wb"))
    return pickle.load(out.open("rb"))


def run7(W, M=None, w_ms=0.0, which=0, w_cv=0.0, unsaid=True, always=False, scale=True, in_file=0.0, tasks=TASKS, last=dict(member=True, kind=True)):  # noqa: B006
    """Only the 64 texts and the old pool."""
    rows = []
    for r, i, s, c, t, _ in tasks:
        o = W[r, i]
        p = pick(o)
        m = build(o, p)
        plus = np.zeros(len(p))
        if (always or o["gate"] == 0) and not l31.is_symbol(bare(o["query"])):
            k = 1 - o["said"] if unsaid else 1
            if w_cv:
                plus += k * w_cv * more(o, p, 64, None)
            if w_ms and M[r, i]:
                v, lo = np.zeros(len(o["ids"])), min(x[which] for x in M[r, i].values())
                hi = max(x[which] for x in M[r, i].values())
                at = {int(f): n for n, f in enumerate(o["ids"])}
                for (f, ch), x in M[r, i].items():
                    if f in at:
                        y = (x[which] - lo) / max(hi - lo, 1e-6) if scale else x[which]
                        v[at[f]] = max(v[at[f]], y)
                plus += k * w_ms * v[p]
        m["plus"] = plus
        rows.append(measure(s, results(m, value=lambda o, x, g: x @ WEIGHTS + m["plus"], **last), t))  # noqa: B023
    return np.array(rows)


if __name__ == "__main__":
    W = wide()
    ready(W)
    M = made()
    old = run_pool(W, {}, TASKS, dict(member=True, kind=True))
    use(W, "pow.5")
    base = run7(W)
    diff("pow.5 against none", base, old)
    for kw in [dict(w_cv=w) for w in (1, 2, 3, 4)] + [dict(w_cv=w, unsaid=False) for w in (1, 2, 3)] + [dict(w_cv=2, always=True)]:
        diff(f"{kw} on pow.5", run7(W, M, **kw), base)
    for which in range(4):
        for w in (1, 2, 4):
            diff(f"maxsim {which} w {w} on pow.5", run7(W, M, w_ms=w, which=which), base)
    cv = run7(W, M, w_cv=2)
    for which in (0, 2):
        for w in (1, 2):
            diff(f"maxsim {which} w {w} on cv", run7(W, M, w_ms=w, which=which, w_cv=2), cv)
