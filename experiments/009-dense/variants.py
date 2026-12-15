"""Q2: other static models, fewer dimensions, int8 / binary vectors in the dense slot.

    uv run ../009-dense/variants.py models|alpha|quant
"""

import json
import sys
from collections import defaultdict

import numpy as np

import lab

DIMS = {"static-mrl": (1024, 512, 256, 128), "bekko-static": (1024, 512, 256, 128), "potion-retrieval-32M": (512, 256),
        "potion-base-32M": (512, 256)}
MODELS = ("blink-int8", "blink-f32", "blink-8M", "potion-code-v2", "potion-code-v1", "potion-retrieval-32M",
          "potion-base-8M", "potion-base-32M", "static-mrl", "bekko-static")


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-12)


def int8(x):
    """Per-vector symmetric int8, as the port stores it: round(x * 127 / max|x|); the norm is folded into the scale."""
    return np.rint(x * (127.0 / np.maximum(np.abs(x).max(-1, keepdims=True), 1e-12))).astype(np.int8)


def basis(model):
    """PCA basis (mean, components) of up to 1500 chunk vectors per dev repo."""
    f = lab.CACHE / "dense" / model / "pca.npz"
    if not f.exists():
        rng = np.random.default_rng(0)
        x = []
        for r in lab.SPLITS["dev"]:
            v = lab.dense(model, r)[0]
            x.append(v[rng.permutation(len(v))[:1500]])
        x = np.concatenate(x)
        mu = x.mean(0)
        _, vec = np.linalg.eigh(np.cov((x - mu).T))
        np.savez(f, mu=mu, comp=vec[:, ::-1].astype(np.float32))
    z = np.load(f)
    return z["mu"], z["comp"]


def binary_rescore(v, q, vr, qr, top):
    """Hamming on sign bits, then exact dot of the rescoring vectors for the best `top`."""
    ham = np.unpackbits(np.packbits(v > 0, axis=1) ^ np.packbits(q > 0), axis=1).sum(1)
    cand = np.argpartition(ham, min(top, len(ham)) - 1)[:top]
    return cand[np.argsort(-(vr[cand] @ qr), kind="stable")][:50]


def orders_models(repo, i):
    for m in MODELS:
        v, q = _vec(m, repo)
        for d in DIMS.get(m, (v.shape[1],)):
            yield f"{m} {d}d", lab.topk(*_dot(m, d, repo, i)), None


def orders_alpha(repo, i):
    for m in ("blink-int8", "bekko-static"):
        o = lab.topk(*_dot(m, 256, repo, i))
        for a in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7):
            yield f"{m} a_nl={a}", o, a


def orders_quant(repo, i):
    m = "blink-int8"
    v, q = _vec(m, repo)
    v8 = _memo((m, "i8"), repo, lambda: int8(v).astype(np.float32))
    n8 = _memo((m, "n8"), repo, lambda: np.maximum(np.linalg.norm(v8, axis=1), 1))  # a chunk without tokens is all 0
    yield "int8 256d", lab.topk(v8 @ int8(q[i]).astype(np.float32) / n8, 50), None
    for d in (128, 64):
        yield f"truncate {d}d f32", lab.topk(*_dot(m, d, repo, i)), None
    mu, comp = basis(m)
    for d in (128, 64, 32):
        pv = _memo((m, "pca", d), repo, lambda: unit((v - mu) @ comp[:, :d]))
        yield f"pca {d}d f32", lab.topk(pv @ unit((q[i] - mu) @ comp[:, :d]), 50), None
        uv = _memo((m, "svd", d), repo, lambda: unit(v @ comp[:, :d]))
        yield f"pca {d}d f32 uncentred", lab.topk(uv @ unit(q[i] @ comp[:, :d]), 50), None
    pv, pq = _memo((m, "pca", 128), repo, None), unit((q[i] - mu) @ comp[:, :128])
    p8 = _memo((m, "pca8"), repo, lambda: int8(pv).astype(np.float32))
    pn = _memo((m, "pcan"), repo, lambda: np.linalg.norm(p8, axis=1))
    yield "pca 128d int8", lab.topk(p8 @ int8(pq).astype(np.float32) / pn, 50), None
    q8 = int8(q[i]).astype(np.float32)
    for top in (50, 128, 256, 512, 1024):
        yield f"binary 256b, int8 top {top}", binary_rescore(v, q[i], v8 / n8[:, None], q8, top), None
    cv, cq = _memo((m, "cent"), repo, lambda: v - mu), q[i] - mu
    for top in (50, 512):
        yield f"binary 256b centred, int8 top {top}", binary_rescore(cv, cq, v8 / n8[:, None], q8, top), None


_M = {}


def _memo(key, repo, make):
    if _M.get("repo") != repo:
        _M.clear()
        _M["repo"] = repo
    if key not in _M:
        _M[key] = make()
    return _M[key]


def _vec(m, repo):
    return _memo(m, repo, lambda: lab.dense(m, repo))


def _dot(m, d, repo, i):
    v, q = _vec(m, repo)
    if d == v.shape[1]:
        return v @ q[i], 50
    return _memo((m, d), repo, lambda: unit(v[:, :d])) @ unit(q[i][:d]), 50


ORDERS = {"models": orders_models, "alpha": orders_alpha, "quant": orders_quant}


def run(repo):
    out = defaultdict(list)
    raw = defaultdict(list)
    for i, t in enumerate(lab.tasks_by_repo()[repo]):
        for name, order, a_nl in ORDERS[sys.argv[1]](repo, i):
            a = a_nl if a_nl is not None and lab.alpha_of(t["query"]) == 0.5 else None
            out[name].append(lab.score(lab.rank(repo, t["query"], lab.pipeline(repo, i, order, alpha=a)), t))
            if a_nl is None:
                raw[name].append(lab.score([lab.corpus(repo)[0][c] for c in order[:10]], t))
    return dict(out), dict(raw)


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "quant":
        basis("blink-int8")
    res = lab.pmap(run, procs=3)
    base = json.loads((lab.CACHE / "runs" / "ablation.json").read_text())["hybrid"]
    names = list(next(iter(res.values()))[0])
    raws = list(next(iter(res.values()))[1])
    keep = {}
    for n in names:
        keep[n] = {r: res[r][0][n] for r in res}
        lab.report(n, keep[n], base=base, save=what)
    print("\ndense list alone, no rerank")
    for n in raws:
        lab.report(n + " raw", {r: res[r][1][n] for r in res}, base=base, save=what)
    (lab.CACHE / "runs" / f"{what}.json").write_text(json.dumps(keep))
