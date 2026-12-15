"""Q3: late interaction over blink's static token vectors, reranking the top K candidates. No transformer.

    uv run ../009-dense/maxsim.py tokens        # cache unique token ids per chunk (what the index would store)
    uv run ../009-dense/maxsim.py grid          # placement x K x query-token weight
    uv run ../009-dense/maxsim.py controls      # exact-token control, no chunk vectors, query-adaptive alpha
score(chunk) = sum over distinct query tokens t of  w_t * max over chunk tokens u of cos(E_t, E_u)
"""

import json
import sys
import time
from collections import defaultdict
from functools import cache

import numpy as np

import lab
import models

KS = (32, 64, 128, 200)
TOK = lab.CACHE / "tokens"


@cache
def table():
    m = models.load("blink-int8")
    e = np.asarray(m.embedding, dtype=np.float32)
    n = np.linalg.norm(e, axis=1)
    return m.tokenizer, e / np.maximum(n, 1e-9)[:, None], n


@cache
def shimmer_weight():
    """blink vocabulary id -> Shimmer query weight (its diagonal); a token Shimmer splits gets the mean of its pieces."""
    from semble.index.sparse_index import load_sparse_model

    f = lab.CACHE / "shimmer_weight.npy"
    if not f.exists():
        sm, tok = load_sparse_model(), table()[0]
        diag, vocab, sv = sm.embedding.diagonal(), tok.get_vocab(), sm.tokenizer.get_vocab()
        w = np.zeros(len(vocab), dtype=np.float32)
        for s, i in vocab.items():
            ids = [sv[s]] if s in sv else sm.tokenizer.encode(s.removeprefix("##"), add_special_tokens=False).ids
            w[i] = np.mean(diag[ids]) if ids else 0
        np.save(f, w)
    return np.load(f)


def make_tokens():
    tok = table()[0]
    TOK.mkdir(exist_ok=True)
    total = chunks = allids = 0
    spent = 0.0
    for repo in lab.tasks_by_repo():
        texts = [c.content for c in lab.corpus(repo)[0]]
        t0 = time.perf_counter()
        enc = tok.encode_batch_fast(texts, add_special_tokens=False)
        spent += time.perf_counter() - t0
        u = [np.unique(np.array(e.ids, dtype=np.uint32)).astype(np.uint16) for e in enc]
        allids += sum(len(e.ids) for e in enc)
        off = np.concatenate([[0], np.cumsum([len(x) for x in u])])
        np.savez(TOK / f"{repo}.npz", ids=np.concatenate(u), off=off)
        total, chunks = total + off[-1], chunks + len(texts)
        lab.corpus.cache_clear()
    print(f"{chunks} chunks, {allids / chunks:.0f} tokens and {total / chunks:.0f} distinct per chunk "
          f"= {2 * total / chunks:.0f} bytes as u16; tokenizers {spent * 1e6 / chunks:.1f} ms / 1000 chunks")


@cache
def stored(repo):
    z = np.load(TOK / f"{repo}.npz")
    ids, off = z["ids"], z["off"]
    df = np.bincount(ids, minlength=len(table()[1]))
    n = len(off) - 1
    return ids, off, np.log(1 + (n - df + 0.5) / (df + 0.5)).astype(np.float32)


WEIGHTS = {
    "uniform": lambda repo, t: np.ones(len(t), dtype=np.float32),
    "norm": lambda repo, t: table()[2][t],
    "idf": lambda repo, t: stored(repo)[2][t],
    "shimmer": lambda repo, t: shimmer_weight()[t],
    "idf*shimmer": lambda repo, t: stored(repo)[2][t] * shimmer_weight()[t],
}


def best_cos(repo, query, cand):
    """(query token ids, matrix [query token, candidate] of max cosine)."""
    tok, e, _ = table()
    qt = np.unique(tok.encode(query, add_special_tokens=False).ids).astype(np.int64)
    ids, off, _ = stored(repo)
    parts = [ids[off[c]:off[c + 1]] for c in cand]
    lens = np.array([len(p) for p in parts])
    flat = np.concatenate(parts)
    uniq, inv = np.unique(flat, return_inverse=True)
    sim = (e[qt] @ e[uniq].T)[:, inv]
    starts = np.concatenate([[0], np.cumsum(lens)[:-1]])
    out = np.maximum.reduceat(sim, np.minimum(starts, len(flat) - 1), axis=1)
    out[:, lens == 0] = 0
    return qt, out


