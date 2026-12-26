"""Vectors of chunks: `encode.py edge [TREE..]` for whole trees, `encode.py denserepr|lateon|qwen sample` for the chunks of draw.py.
A whole tree of a model that also has the sample goes to `MODEL-whole`.
Resumes after an interruption. A shard has 4,096 chunks: `NNN.npz` with `chunks`, `ends` (tokens per chunk) and `v` (int8, unit length = 127)."""
import sys
import time
from contextlib import nullcontext

import numpy as np
from lab import CACHE, TREES, Tree
from models import Onnx, Qwen

SHARD = 4096


def pack(vectors):
    single = vectors[0].ndim == 1
    v = np.stack(vectors) if single else np.concatenate(vectors)
    return {"ends": np.cumsum([1 if single else len(x) for x in vectors]), "v": v.astype(np.float16) if single else np.rint(v * 127).astype(np.int8)}


def main(name, *trees):
    sample = trees == ("sample",)
    folder = name if sample or name == "edge" else f"{name}-whole"
    size = 256 if name == "qwen" else SHARD
    with Qwen() if name == "qwen" else nullcontext(Onnx(name)) as model:
        for tree in TREES if sample or not trees else trees:
            t = Tree(tree)
            out = CACHE / "vectors" / folder / tree
            out.mkdir(parents=True, exist_ok=True)
            chunks = np.load(CACHE / f"sample/{tree}.npy") if sample else np.arange(len(t.file))
            if not (out / "queries.npz").exists():
                np.savez(out / "queries.npz", **pack([v for q in t.queries for v in model.encode([q["query"].strip()], query=True)]))
            for at in range(0, len(chunks), size):
                path, part = out / f"{at // size:03}.npz", chunks[at : at + size]
                if path.exists():
                    continue
                started = time.time()
                vectors = model.encode([t.document(c) for c in part])
                np.savez(path.with_suffix(".part.npz"), chunks=part, **pack(vectors))
                path.with_suffix(".part.npz").rename(path)
                print(folder, tree, at + len(part), "of", len(chunks), f"{len(part) / (time.time() - started):.0f}/s", flush=True)


def shards(name, tree):
    return [p for p in sorted((CACHE / "vectors" / name / tree).glob("[0-9]*.npz")) if ".part" not in p.name]


def load(name, tree, part=None):
    """(vectors of the queries, chunks, vectors): a list of arrays per query, and the ends of every chunk when it has many. part: one shard, since all of `lateon` on t3code take 4.7 GB."""
    home = CACHE / "vectors" / name / tree
    q = np.load(home / "queries.npz")
    queries = np.split(q["v"].astype(np.float32), q["ends"][:-1])
    parts = [np.load(p) for p in shards(name, tree)[slice(None) if part is None else slice(part, part + 1)]]
    v, sizes = np.concatenate([p["v"] for p in parts]), np.concatenate([np.diff(p["ends"], prepend=0) for p in parts])
    return queries, np.concatenate([p["chunks"] for p in parts]), np.cumsum(sizes), v


if __name__ == "__main__":
    main(*sys.argv[1:])
