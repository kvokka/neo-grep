"""`ng search` in numpy on the dump of the whole index (dump.patch): every file and chunk with every signal, so any pool of candidates can be tried.

    cd experiments/bench; P="mise x -- uv run --with numpy --with scipy python ../035-nl-code-recall"; $P/lab.py same
"""
import importlib.util
import json
import struct
import sys
from functools import cached_property, lru_cache
from pathlib import Path

import numpy as np
import scipy.sparse as sp

EXP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP / "bench"))
_spec = importlib.util.spec_from_file_location("lab031", EXP / "031-accuracy-ties/lab.py")
l31 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(l31)
import bench  # noqa: E402
import t3  # noqa: E402

CACHE = EXP / "_cache/035"
WEIGHTS, NAMES, interval = l31.WEIGHTS, l31.NAMES, l31.interval
POOL, FILE_POOL, TEXT_POOL, SAID = 128, 64, 64, 0.7
F = {n: i for i, n in enumerate(NAMES)}


def tensors(path):
    raw = Path(path).read_bytes()
    n = struct.unpack("<Q", raw[:8])[0]
    types = {"F32": "<f4", "I8": "i1", "I32": "<i4", "I64": "<i8", "U16": "<u2"}
    return {k: np.frombuffer(raw[8 + n + v["data_offsets"][0] : 8 + n + v["data_offsets"][1]], types[v["dtype"]]).reshape(v["shape"])
            for k, v in json.loads(raw[8 : 8 + n]).items() if k != "__metadata__"}


@lru_cache(1)
def blink():
    return tensors(EXP.parent / "models/blink-code-16M-int8/model.safetensors")["embeddings"].astype(np.float32)


@lru_cache(1)
def shimmer_codes():
    t = tensors(EXP.parent / "models/shimmer/model.safetensors")
    return sp.csr_matrix((t["embeddings.data"], t["embeddings.indices"], t["embeddings.indptr"]), (30000, 30000))


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-9)


class Repo:
    def __init__(self, name, dump="dump"):
        self.dir, self.name = CACHE / dump / name, name
        read = lambda f, t: np.fromfile(self.dir / f, t)  # noqa: E731
        d = json.loads((self.dir / "files.json").read_text())
        self.root, self.files = d["root"], d["files"]
        self.paths = [f[0] for f in self.files]
        self.at = {p: i for i, p in enumerate(self.paths)}
        self.lines = np.array([f[1] for f in self.files])
        self.count = np.array([f[2] for f in self.files])
        self.words = np.array([f[3] for f in self.files])
        self.first = np.concatenate([[0], np.cumsum(self.count)])
        self.n, self.file_of = int(self.first[-1]), np.repeat(np.arange(len(self.files)), self.count)
        self.places = read("places.u32", "<u4").reshape(-1, 4).astype(np.int64)
        self.queries = json.loads((self.dir / "queries.json").read_text())
        q = len(self.queries)
        self.scores = read("scores.f32", "<f4").reshape(q, self.n)
        self.features = read("features.f32", "<f4").reshape(q, len(self.files), 13)

    def counts(self, what, width):
        """chunks (or files for `path`) x tokens."""
        ids, ends = np.fromfile(self.dir / f"{what}.u16", "<u2"), np.fromfile(self.dir / f"{what}.u32", "<u4")
        m = sp.csr_matrix((np.ones(len(ids), np.float32), ids.astype(np.int32), np.concatenate([[0], ends]).astype(np.int64)), (len(ends), width))
        m.sum_duplicates()
        return m

    @cached_property
    def vectors(self):
        out = np.zeros((len(self.files), 256), np.float32)
        out[self.count > 0] = unit(np.fromfile(self.dir / "vectors.i8", "i1").reshape(-1, 256).astype(np.float32))
        return out

    @cached_property
    def text(self):
        return self.counts("text", 62500)

    @cached_property
    def head(self):
        return self.counts("head", 62500)

    @cached_property
    def path(self):
        return self.counts("path", 62500)

    @cached_property
    def heads(self):
        return json.loads((self.dir / "heads.json").read_text())

    @cached_property
    def sparse(self):
        """Shimmer's weight of every token of every chunk, before the saturation of the query: chunks x tokens, by token."""
        codes, counts = shimmer_codes(), self.counts("shimmer", 30000)
        length = np.maximum(counts @ codes.diagonal(), 1.0)
        m = (counts @ codes).tocsr()
        m.data = m.data**0.7 * np.repeat(length**-0.4, np.diff(m.indptr))
        m.data = m.data * 1.2 / (m.data + 0.2)
        return m.tocsc()

    def shimmer(self, i):
        q = self.queries[i]["shimmer"]
        if not q:
            return np.zeros(self.n)
        return np.asarray(self.sparse[:, [t for t, _ in q]] @ np.array([w for _, w in q], np.float32)).ravel()

    def direction(self, i):
        ids = self.queries[i]["blink"]
        return unit(blink()[ids].sum(0, keepdims=True))[0] if ids else np.zeros(256, np.float32)

    @cached_property
    def chunk_vectors(self):
        return unit(self.text @ blink())

    def best(self, scores):
        """Per file, the best of its chunks. A file can have none."""
        out = np.zeros(len(self.files), scores.dtype)
        np.maximum.at(out, self.file_of, scores)
        return out


