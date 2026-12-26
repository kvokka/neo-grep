"""`scores.py MODEL [TREE..]`: scores of a model for every encoded chunk: _cache/052/scores/MODEL-TREE.npz, `chunks` and `scores` (a row per query)."""
import sys

import numpy as np
from encode import load, shards
from lab import CACHE, TREES


def score(name, tree):
    parts = [score_part(name, tree, n) for n in range(len(shards(name, tree)))]
    return tuple(np.concatenate(x, axis=-1) for x in zip(*parts))


def score_part(name, tree, part, block=1 << 16):
    queries, chunks, ends, v = load(name, tree, part)
    if len(v) == len(chunks):
        return chunks, np.concatenate(queries) @ v.astype(np.float32).T
    out, starts, at = np.empty((len(queries), len(chunks)), np.float32), ends - np.diff(ends, prepend=0), 0
    sizes, Q = [len(q) for q in queries], np.concatenate(queries) / 127
    cuts = np.cumsum(sizes) - sizes
    while at < len(chunks):  # a block of whole chunks: tokens of all questions by tokens of the block
        to = max(at + 1, int(np.searchsorted(ends, starts[at] + block, side="right")))
        near = Q @ v[starts[at] : ends[to - 1]].astype(np.float32).T
        best = np.maximum.reduceat(near, starts[at:to] - starts[at], axis=1)
        out[:, at:to] = np.add.reduceat(best, cuts, axis=0) / np.array(sizes)[:, None]
        at = to
    return chunks, out


if __name__ == "__main__":
    (CACHE / "scores").mkdir(exist_ok=True)
    for tree in sys.argv[2:] or TREES:
        chunks, scores = score(sys.argv[1], tree)
        np.savez(CACHE / f"scores/{sys.argv[1]}-{tree}.npz", chunks=chunks, scores=scores)
        print(sys.argv[1], tree, scores.shape, flush=True)
