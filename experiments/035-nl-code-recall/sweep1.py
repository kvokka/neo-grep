"""What every signal can give as a pool and as a feature, weights by hand; only questions in plain words. `sweep1.py`"""
from prose import *  # noqa: F403

if __name__ == "__main__":
    D, P = load("dump"), load("probe")
    base = {id(q): evaluate(q) for q in (D, P)}
    sparse = {"allshim": 3.43, "shimmer": -3.43}
    for name, kw in {
        "031": {}, "Shimmer reads 256 chunks": dict(texts=256), "Shimmer as a retriever, score": dict(weights=sparse),
        "pool 256 chunks, 128 files": dict(bm_chunks=256, bm_files=128), "pool 512, 256, texts 256": dict(bm_chunks=512, bm_files=256, texts=256),
        "+ 64 files of Shimmer, score": dict(pool=(("shim", 64),), weights=sparse),
        "chunk vectors x 1": dict(weights={"head": 1}), "chunk vectors x 2": dict(weights={"head": 2}), "chunk vectors x 4": dict(weights={"head": 4}),
        "+ 64 files of chunk vectors, x 2": dict(weights={"head": 2}, pool=(("head", 64),)), "vectors only of the 64 texts, x 2": dict(weights={"few": 2}),
        "query words by idf, x 2": dict(weights={"idf": 2}), "Shimmer + vectors, pools and scores": dict(weights={"head": 2, **sparse}, pool=(("head", 64), ("shim", 64))),
    }.items():
        show(name, [(q, evaluate(q, **kw), base[id(q)]) for q in (D, P)])
