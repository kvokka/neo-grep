"""Static tables and what they say about a text. A dense model is a table with a row per token, a sparse one has a few related
tokens and values per token. Both drop the unknown token."""
import hashlib
import json
from functools import cache
from pathlib import Path

import numpy as np
from safetensors.numpy import load_file
from scipy.sparse import csr_matrix, diags
from tokenizers import Tokenizer

from common import EXP, OWN

MODELS = OWN / "models"


def folder(name):
    return EXP.parent / "models" / name if (EXP.parent / "models" / name).exists() else MODELS / name.replace("/", "__")


class Tokens:
    """The tokens of the texts of all queries, once per tokenizer: a matrix of counts."""

    def __init__(self, path):
        self.tokenizer = Tokenizer.from_file(str(path))
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()
        text = Path(path).read_text()
        self.mark = hashlib.sha256(text.encode()).hexdigest()[:12]
        model = json.loads(text)["model"]
        self.unk = self.tokenizer.token_to_id(model["unk_token"]) if model.get("unk_token") else model.get("unk_id")

    def bag(self, texts, size):
        ids, ends = [], [0]
        for i in range(0, len(texts), 512):
            for e in self.tokenizer.encode_batch_fast(texts[i : i + 512], add_special_tokens=False):
                own = np.asarray(e.ids, np.int32)
                ids.append(own[own != self.unk] if self.unk is not None else own)
                ends.append(ends[-1] + len(ids[-1]))
        ids = np.concatenate(ids) if ids else np.zeros(0, np.int32)
        m = csr_matrix((np.ones(len(ids), np.float32), ids, ends), shape=(len(texts), size))
        m.sum_duplicates()
        return m


@cache
def tokens(name):
    root = folder(name)
    return Tokens(next(p for p in (root / "tokenizer.json", root / "0_StaticEmbedding/tokenizer.json") if p.exists()))


@cache
def table(name):
    """The rows of a dense model as 32-bit numbers, with the weight of the token in them."""
    root = folder(name)
    t = load_file(next(p for p in (root / "model.safetensors", root / "0_StaticEmbedding/model.safetensors") if p.exists()))
    rows = next(t[k] for k in ("embeddings", "embedding.weight") if k in t).astype(np.float32)
    if "mapping" in t:
        rows = rows[t["mapping"]]
    if "weights" in t:
        rows = rows * t["weights"].astype(np.float32)[:, None]
    return rows


def transform(name):
    """What SSE does with the mean of the rows; the others do nothing."""
    if "stable-static" not in name:
        return None
    t = load_file(folder(name) / "model.safetensors")
    return lambda x: t["dyt.beta"] * np.tanh(t["dyt.alpha"] * x + t["dyt.bias"])


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-9)


def axes(rows):
    """The table turned to its principal axes, largest first, around zero: a turn keeps every cosine."""
    values, vectors = np.linalg.eigh(rows.T.astype(np.float64) @ rows)
    return (rows @ vectors[:, ::-1]).astype(np.float32)


def quantized(rows, bits, by_row=False, cut=3.0):
    """Whole numbers of so many bits: with one scale for the table, or one per row. Below 8 bits what is above `cut` standard
    deviations is cut off."""
    most = 2 ** (bits - 1) - 1
    if bits == 1:
        return np.sign(rows) * np.linalg.norm(rows, axis=1, keepdims=True)
    scale = np.abs(rows).max(axis=1 if by_row else None, keepdims=True) if bits == 8 else cut * rows.std(axis=1 if by_row else None, keepdims=True)
    scale = np.maximum(scale, 1e-9)
    out = np.clip(np.round(rows / scale * most), -most, most)
    return (out * scale / most if by_row else out).astype(np.float32)


class Sparse:
    """Shimmer as src/search/shimmer.rs has it. `power`: how much a rare token of the query counts more."""

    def __init__(self, codes, power=1.0, k1=0.2, pool=0.7, length=0.4):
        self.codes, self.own = codes.tocsr(), codes.diagonal()
        self.power, self.k1, self.pool, self.length = power, k1, pool, length

    def documents(self, bag):
        """What is common to all queries: the summed codes, and the length."""
        return csr_matrix(bag @ self.codes), np.maximum(np.asarray(bag @ self.own).ravel(), 1) ** -self.length

    def queries(self, bag):
        q = bag.copy()
        weights = np.where(self.own > 0, np.maximum(self.own, 1e-12) ** self.power, 0)
        q.data = np.sqrt(q.data) * weights[q.indices]
        return q

    def saturated(self, documents):
        d, norm = documents
        d = diags(norm) @ csr_matrix((d.data**self.pool, d.indices, d.indptr), d.shape)
        d.data = d.data * (self.k1 + 1) / (d.data + self.k1)
        return d.tocsr()


@cache
def sparse_codes(name):
    t = load_file(folder(name) / "model.safetensors")
    n = len(t["embeddings.indptr"]) - 1
    return csr_matrix((t["embeddings.data"], t["embeddings.indices"], t["embeddings.indptr"]), shape=(n, n))


@cache
def sparse_from(name, neighbours=15, threshold=0.4):
    """https://minish.ai/blog/2026-12-11-sparse-models/: every token stands for itself with its norm, and for its nearest
    tokens with less of it."""
    rows = table(name)
    norm = np.linalg.norm(rows, axis=1)
    near, own = unit(rows), norm / np.median(norm)
    at, to, value = [np.arange(len(rows))], [np.arange(len(rows))], [own]
    for start in range(0, len(rows), 512):
        cos = near[start : start + 512] @ near.T
        cos[np.arange(len(cos)), np.arange(start, start + len(cos))] = -1
        best = np.argpartition(-cos, neighbours, axis=1)[:, :neighbours]
        v = (np.take_along_axis(cos, best, 1) - threshold) / (1 - threshold)
        i, j = np.nonzero(v > 0)
        at.append(start + i), to.append(best[i, j]), value.append(v[i, j] * own[start + i])
    codes = csr_matrix((np.concatenate(value).astype(np.float32), (np.concatenate(at), np.concatenate(to))), shape=(len(rows),) * 2)
    codes.eliminate_zeros()
    return codes
