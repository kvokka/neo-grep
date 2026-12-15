"""What the 64 best chunks say about the query, for every query of a table: does it stand in a text word for word?

    flock ../_cache/heavy.lock ... evidence.py tab | probe     -> _cache/024/evidence-<which>/<repo>.pkl
"""
import pickle
import sys
from multiprocessing import get_context

import numpy as np
from kit import CACHE
from build import Lab  # noqa: F401
from common import DEV
from r17 import PART, STOP, TEXT_POOL, WORD, stem, stems

C20 = CACHE.parent / "020"


def parts(text):
    return [p.lower() for w in WORD.findall(text) for p in PART.findall(w)]


def runs(q, text, weight):
    """(share of the query's weight in the longest run of its parts that the text has in the same order, length of the run)"""
    at, best = {}, (0.0, 0)
    for j, p in enumerate(text):
        at.setdefault(p, []).append(j)
    for i in range(len(q)):
        for j in at.get(q[i], ()):
            n = 0
            while i + n < len(q) and j + n < len(text) and q[i + n] == text[j + n]:
                n += 1
            best = max(best, (sum(weight[i:i + n]), n))
    return best


def paired(q, text, weight):
    """Share of the query's weight in words that stand in the text next to the same neighbour as in the query."""
    have = set(zip(text, text[1:]))
    ok = [a in have for a in zip(q, q[1:])]
    return sum(w for w, a, b in zip(weight, [False, *ok], [*ok, False]) if a or b)


def one(a):
    which, name = a
    ix = pickle.load((C20 / "index" / f"{name.replace('t3short', 't3code')}.pkl").open("rb"))
    tables, s = pickle.load(((C20 / "tab-64-0" if which == "tab" else CACHE / "probe") / f"{name}.pkl").open("rb"))
    out = []
    for t, task in zip(tables, s.c.tasks):
        q = task["query"]
        score, _ = ix.bm25f(ix.query(q))
        hit = np.flatnonzero(score > 0)
        near = hit[np.lexsort((hit, -score[hit]))][:TEXT_POOL]
        p = parts(q)
        w = np.array([max((ix.idf(x) for x in stems(x_)), default=0.0) for x_ in p])
        w = (w / (w.sum() or 1)).tolist()
        found = [runs(p, parts(ix.text(c)), w) for c in near]
        top = max(found, default=(0.0, 0))
        whole = {int(ix.chunk_file[c]) for c, (_, n) in zip(near, found) if n == len(p)}
        content = [i for i, x in enumerate(p) if x not in STOP]
        texts = [parts(ix.text(c)) for c in near]
        bare = [[x for x in t if x not in STOP] for t in texts]
        pq, wq = [p[i] for i in content], [w[i] for i in content]
        more = {"pair_all": max((paired(p, t, w) for t in texts), default=0.0), "pair": max((paired(pq, t, wq) for t in bare), default=0.0),
                "pair_stem": max((paired([stem(x) for x in pq], [stem(x) for x in t], wq) for t in bare), default=0.0)}
        out.append(more | {"run": top[0], "run_n": top[1], "parts": len(p), "whole": len(whole)})
    (CACHE / f"evidence-{which}" / f"{name}.pkl").write_bytes(pickle.dumps(out))
    return name


if __name__ == "__main__":
    assert runs(["a", "b", "c"], ["x", "b", "c", "a"], [.2, .3, .5]) == (.8, 2)
    assert paired(["a", "b", "c", "d"], ["x", "c", "d", "a", "c", "b"], [.1, .2, .3, .4]) == .7
    which = sys.argv[1]
    (CACHE / f"evidence-{which}").mkdir(parents=True, exist_ok=True)
    jobs = ["t3code", *(["t3short"] if which == "tab" else []), *DEV]
    with get_context("fork").Pool(4, maxtasksperchild=1) as pool:
        print(*pool.imap_unordered(one, [(which, j) for j in jobs]))
