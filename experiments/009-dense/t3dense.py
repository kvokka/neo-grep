"""Second, independent check on experiments/005-t3code-evalset (nothing is tuned here). Product code only: `.repos/` is skipped.

    flock ../_cache/heavy.lock uv run ../009-dense/t3dense.py build ; uv run ../009-dense/t3dense.py run
Scored with bench/t3.py (graded NDCG@10, file and span level).
"""

import json
import pickle
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

import lab
import maxsim
import models
import t3  # bench/t3.py: the metric
from variants import binary_rescore, int8

REPO = Path.home() / "proj/work/t3code"
TASKS = [{"repo": "t3code", "query": q["query"], "category": q["class"], "targets": q["relevant"]}
         for q in map(json.loads, (lab.HERE.parent / "005-t3code-evalset" / "queries.jsonl").open())]
lab.tasks_by_repo = lambda: {"t3code": TASKS}
DENSE = ("blink-int8", "potion-code-v2", "blink-8M", "bekko-static")


def build():
    import semble.index.create as create
    from semble import SembleIndex
    from semble.search import _search_sparse

    walk = create.walk_files
    create.walk_files = lambda *a, **k: (p for p in walk(*a, **k) if "/.repos/" not in str(p))
    ix = SembleIndex.from_path(REPO)
    pos = {c: i for i, c in enumerate(ix.chunks)}
    sparse = [[(pos[r.chunk], r.score) for r in _search_sparse(t["query"], ix._sparse_index, ix.chunks, lab.DEPTH, None)]
              for t in TASKS]
    (lab.CACHE / "corpus" / "t3code.pkl").write_bytes(pickle.dumps((ix.chunks, sparse)))
    texts = [c.content for c in ix.chunks]
    print(len(texts), "chunks")
    for m in DENSE:
        sm = models.load(m)
        np.save(lab.CACHE / "dense" / m / "t3code.npy", models.unit(sm.encode(texts, max_length=None)))
        np.save(lab.CACHE / "dense" / m / "t3code.q.npy", models.unit(sm.encode([t["query"] for t in TASKS])))
    u = [np.unique(np.array(e.ids, dtype=np.uint32)).astype(np.uint16)
         for b in range(0, len(texts), 4096)
         for e in maxsim.table()[0].encode_batch_fast(texts[b:b + 4096], add_special_tokens=False)]
    np.savez(maxsim.TOK / "t3code.npz", ids=np.concatenate(u), off=np.concatenate([[0], np.cumsum([len(x) for x in u])]))


def variants(i, t):
    vec = {m: lab.dense(m, "t3code") for m in DENSE} if not variants.cache else variants.cache
    variants.cache = vec
    order = {m: lab.topk(v @ q[i], 200) for m, (v, q) in vec.items()}
    p = lambda o, **k: lab.pipeline("t3code", i, o, **k)  # noqa: E731
    base = p(order["blink-int8"][:50])
    nl = lab.alpha_of(t["query"]) == 0.5
    yield "sparse-only", p(order["blink-int8"][:50], alpha=0.0)
    yield "hybrid (semble)", base
    yield "dense-only", p(order["blink-int8"][:50], alpha=1.0)
    for m in DENSE[1:]:
        yield f"hybrid {m}", p(order[m][:50])
    for a in (0.3, 0.4, 0.6):
        yield f"hybrid a_nl={a}", p(order["blink-int8"][:50], alpha=a if nl else None)
    v, q = vec["blink-int8"]
    v8 = variants.v8 = int8(v).astype(np.float32) if variants.v8 is None else variants.v8
    yield "binary 256b, int8 top 512", p(binary_rescore(v, q[i], v8 / np.maximum(np.linalg.norm(v8, axis=1), 1)[:, None], int8(q[i]).astype(np.float32), 512))
    wanted = {"control soft b=0.35 K=64": "maxsim third list, K=64", "control soft b=0.35 K=128": "maxsim third list, K=128",
              "control exact only b=0.35 K=128": "exact tokens + idf third list, K=128",
              "control exact only b=0.35 K=64": "exact tokens + idf third list, K=64",
              **{f"no chunk vectors, sparse + {s} a=0.2 K={k}": f"no chunk vectors, {n} on sparse top {k}"
                 for k in (64, 128, 200) for s, n in (("soft", "maxsim"), ("exact only", "exact idf"))}}
    for name, f in maxsim.controls("t3code", i):
        if name in wanted:
            yield wanted[name], f


variants.cache = variants.v8 = None


def run():
    res = {"file": defaultdict(list), "span": defaultdict(list)}
    for i, t in enumerate(TASKS):
        for name, f in variants(i, t):
            hits = [{"path": c.file_path, "start_line": c.start_line, "end_line": c.end_line}
                    for c in lab.rank("t3code", t["query"], f)]
            for level, x in res.items():
                x[name].append(t3.score(hits, t["targets"])[level]["ndcg10"])
    (lab.CACHE / "runs" / "t3code.json").write_text(json.dumps(res))
    table()


def table():
    cats = [t["category"] for t in TASKS]
    sel = {"all": np.arange(len(cats))} | {c: np.flatnonzero(np.array(cats) == c) for c in sorted(set(cats))}
    rng = np.random.default_rng(0)
    for level, res in json.loads((lab.CACHE / "runs" / "t3code.json").read_text()).items():
        print(f"\nNDCG@10, {level} level (difference to sparse-only, bootstrap over queries)")
        print("| variant | " + " | ".join(sel) + " |")
        for name, x in res.items():
            d = np.array(x) - np.array(res["sparse-only"])
            cells = []
            for s in sel.values():
                lo, hi = np.percentile(d[s][rng.integers(0, len(s), (10000, len(s)))].mean(1), [2.5, 97.5])
                cells.append(f"{np.mean(np.array(x)[s]):.3f} ({d[s].mean():+.3f} [{lo:+.3f},{hi:+.3f}])")
            print(f"| {name} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    {"build": build, "run": run, "table": table}[sys.argv[1]]()