def top(scores, k):
    """Ids of the k best, best first, ties by id; only what is above 0."""
    k = min(k, len(scores))
    if k == 0:
        return np.zeros(0, int)
    ids = np.sort(np.argpartition(-scores, k - 1)[:k])
    ids = ids[np.argsort(-scores[ids], kind="stable")]
    return ids[scores[ids] > 0]


def scaled(x):
    return (x - x.min()) / max(x.max() - x.min(), 1e-6)


def run(r, i, extra=(), texts=None, weights=WEIGHTS, adjust=None, share=None, k=10):
    """The top 10 of recipe 031. extra: files that join the pool. texts: the chunks that Shimmer reads, instead of the 64 best of BM25F.
    share: the scores that choose the chunks of a file, instead of those of BM25F. adjust(features, files): more of the score of a file."""
    q, s = r.queries[i], r.scores[i]
    pool = top(s, POOL)
    best = r.best(s)
    files = np.unique(np.concatenate([r.file_of[pool], top(best, FILE_POOL), np.asarray(extra, int)])).astype(int)
    x = r.features[i][files].astype(float)
    texts = pool[:TEXT_POOL] if texts is None else texts
    by_text = np.zeros(len(files))
    if len(texts):
        shim = r.shimmer_of(i)[texts]
        np.maximum.at(by_text, np.searchsorted(files, r.file_of[texts]), shim / max(shim.max(), 1e-9))
    x[:, F["shimmer"]] = by_text
    for f in ("file_vec", "path_vec"):
        x[:, F[f]] = scaled(x[:, F[f]])
    wanted, gate = set(q["wanted"]), q["gate"]
    defines = [any(n in wanted for n, *_ in r.files[f][4]) for f in files] if wanted else []
    if q["said"] >= SAID or (l31.is_symbol(q["query"].strip()) and sum(defines) == 1):
        gate = 0.0
    x[:, 8:] *= gate
    cand = {r.paths[f]: (x[j], [(c, float(v)) for c, v in enumerate((s if share is None else share)[r.first[f] : r.first[f + 1]]) if v > 0] or [(0, 1e-9)]) for j, f in enumerate(files)}
    if adjust is not None:
        weights, more = np.append(weights, 1.0), adjust(x, files)
        cand = {p: (np.append(v, more[j]), c) for j, (p, (v, c)) in enumerate(cand.items())}
    meta = {r.paths[f]: (None, [(int(a), int(b), None) for a, b in r.places[r.first[f] : r.first[f + 1], 2:]], r.files[f][4]) for f in files}
    return l31.hits(meta, l31.rank(meta, {"files": cand, "wanted": q["wanted"], "query": q["query"].strip()}, weights=weights, **l31.RULES), k, l31.CONTEXT)


def _shimmer_of(self, i, kept={}):  # noqa: B006
    if (self.dir, i) not in kept:
        kept.clear() if len(kept) > 300 else None
        kept[self.dir, i] = self.shimmer(i)
    return kept[self.dir, i]


Repo.shimmer_of = _shimmer_of


def asked(half="dev", repos=None):
    """(repo, number of the query in its dump, class, targets with grades, task)"""
    for repo, i, t in l31.tasks(half):
        yield repo, i, t["category"], t
    n = 0
    for _, i, t in l31.t3tasks(half):
        yield "t3code", n if half == "dev" else i, t["class"], t
        n += 1


def same():
    equal = total = 0
    for d in sorted((CACHE / "dump").iterdir()):
        r = Repo(d.name)
        ok = [[[h["path"], h["start_line"], h["end_line"]] for h in run(r, i)] == q["hits"] for i, q in enumerate(r.queries)]
        equal, total = equal + sum(ok), total + len(ok)
        if not all(ok):
            print(d.name, [i for i, x in enumerate(ok) if not x])
    print(f"{equal} of {total} queries have the top 10 of the binary")


if __name__ == "__main__":
    same()
