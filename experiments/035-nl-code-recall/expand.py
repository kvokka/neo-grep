"""BM25F where a word of the question also matches the stems that translate.py gives it: recall of the target. `expand.py recall`"""
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache

import scipy.sparse as sp
from lab import *  # noqa: F403
from where import rank_in, targets

SAT = 1.45 * (2.0 ** (np.arange(256) / 8 - 4)) / (2.0 ** (np.arange(256) / 8 - 4) + 0.45)


@lru_cache(1)
def dictionary():
    d, t = np.load(CACHE / "csn/translate-words.npz"), sp.load_npz(CACHE / "csn/translate.npz")
    return {w: i for i, w in enumerate(d["words"])}, d["codes"], d["common"], t


@lru_cache(100000)
def near(word, most, floor):
    """[(stem, strength from 0 to 1)]: p(stem | word) over the largest, if the stem is at least 4 times as likely as in any code."""
    words, codes, common, t = dictionary()
    if word not in words:
        return ()
    row = t[words[word]]
    lift = row.data / common[row.indices]
    ok = (lift > 4) & np.array([codes[i] != word for i in row.indices])
    top_p = row.data.max(initial=1e-9)
    found = sorted(((row.data[k] / top_p, str(codes[row.indices[k]])) for k in np.flatnonzero(ok)), reverse=True)[:most]
    return tuple((s, p) for p, s in found if p >= floor)


class Postings:
    def __init__(self, r):
        self.terms = {t: i for i, t in enumerate(json.loads((r.dir / "terms.json").read_text()))}
        self.ends = np.concatenate([[0], np.fromfile(r.dir / "terms.u32", "<u4")]).astype(int)
        self.chunks, self.weights, self.n = np.fromfile(r.dir / "postings.u32", "<u4"), np.fromfile(r.dir / "postings.u8", "u1"), r.n

    def of(self, term):
        i = self.terms.get(term)
        if i is None:
            return np.zeros(0, int), np.zeros(0)
        a, b = self.ends[i], self.ends[i + 1]
        return self.chunks[a:b], SAT[self.weights[a:b]]


def expanded(r, post, i, strength=0.3, most=6, floor=0.1, power=0.5):
    """The scores of BM25F, with for every stem of the question the best of itself and `strength` of its translations."""
    q, out, read = r.queries[i], r.scores[i].astype(np.float32).copy(), 0
    stems = {t: g for t, g in q["terms"] if t in dictionary()[0]}
    for w, g in stems.items():
        own, more = np.zeros(r.n, np.float32), np.zeros(r.n, np.float32)
        c, v = post.of(w)
        own[c] = v
        for s, p in near(w, most, floor):
            if s in stems:
                continue
            c, v = post.of(s)
            read += len(c)
            # A common stem says little, whatever it translates.
            rare = min(1.0, np.log(1 + (r.n - len(c) + 0.5) / (len(c) + 0.5)) / max(g, 1e-6)) if g > 0 else 1.0
            np.maximum.at(more, c, (strength * p**power * rare * v).astype(np.float32))
        g = g if g > 0 else 5.0  # no chunk has the word
        out += g * np.maximum(more - own, 0)
    return out


def go(a):
    name, dump, ways = a
    r, rows = Repo(name, dump), []
    post = Postings(r)
    if dump == "probe":
        ask = [(i, "low" if t["overlap"] <= 0.25 else "", t) for i, t in enumerate(json.loads((CACHE / ("probeaskwhole" if name.startswith("whole") else "probeask") / f"{name}.json").read_text())["tasks"])]
    else:
        ask = [(i, c, t) for repo, i, c, t in asked() if repo == name and not r.queries[i]["wanted"]]
    for i, c, t in ask:
        f, ch = targets(r, t)
        group = ("t3 " if name == "t3code" else "whole " if name.startswith("whole") else "small ") + c
        rows.append((group, [tuple(x or 10**9 for x in (rank_in(r.best(s), f), rank_in(s, ch))) for s in [r.scores[i]] + [expanded(r, post, i, **w) for w in ways]]))
    return rows


def recall(ways, names):
    with ProcessPoolExecutor(4) as pool:
        rows = [x for xs in pool.map(go, [(n, d, ways) for n, d in names]) for x in xs]
    for group in sorted({g for g, _ in rows}):
        x = np.array([v for g, v in rows if g == group])
        print(f"{group} ({len(x)}): file @10 @64 / chunk @10 @64")
        for j, w in enumerate([{"bm25f": 1}, *ways]):
            print("   ", " ".join(f"{np.mean(x[:, j, 0] <= k):.3f}" for k in (10, 64)), "/", " ".join(f"{np.mean(x[:, j, 1] <= k):.3f}" for k in (10, 64)), w, flush=True)


if __name__ == "__main__":
    big = [("t3code", "dump"), ("t3code", "probe"), *((p.name, "probe") for p in sorted((CACHE / "probe").glob("whole*")) if p.name != "whole-zig")]
    recall([dict(strength=s, most=m, floor=f) for s, m, f in ((0.15, 6, 0.1), (0.3, 6, 0.1), (0.5, 6, 0.1), (0.3, 3, 0.2), (0.3, 12, 0.05), (0.5, 3, 0.2))], big)
