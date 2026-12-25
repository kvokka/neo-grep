from functools import lru_cache

import numpy as np
import scipy.sparse as sp


@lru_cache(None)
def token_table():
    """blink's token table, rows of length 1, and its tokenizer."""
    from semble.index.dense import load_model
    m, _ = load_model()
    e = np.asarray(m.embedding, np.float32)
    return m.tokenizer, e / np.maximum(np.linalg.norm(e, axis=1, keepdims=True), 1e-9)


class MaxSim:
    """009's late interaction: sum over query tokens of idf * best cosine in the chunk, as a share of the sum of idf."""

    def __init__(self, v):
        ids, off = v.c.blink
        if v.chunker != "semble":  # the cache has the tokens of semble's chunks only
            c, cut, tok = v.c, v.c.cuts[v.chunker], token_table()[0]
            f, pos = cut["file"], cut["pos"]
            end = np.where(np.append(f[1:] == f[:-1], False), np.append(pos[1:], 0), 10**9)
            txt = [c.files[a][3][b:e] for a, b, e in zip(f, pos, end)]
            got = [np.unique(np.array(x.ids, np.uint32)).astype(np.uint16) for i in range(0, len(txt), 4096) for x in tok.encode_batch_fast(txt[i:i + 4096], add_special_tokens=False)]
            ids, off = np.concatenate(got), np.concatenate([[0], np.cumsum([len(x) for x in got])])
        self.ids, self.lo, self.hi = ids, off[v.sel], off[v.sel + 1]
        df = np.bincount(np.concatenate([ids[a:b] for a, b in zip(self.lo, self.hi)]), minlength=len(token_table()[1]))
        self.idf = np.log(1 + (v.n - df + 0.5) / (df + 0.5)).astype(np.float32)

    def query(self, q):
        tok, e = token_table()
        qt = np.unique(tok.encode(q, add_special_tokens=False).ids).astype(np.int64)
        self.w = self.idf[qt] / max(self.idf[qt].sum(), 1e-9)
        self.sim = e[qt] @ e.T

    def score(self, js):
        return np.array([float(self.w @ self.sim[:, self.ids[self.lo[j]:self.hi[j]]].max(1)) if self.hi[j] > self.lo[j] else 0.0 for j in js], np.float32)


def shimmer_scores(v):
    """semble's sparse score of every chunk for every query: text, header and path, as semble feeds it. No corpus statistics."""
    from semble.index.sparse import enrich_for_sparse
    from semble.index.sparse_index import load_sparse_model
    from semble.types import Chunk
    c, cut, m = v.c, v.c.cuts[v.chunker], load_sparse_model()
    f, pos = cut["file"], cut["pos"]
    end = np.where(np.append(f[1:] == f[:-1], False), np.append(pos[1:], 0), 10**9)
    qs = sp.vstack([m.encode_query(t["query"], max_length=None).reshape(1, -1) for t in c.tasks]).T.tocsc()
    out = np.zeros((len(c.tasks), v.n), np.float32)
    for i in range(0, v.n, 8192):
        ids = v.sel[i:i + 8192]
        txt = [enrich_for_sparse(Chunk(content=f"{cut['heads'][cut['head'][j]]}\n{c.files[f[j]][3][pos[j]:end[j]]}".strip(), file_path=v.paths[f[j]], start_line=1, end_line=1)) for j in ids]
        out[:, i:i + 8192] = np.asarray((m.encode_document(txt, max_length=None) @ qs).todense()).T
    return out