def orders(repo, i):
    """Per placement the fused scores that go into semble's rerank stack."""
    t = lab.tasks_by_repo()[repo][i]
    v, q = _dense(repo)
    d200 = lab.topk(v @ q[i], 200)
    s200 = [c for c, _ in lab.corpus(repo)[1][i]]
    a = lab.alpha_of(t["query"])
    wide = lab.fuse([(a, d200), (1 - a, s200)])
    pool = np.array(sorted(wide, key=lambda c: -wide[c])[:200])
    both = np.unique(np.concatenate([pool, d200]))
    qt, sim = best_cos(repo, t["query"], both)
    semble = lab.pipeline(repo, i, d200[:50])
    for wn, wf in WEIGHTS.items():
        ms = dict(zip(both.tolist(), wf(repo, qt) @ sim))
        for k in KS:
            by = lambda cs: sorted((int(c) for c in cs), key=lambda c: -ms[c])  # noqa: E731
            # a) the dense list itself, its top K reordered
            yield f"dense reordered K={k} {wn}", lab.fuse([(a, by(d200[:k])[:50]), (1 - a, s200[:50])])
            # b) a third RRF list over the top K of the fused list, total weight beta
            third = by(pool[:k])
            for beta in (0.2, 0.35, 0.5):
                yield f"third list b={beta} K={k} {wn}", _mix(semble, third, beta)
            # c) MaxSim alone orders the top K
            yield f"only maxsim K={k} {wn}", lab.fuse([(1.0, third)])


def controls(repo, i):
    """What carries the gain: soft matches or just exact tokens with IDF? And can MaxSim replace the chunk vectors?"""
    t = lab.tasks_by_repo()[repo][i]
    v, q = _dense(repo)
    d200 = lab.topk(v @ q[i], 200)
    s200 = [c for c, _ in lab.corpus(repo)[1][i]]
    a = lab.alpha_of(t["query"])
    wide = lab.fuse([(a, d200), (1 - a, s200)])
    pool = sorted(wide, key=lambda c: -wide[c])[:200]
    both = np.unique(np.array(pool + s200, dtype=np.int64))
    if not len(both):
        both = d200
    qt, sim = best_cos(repo, t["query"], both)
    w = WEIGHTS["idf"](repo, qt)
    semble = lab.pipeline(repo, i, d200[:50])
    sims = {"soft": sim, "exact only": (sim > 0.999) * 1.0, "soft, cos>0.5": np.where(sim > 0.5, sim, 0)}
    for name, m in sims.items():
        ms = dict(zip(both.tolist(), w @ m))
        by = lambda cs: sorted(cs, key=lambda c: -ms[c])  # noqa: E731
        for k in (64, 128, 200):
            yield f"control {name} b=0.35 K={k}", _mix(semble, by(pool[:k]), 0.35)
        for k in (64, 128, 200):  # no chunk vectors at all: the second list is the sparse top K reordered
            for al in (0.2, 0.35, 0.5):
                yield f"no chunk vectors, sparse + {name} a={al} K={k}", lab.fuse([(al, by(s200[:k])[:50]), (1 - al, s200[:50])])
    # query-adaptive weight: coverage = best IDF share of the query found exactly in one of the sparse top 10
    top = [c for c in s200[:10]]
    at = {int(c): n for n, c in enumerate(both)}
    cov = max(((w * (sim[:, at[c]] > 0.999)).sum() / max(w.sum(), 1e-9) for c in top), default=0.0)
    if a == 0.5:
        for lo in (0.2, 0.3, 0.4):
            for cut in (0.4, 0.6, 0.8):
                yield f"adaptive alpha: {lo} if coverage>{cut} else 0.6", lab.pipeline(repo, i, d200[:50], alpha=lo if cov > cut else 0.6)
    else:
        for lo in (0.2, 0.3, 0.4):
            for cut in (0.4, 0.6, 0.8):
                yield f"adaptive alpha: {lo} if coverage>{cut} else 0.6", semble


def _mix(base, third, beta):
    r = lab.rrf(third)
    return {c: (1 - beta) * base.get(c, 0.0) + beta * r.get(c, 0.0) for c in sorted({*base, *r})}


@cache
def _dense(repo):
    return lab.dense("blink-int8", repo)


def run(repo):
    out = defaultdict(list)
    for i, t in enumerate(lab.tasks_by_repo()[repo]):
        for name, fused in (orders if sys.argv[1] == "grid" else controls)(repo, i):
            out[name].append(lab.score(lab.rank(repo, t["query"], fused), t))
    return dict(out)


if __name__ == "__main__":
    if sys.argv[1] == "tokens":
        make_tokens()
        sys.exit()
    table(), shimmer_weight()
    res = lab.pmap(run, procs=3)
    base = json.loads((lab.CACHE / "runs" / "ablation.json").read_text())["hybrid"]
    per = {n: {r: res[r][n] for r in res} for n in next(iter(res.values()))}
    (lab.CACHE / "runs" / f"maxsim-{sys.argv[1]}.json").write_text(json.dumps(per))
    for n in sorted(per, key=lambda n: -lab.split_mean(per[n], "dev")):
        lab.report(n, per[n], base=base, save=f"maxsim-{sys.argv[1]}")
