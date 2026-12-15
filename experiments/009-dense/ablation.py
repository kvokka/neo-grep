"""Q1: sparse-only vs hybrid vs dense-only, raw and reranked, by category and by lexical overlap query/target.

Writes results/ablation.jsonl and the pipeline's per-query scores to _cache/009/runs/*.json.
"""

import json
import re
from collections import defaultdict

import numpy as np

import lab
from semble.tokens import split_identifier

VARIANTS = {  # name: (alpha override, rerank)
    "hybrid": (None, True), "sparse-only": (0.0, True), "dense-only": (1.0, True),
    "hybrid raw": (None, False), "sparse raw": (0.0, False), "dense raw": (1.0, False),
}


def run(repo):
    v, q = lab.dense("blink-int8", repo)
    out = defaultdict(list)
    for i, t in enumerate(lab.tasks_by_repo()[repo]):
        order = lab.topk(v @ q[i], 50)
        for name, (alpha, rerank) in VARIANTS.items():
            fused = lab.pipeline(repo, i, order, alpha=alpha)
            if rerank:  # semble turns path penalties off at alpha = 1: keep them on, so only the retriever differs
                hits = lab.rank(repo, t["query"], fused)
            else:
                hits = [lab.corpus(repo)[0][c] for c in sorted(fused, key=lambda c: -fused[c])[:10]]
            out[name].append(lab.score(hits, t))
    out["overlap"] = [overlap(repo, t) for t in lab.tasks_by_repo()[repo]]
    return dict(out)


_STOP = set("a an and are as at be by do does for from has have how if in is it not of on or the to was what when where"
            " which who why with that this into all via each can its use used using".split())


def words(text):
    return {w.lower() for tok in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text) for w in split_identifier(tok) if len(w) > 2}


def overlap(repo, t):
    """Share of the query's content words found in the target files (text + path), best target; prefix of 5 counts."""
    qw = words(t["query"]) - _STOP
    if not qw:
        return 1.0
    best = 0.0
    for tg in t["targets"]:
        cs = [c for c in lab.corpus(repo)[0] if c.file_path == tg["path"] or tg["path"].endswith("/" + c.file_path)]
        tw = set().union(*(words(c.content) for c in cs), words(tg["path"])) if cs else set()
        pre = {w[:5] for w in tw}
        best = max(best, sum(w in tw or (len(w) >= 5 and w[:5] in pre) for w in qw) / len(qw))
    return best


if __name__ == "__main__":
    res = lab.pmap(run)
    per = {n: {r: res[r][n] for r in res} for n in [*VARIANTS, "overlap"]}
    (lab.CACHE / "runs").mkdir(exist_ok=True)
    (lab.CACHE / "runs" / "ablation.json").write_text(json.dumps(per))
    for n in VARIANTS:
        lab.report(n, per[n], base=per["hybrid"], save="ablation")
    rows = [(r, t["category"], ov, h, s) for r in res for t, ov, h, s in
            zip(lab.tasks_by_repo()[r], per["overlap"][r], per["hybrid"][r], per["sparse-only"][r])]
    print("\ndense gain (hybrid - sparse-only), query mean; CI = bootstrap clustered by repo")

    def line(label, sel):
        by = defaultdict(list)
        for r, _, _, h, s in sel:
            by[r].append((h - s, h, s))
        rs = [np.array(x) for x in by.values()]
        rng = np.random.default_rng(0)
        sums, cnt = np.array([x[:, 0].sum() for x in rs]), np.array([len(x) for x in rs])
        d = rng.integers(0, len(rs), (10000, len(rs)))
        lo, hi = np.percentile(sums[d].sum(1) / cnt[d].sum(1), [2.5, 97.5])
        a = np.concatenate(rs)
        up, down = (a[:, 0] > 1e-9).sum(), (a[:, 0] < -1e-9).sum()
        print(f"| {label} | {len(a)} | {a[:, 2].mean():.3f} | {a[:, 1].mean():.3f} | {a[:, 0].mean():+.4f} [{lo:+.4f},{hi:+.4f}] | {up}/{down} |")

    for sp in ("dev", "test", "all"):
        rr = [x for x in rows if sp == "all" or x[0] in lab.SPLITS[sp]]
        print(sp)
        for c in ("semantic", "architecture", "symbol"):
            line(c, [x for x in rr if x[1] == c])
        for lo, hi in ((0, .5), (.5, .75), (.75, .999), (.999, 1.1)):
            line(f"overlap [{lo},{hi}) non-symbol", [x for x in rr if x[1] != "symbol" and lo <= x[2] < hi])
