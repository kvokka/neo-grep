"""Encode every chunk and query with a static model; cache unit vectors and record size and index cost.

    uv run ../009-dense/models.py blink-int8 [more names | all]
"""

import json
import sys
import time

import numpy as np
from huggingface_hub import snapshot_download
from model2vec import StaticModel

import lab

MODELS = {  # name: (hugging face id, revision pinned by the download date 2026-12-15)
    "blink-int8": "minishlab/blink-code-16M-int8",
    "blink-f32": "minishlab/blink-code-16M",
    "blink-8M": "minishlab/blink-8M",
    "potion-code-v2": "minishlab/potion-code-16M-v2",
    "potion-code-v1": "minishlab/potion-code-16M",
    "potion-retrieval-32M": "minishlab/potion-retrieval-32M",
    "potion-base-8M": "minishlab/potion-base-8M",
    "potion-base-32M": "minishlab/potion-base-32M",
    "static-mrl": "sentence-transformers/static-retrieval-mrl-en-v1",
    "bekko-static": "hotchpotch/bekko-static-embedding-v1",
}


def path(name):
    return snapshot_download(MODELS[name], local_dir=lab.MODELS / name,
                             allow_patterns=["*.json", "model.safetensors", "0_StaticEmbedding/*", "1_*/*"])


def load(name):
    p = path(name)
    if name == "static-mrl":  # not the Model2Vec layout: plain table + tokenizer, mean pooling
        from safetensors.numpy import load_file
        from tokenizers import Tokenizer

        table = next(iter(load_file(p + "/0_StaticEmbedding/model.safetensors").values()))
        tok = Tokenizer.from_file(p + "/0_StaticEmbedding/tokenizer.json")
        tok.no_truncation(), tok.no_padding()
        return StaticModel(table.astype(np.float32), tok, config={"normalize": True}, max_length=None)
    return StaticModel.from_pretrained(p, force_download=False)


def unit(x):
    x = np.asarray(x, dtype=np.float32)
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)


def main(name):
    m = load(name)
    d = lab.CACHE / "dense" / name
    d.mkdir(parents=True, exist_ok=True)
    spent = n = 0
    for repo, ts in lab.tasks_by_repo().items():
        texts = [c.content for c in lab.corpus(repo)[0]]
        t0 = time.perf_counter()
        v = m.encode(texts, max_length=None)
        spent += time.perf_counter() - t0
        n += len(texts)
        np.save(d / f"{repo}.npy", unit(v))
        np.save(d / f"{repo}.q.npy", unit(m.encode([t["query"] for t in ts])))
        lab.corpus.cache_clear()
    info = {"model": name, "id": MODELS[name], "dim": int(v.shape[1]), "rows": int(m.embedding.shape[0]),
            "dtype": str(m.embedding.dtype), "chunks": n, "encode_ms_per_1000_chunks": round(spent * 1e6 / n, 2)}
    (d / "info.json").write_text(json.dumps(info))
    print(json.dumps(info), flush=True)


if __name__ == "__main__":
    for name in MODELS if sys.argv[1:] == ["all"] else sys.argv[1:]:
        main(name)
