"""Q4: oracle ceilings, and the candidate pools for the model rerankers.

    uv run ../009-dense/ceiling.py oracle
    uv run ../009-dense/ceiling.py pools      # 300 dev queries x candidates -> _cache/009/pools.json
    uv run ../009-dense/ceiling.py score      # combine _cache/009/rerank/<model>.json with semble's ranking
"""

import json
import sys
from collections import defaultdict

import numpy as np

import lab


def fused_pool(repo, i, k):
    """Top k of semble's RRF with both branches 200 deep (before the rerank stack)."""
    v, q = lab.dense("blink-int8", repo)
    f = lab.pipeline(repo, i, lab.topk(v @ q[i], 200), sparse_depth=200)
    return sorted(f, key=lambda c: -f[c])[:k], f


def perfect(hits, t):
    """Best order of these chunks: for each target one chunk that covers it, then the rest (empty slots are fine)."""
    first, left = [], list(t["targets"])
    for h in hits:
        done = [x for x in left if lab.bench._covers({"path": h.file_path, "start_line": h.start_line, "end_line": h.end_line}, x)]
        if done:
            first.append(h)
            left = [x for x in left if x not in done]
    return lab.score(first, t)


def oracle(repo):
    out = defaultdict(list)
    chunks = lab.corpus(repo)[0]
    for i, t in enumerate(lab.tasks_by_repo()[repo]):
        order, f = fused_pool(repo, i, 400)
        stack = lab.rank(repo, t["query"], f, top_k=128)
        out["semble stack on 200-deep lists"].append(lab.score(stack[:10], t))
        for k in (10, 20, 32, 64, 128):
            out[f"oracle fused top {k}"].append(perfect([chunks[c] for c in order[:k]], t))
            out[f"oracle after the stack, top {k}"].append(perfect(stack[:k], t))
        out["top-1 relevant after the stack"].append(float(lab.score(stack[:1], t) > 0))
    return dict(out)


def pools():
    rng = np.random.default_rng(9)
    ids = [(r, i) for r in lab.SPLITS["dev"] for i in range(len(lab.tasks_by_repo()[r]))]
    out = []
    for j in rng.permutation(len(ids))[:300]:
        repo, i = ids[j]
        t = lab.tasks_by_repo()[repo][i]
        chunks = lab.corpus(repo)[0]
        pos = {c: n for n, c in enumerate(chunks)}
        fused, _ = fused_pool(repo, i, 32)
        v, q = lab.dense("blink-int8", repo)
        stack = [pos[c] for c in lab.rank(repo, t["query"], lab.pipeline(repo, i, lab.topk(v @ q[i], 50)), top_k=32)]
        cands = list(dict.fromkeys(stack + fused))
        out.append({"repo": repo, "i": i, "query": t["query"], "stack": stack, "fused": fused,
                    "cands": cands, "texts": [f"{chunks[c].file_path}\n{chunks[c].content}" for c in cands]})
    (lab.CACHE / "pools.json").write_text(json.dumps(out))
    print(len(out), "queries,", sum(len(p["cands"]) for p in out), "pairs")


def ci(per, base):
    """Query-mean difference with a bootstrap clustered by repo; per/base: {(repo, i): ndcg}."""
    by = defaultdict(list)
    for k in per:
        by[k[0]].append(per[k] - base[k])
    s, n = np.array([sum(x) for x in by.values()]), np.array([len(x) for x in by.values()])
    d = np.random.default_rng(0).integers(0, len(s), (10000, len(s)))
    lo, hi = np.percentile(s[d].sum(1) / n[d].sum(1), [2.5, 97.5])
    return f"{np.mean(list(per.values())):.4f} | {s.sum() / n.sum():+.4f} [{lo:+.4f},{hi:+.4f}]"


def score():
    pool = {(p["repo"], p["i"]): p for p in json.loads((lab.CACHE / "pools.json").read_text())}
    for f in sorted((lab.CACHE / "rerank").glob("*.json")):
        scores = {(s["repo"], s["i"]): dict(zip(s["cands"], s["scores"])) for s in json.loads(f.read_text())}
        res = defaultdict(dict)
        for key, sc in scores.items():
            repo, i = key
            p, t, chunks = pool[key], lab.tasks_by_repo()[repo][i], lab.corpus(repo)[0]
            depth = 20 if len(sc) < 32 else 32
            stack = [c for c in p["stack"][:depth]]
            show = lambda cs: lab.score([chunks[c] for c in dedup(cs, chunks)][:10], t)  # noqa: E731
            res["semble"][key] = lab.score([chunks[c] for c in stack[:10]], t)
            res["semble, one chunk per file"][key] = show(stack)
            res[f"oracle top {depth}"][key] = perfect([chunks[c] for c in stack], t)
            by = sorted(stack, key=lambda c: -sc[c])
            res[f"model order of the stack's top {depth}"][key] = show(by)
            res[f"model order of the stack's top {depth}, all chunks"][key] = lab.score([chunks[c] for c in by[:10]], t)
            a, b = lab.rrf(stack, 10), lab.rrf(by, 10)
            for w in (0.3, 0.5, 0.7):
                res[f"RRF(k=10) of stack and model, w={w}"][key] = show(sorted(stack, key=lambda c: -((1 - w) * a[c] + w * b[c])))
            # the model list enters before the rerank stack; Jev scored only semble's top 20, the others the fused top 32
            third = sorted(p["fused"] if set(p["fused"]) <= set(sc) else sc, key=lambda c: -sc[c])
            v, q = lab.dense("blink-int8", repo)
            base = lab.pipeline(repo, i, lab.topk(v @ q[i], 50))
            for beta in (0.3, 0.5, 0.7):
                r = lab.rrf(third)
                mix = {c: (1 - beta) * base.get(c, 0.0) + beta * r.get(c, 0.0) for c in sorted({*base, *r})}
                res[f"third RRF list before the stack, b={beta}"][key] = lab.score(lab.rank(repo, t["query"], mix), t)
            res["model alone as first stage, then the stack"][key] = lab.score(lab.rank(repo, t["query"], lab.fuse([(1.0, third)])), t)
        print(f"\n{f.stem}: {len(scores)} dev queries (query mean, delta to semble on the same queries)")
        for name, per in res.items():
            print(f"| {name} | {ci(per, res['semble'])} |")


def dedup(cs, chunks):
    """Best chunk of each file first, then the others: the benchmark's targets are files."""
    seen, head, tail = set(), [], []
    for c in cs:
        (tail if chunks[c].file_path in seen else head).append(c)
        seen.add(chunks[c].file_path)
    return head + tail


if __name__ == "__main__":
    if sys.argv[1] == "oracle":
        res = lab.pmap(oracle, procs=3)
        base = json.loads((lab.CACHE / "runs" / "ablation.json").read_text())["hybrid"]
        for n in next(iter(res.values())):
            lab.report(n, {r: res[r][n] for r in res}, base=base, save="oracle")
    else:
        {"pools": pools, "score": score}[sys.argv[1]]()
