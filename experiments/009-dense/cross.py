"""Q4b: small transformer rerankers (ONNX, CPU) on the cached pools. Needs its own environment (no cp315 wheels):

    uv run --no-project -p 3.13 --with onnxruntime --with tokenizers --with numpy --with huggingface_hub --with safetensors cross.py NAME [--limit N]
"""

import json
import math
import os
import string
import sys
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort
from huggingface_hub import snapshot_download
from safetensors.numpy import load_file
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "_cache" / "009"
MODELS = {  # name: (hugging face id, onnx file, kind)
    "ettin-17m-int8": ("cross-encoder/ettin-reranker-17m-v1", "onnx/model_qint8_arm64.onnx", "pair"),
    "ettin-17m-f32": ("cross-encoder/ettin-reranker-17m-v1", "onnx/model_O3.onnx", "pair"),
    "tinybert-l2-int8": ("cross-encoder/ms-marco-TinyBERT-L2-v2", "onnx/model_qint8_arm64.onnx", "pair"),
    "lateon-edge-int8": ("lightonai/LateOn-Code-edge", "model_int8.onnx", "colbert"),
}
THREADS, MAX_LEN, K = int(os.environ.get("THREADS", 8)), 512, 32


def load(name):
    repo, file, kind = MODELS[name]
    d = snapshot_download(repo, local_dir=ROOT / "_data" / "models" / name,
                          allow_patterns=[file, "*.json", "[1-4]_*/*"])
    so = ort.SessionOptions()
    so.intra_op_num_threads = THREADS
    s = ort.InferenceSession(f"{d}/{file}", so, providers=["CPUExecutionProvider"])
    tok = Tokenizer.from_file(f"{d}/tokenizer.json")
    tok.enable_truncation(MAX_LEN)
    return s, tok, kind, head(Path(d)) if name.startswith("ettin") else None


def head(d):
    """ettin's scoring head is not in its ONNX file: CLS -> Dense + GELU -> LayerNorm -> Dense(1)."""
    w2, ln, w4 = (load_file(d / m / "model.safetensors") for m in ("2_Dense", "3_LayerNorm", "4_Dense"))
    pick = lambda w, s: next(v for k, v in w.items() if k.endswith(s))  # noqa: E731
    gelu = np.vectorize(lambda x: 0.5 * x * (1 + math.erf(x / math.sqrt(2))))

    def f(y):
        h = gelu(y[:, 0] @ pick(w2, "weight").T)
        h = (h - h.mean(1, keepdims=True)) / np.sqrt(h.var(1, keepdims=True) + 1e-5) * pick(ln, "weight") + pick(ln, "bias")
        return h @ pick(w4, "weight").T + pick(w4, "bias")

    return f


def forward(s, encs):
    n = max(len(e.ids) for e in encs)
    ids, mask, types = (np.zeros((len(encs), n), dtype=np.int64) for _ in range(3))
    for r, e in enumerate(encs):
        ids[r, :len(e.ids)], mask[r, :len(e.ids)], types[r, :len(e.ids)] = e.ids, 1, e.type_ids
    feed = {"input_ids": ids, "attention_mask": mask, "token_type_ids": types}
    return s.run(None, {i.name: feed[i.name] for i in s.get_inputs()})[0], mask


def rerank(s, tok, kind, head, query, texts):
    """Scores of texts; batches of 8 with similar lengths, which is the fastest on this CPU."""
    if kind == "pair":
        encs = tok.encode_batch([(query, t) for t in texts])
    else:
        encs = tok.encode_batch(["[D] " + t.lower() for t in texts])  # do_lower_case in onnx_config.json
        qv = forward(s, [tok.encode("[Q] " + query.lower())])[0][0]
        skip = [tok.token_to_id(c) for c in string.punctuation]  # the model's skiplist_words, documents only
    order = sorted(range(len(encs)), key=lambda i: len(encs[i].ids))
    out = np.zeros(len(encs))
    for b in range(0, len(order), 8):
        idx = order[b:b + 8]
        y, mask = forward(s, [encs[i] for i in idx])
        if kind == "pair":
            out[idx] = (head(y) if head else y).reshape(len(idx), -1)[:, 0]
        else:
            sim = np.einsum("qd,btd->bqt", qv, y)
            n = y.shape[1]
            drop = np.array([[j >= len(encs[i].ids) or encs[i].ids[j] in skip for j in range(n)] for i in idx])
            sim[np.broadcast_to(drop[:, None, :], sim.shape)] = -1e9
            out[idx] = sim.max(2).sum(1)
    return out


if __name__ == "__main__":
    name = sys.argv[1]
    s, tok, kind, hd = load(name)
    print(name, [(i.name, i.shape) for i in s.get_inputs()], [(o.name, o.shape) for o in s.get_outputs()])
    pools = json.loads((CACHE / "pools.json").read_text())
    limit = "--limit" in sys.argv  # latency only: keeps the saved scores
    if limit:
        pools = pools[:int(sys.argv[-1])]
    ms, out = [], []
    for p in pools:
        sc = rerank(s, tok, kind, hd, p["query"], p["texts"])
        t0 = time.perf_counter()
        rerank(s, tok, kind, hd, p["query"], p["texts"][:K])  # the deployed cost: exactly 32 candidates
        ms.append((time.perf_counter() - t0) * 1000)
        out.append({"repo": p["repo"], "i": p["i"], "cands": p["cands"], "scores": sc.tolist()})
    (CACHE / "rerank").mkdir(exist_ok=True)
    if not limit:
        (CACHE / "rerank" / f"{name}.json").write_text(json.dumps(out))
    print(f"{name}: {K} candidates, {THREADS} threads: p50 {np.median(ms):.0f} ms, p95 {np.percentile(ms, 95):.0f} ms per query")
