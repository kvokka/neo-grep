"""Shared laboratory: cached repos, semble's ranking with every constant exposed, metrics, bootstrap.

`mise x -- uv run ../007-ranking/lab.py` (from experiments/bench) checks that the replica equals semble hit for hit.
"""
import json
import pickle
import sys
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "bench"))
from bench import load_specs, load_tasks, score_query  # noqa: E402
from semble.ranking import boosting as B  # noqa: E402
from semble.ranking import penalties as P  # noqa: E402
from semble.types import Chunk  # noqa: E402

CACHE = HERE.parent / "_cache" / "007"
SPLITS = json.loads((HERE.parent / "bench" / "splits.json").read_text())
SPECS = load_specs()
TASKS = defaultdict(list)
for _t in load_tasks(SPECS):
    TASKS[_t["repo"]].append(_t)

SEMBLE = dict(rrf_k=60, pool=50, alpha_sym=0.3, alpha_nl=0.5, coherence=0.3, definition=3.0, def_stem=1.5, embedded=0.5,
              stem=1.0, test=0.3, reexport=0.5, compat=0.3, examples=0.3, dts=0.7, decay=0.3)


@lru_cache(maxsize=None)
def load(repo):
    with open(CACHE / f"{repo}.pkl", "rb") as f:
        d = pickle.load(f)
    d["chunks"] = [Chunk(content=c[3], file_path=c[0], start_line=c[1], end_line=c[2]) for c in d["chunks"]]
    d["pos"] = {c: i for i, c in enumerate(d["chunks"])}
    return d


def topk(scores, k, positive=False):
    # ties broken by position, which semble leaves to argpartition
    order = np.argsort(-scores, kind="stable")[:k] if k >= len(scores) else None
    if order is None:
        part = np.argpartition(-scores, k)[:k]
        order = part[np.lexsort((part, -scores[part]))]
    return [int(i) for i in order if not positive or scores[i] > 0]


def fuse(d, qi, p):
    q = d["queries"][qi]
    alpha = p["alpha_sym"] if B.is_symbol_query(q) else p["alpha_nl"]
    out = defaultdict(float)
    for w, s, pos in ((alpha, d["dense"][qi], False), (1 - alpha, d["sparse"][qi], True)):
        for r, i in enumerate(topk(s, p["pool"], pos), 1):
            out[i] += w / (p["rrf_k"] + r)
    return dict(sorted(out.items(), key=lambda kv: d["chunks"][kv[0]].start_line))


def penalty(path, p):
    m = 1.0
    if P._TEST_FILE_RE.search(path) or P._TEST_DIR_RE.search(path):
        m *= p["test"]
    if path.rsplit("/", 1)[-1] in P._REEXPORT_FILENAMES:
        m *= p["reexport"]
    if P._COMPAT_DIR_RE.search(path):
        m *= p["compat"]
    if P._EXAMPLES_DIR_RE.search(path):
        m *= p["examples"]
    if path.endswith(".d.ts"):
        m *= p["dts"]
    return m


def semble_rank(d, qi, p=SEMBLE, k=10):
    """semble.search.search with constants from p. Returns chunk ids."""
    q, chunks = d["queries"][qi], d["chunks"]
    scores = {chunks[i]: s for i, s in fuse(d, qi, p).items() if s}
    if not scores:
        return []
    B._FILE_COHERENCE_BOOST_FRAC, B._DEFINITION_BOOST_MULTIPLIER = p["coherence"], p["definition"]
    B._EMBEDDED_SYMBOL_BOOST_SCALE, B._STEM_BOOST_MULTIPLIER = p["embedded"], p["stem"]
    B.boost_multi_chunk_files(scores)
    scores = B.apply_query_boost(scores, q, chunks)
    pen = {c: s * penalty(c.file_path, p) for c, s in scores.items()}
    return [d["pos"][c] for c in saturate(sorted(pen, key=lambda c: -pen[c]), pen, p["decay"], k)]


def saturate(ranked, scores, decay, k):
    seen, out = defaultdict(int), []
    for c in ranked:
        out.append((scores[c] * decay ** seen[c.file_path], c))
        seen[c.file_path] += 1
    out.sort(key=lambda t: -t[0])
    return [c for _, c in out[:k]]


def hits(d, ids):
    cs = [d["chunks"][i] for i in ids]
    return [{"path": c.file_path, "start_line": c.start_line, "end_line": c.end_line} for c in cs]


def evaluate(rank, repos):
    """rank(d, qi) -> chunk ids. Returns rows [(repo, qi, ndcg, recall, mrr, top1)]."""
    rows = []
    for repo in repos:
        d = load(repo)
        for qi, t in enumerate(TASKS[repo]):
            h = hits(d, rank(d, qi))
            rows.append((repo, qi, *score_query(h, t["targets"]), float(score_query(h[:1], t["targets"], 1)[2] > 0)))
    return rows


def repo_mean(rows, col=2):
    by = defaultdict(list)
    for r in rows:
        by[r[0]].append(r[col])
    return float(np.mean([np.mean(v) for v in by.values()]))


def bootstrap(a, b, n=10000, seed=7):
    """95% interval of repo_mean(a) - repo_mean(b): resample repos, then queries inside each drawn repo."""
    by = defaultdict(list)
    for x, y in zip(a, b, strict=True):
        assert x[:2] == y[:2]
        by[x[0]].append(x[2] - y[2])
    diffs = [np.array(v) for v in by.values()]
    rng = np.random.default_rng(seed)
    # bootstrap distribution of each repo's mean, then draw repos
    inner = np.stack([v[rng.integers(0, len(v), (n, len(v)))].mean(1) for v in diffs])
    stats = np.empty(n)
    for j in range(n):
        pick = rng.integers(0, len(diffs), len(diffs))
        # the same repo drawn twice gets independent inner resamples
        stats[j] = inner[pick, rng.integers(0, n, len(diffs))].mean()
    return float(np.mean([v.mean() for v in diffs])), *map(float, np.percentile(stats, [2.5, 97.5]))


if __name__ == "__main__":
    repos = sorted(TASKS)
    bad = total = 0
    for r in repos:
        d = load(r)
        for qi in range(len(d["queries"])):
            mine = [(h["path"], h["start_line"], h["end_line"]) for h in hits(d, semble_rank(d, qi))]
            total += 1
            bad += mine != d["semble"][qi]
    base = evaluate(semble_rank, repos)
    print(f"queries with any difference from semble's own top 10: {bad} of {total}")
    for name, rs in (("dev", SPLITS["dev"]), ("test", SPLITS["test"]), ("all", repos)):
        sub = [x for x in base if x[0] in set(rs)]
        print(name, *(f"{m}={repo_mean(sub, c):.4f}" for c, m in ((2, "ndcg"), (3, "recall"), (4, "mrr"), (5, "top1"))))
