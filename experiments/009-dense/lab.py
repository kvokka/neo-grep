"""Shared laboratory for experiment 009: semble 0.9.1 cut into stages, with its own objects, so one stage can be swapped.

Run everything from experiments/bench:  mise x -- uv run ../009-dense/<script>.py
`python lab.py build` caches, per repo: semble's chunks and, per query, semble's sparse top-200.
`python lab.py selftest` checks that the cut pipeline equals semble's committed result file, query by query.
"""

import json
import pickle
import sys
import zlib
from collections import defaultdict
from functools import cache
from multiprocessing import get_context
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
BENCH = HERE.parent / "bench"
CACHE = HERE.parent / "_cache" / "009"
MODELS = HERE.parent / "_data" / "models"
OUT = HERE / "results"
sys.path.insert(0, str(BENCH))
import bench  # noqa: E402

from semble.ranking import apply_query_boost, boost_multi_chunk_files, rerank_topk, resolve_alpha  # noqa: E402

SPLITS = json.loads((BENCH / "splits.json").read_text())
DEPTH = 200  # cached depth of the sparse list
PROCS = 4


@cache
def tasks_by_repo():
    by = defaultdict(list)
    for t in bench.load_tasks(bench.load_specs()):
        by[t["repo"]].append(t)
    return dict(sorted(by.items()))


def _build(repo):
    from semble import SembleIndex
    from semble.search import _search_sparse

    f = CACHE / "corpus" / f"{repo}.pkl"
    if f.exists():
        return repo, 0
    ix = SembleIndex.from_path(bench.repo_dir(bench.load_specs()[repo]))
    pos = {c: i for i, c in enumerate(ix.chunks)}
    sparse = [[(pos[r.chunk], r.score) for r in _search_sparse(t["query"], ix._sparse_index, ix.chunks, DEPTH, None)]
              for t in tasks_by_repo()[repo]]
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(pickle.dumps((ix.chunks, sparse)))
    return repo, len(ix.chunks)


@cache
def corpus(repo):
    """(chunks, per-query sparse top-200 as [(chunk index, score)])."""
    return pickle.loads((CACHE / "corpus" / f"{repo}.pkl").read_bytes())


def topk(scores, k):
    k = min(k, len(scores))
    p = np.argpartition(-scores, k - 1)[:k]
    return p[np.argsort(-scores[p], kind="stable")]


def rrf(order, k=60):
    return {int(c): 1.0 / (k + r) for r, c in enumerate(order, 1)}


def fuse(parts):
    """parts: [(weight, ranked chunk indices)] -> {chunk index: weighted RRF}, in chunk order (as semble's sort)."""
    out = defaultdict(float)
    for w, order in parts:
        if w:
            for c, s in rrf(order).items():
                out[c] += w * s
    return {c: out[c] for c in sorted(out)}


def rank(repo, query, fused, top_k=10, penalise=True):
    """semble's rerank stack on {chunk index: score}; returns the ranked Chunk list."""
    chunks = corpus(repo)[0]
    scores = {chunks[c]: s for c, s in fused.items()}
    boost_multi_chunk_files(scores)
    scores = apply_query_boost(scores, query, chunks)
    return [c for c, _ in rerank_topk(scores, top_k, penalise_paths=penalise)]


def score(hits, t):
    return bench.score_query([{"path": h.file_path, "start_line": h.start_line, "end_line": h.end_line} for h in hits],
                             t["targets"])[0]


def alpha_of(query):
    return resolve_alpha(query, None)


# ------------------------------------------------------------------ evaluation


_FN = None  # set before the fork, so closures reach the workers without pickling


def _call(repo):
    return _FN(repo)


def pmap(fn, repos=None, procs=PROCS):
    """fn(repo) over repos in forked workers, biggest first; returns {repo: value}."""
    repos = list(repos or tasks_by_repo())
    size = lambda r: -(CACHE / "corpus" / f"{r}.pkl").stat().st_size  # noqa: E731
    global _FN
    _FN = fn
    repos.sort(key=size)
    with get_context("fork").Pool(procs) as pool:
        return dict(zip(repos, pool.map(_call, repos, chunksize=1)))


def split_mean(per_repo, split):
    repos = per_repo if split == "all" else [r for r in per_repo if r in SPLITS[split]]
    return float(np.mean([np.mean(per_repo[r]) for r in repos]))


def boot(a, b, split="all", n=10000):
    """Paired 95% interval of mean-over-repos(a - b). Repos are resampled, then queries inside each drawn repo."""
    repos = [r for r in a if split == "all" or r in SPLITS[split]]
    rng = np.random.default_rng(0)
    # per repo: n bootstrap means of the paired query differences
    m = np.stack([(d := np.asarray(a[r]) - np.asarray(b[r]))[rng.integers(0, len(d), (n, len(d)))].mean(1) for r in repos])
    draw = rng.integers(0, len(repos), (n, len(repos)))
    means = m[draw, np.arange(n)[:, None]].mean(1)
    lo, hi = np.percentile(means, [2.5, 97.5])
    return float(lo), float(hi)


def baseline():
    """semble's per-query NDCG@10 from the committed full run."""
    rows = defaultdict(list)
    for q in json.loads((BENCH / "results" / "semble-full.json").read_text())["queries"]:
        rows[q["repo"]].append(q["ndcg10"])
    return dict(rows)


def report(name, per_repo, base=None, save=None):
    base = base or baseline()
    row = {"name": name}
    for s in ("dev", "test", "all"):
        row[s] = split_mean(per_repo, s)
        row[s + "_d"] = row[s] - split_mean(base, s)
        row[s + "_ci"] = boot(per_repo, base, s)
    cat = defaultdict(list)
    for r, ts in tasks_by_repo().items():
        for t, x in zip(ts, per_repo[r]):
            cat[t["category"]].append(x)
    row |= {c: float(np.mean(v)) for c, v in cat.items()}
    f = lambda s: f"{row[s]:.4f} ({row[s + '_d']:+.4f} [{row[s + '_ci'][0]:+.4f},{row[s + '_ci'][1]:+.4f}])"  # noqa: E731
    print(f"| {name} | {f('dev')} | {f('test')} | {f('all')} | {row['semantic']:.3f} | {row['architecture']:.3f} | {row['symbol']:.3f} |", flush=True)
    if save:
        OUT.mkdir(exist_ok=True)
        with (OUT / f"{save}.jsonl").open("a") as fh:
            fh.write(json.dumps(row) + "\n")
    return row


# ------------------------------------------------------------------ dense vectors


def dense(model, repo):
    """(chunk vectors f32 unit, query vectors f32 unit) cached by models.py."""
    d = CACHE / "dense" / model
    return np.load(d / f"{repo}.npy"), np.load(d / f"{repo}.q.npy")


def pipeline(repo, i, dense_order, sparse_depth=50, alpha=None, extra=()):
    """semble's hybrid for query i of repo, given the ranked dense list."""
    t = tasks_by_repo()[repo][i]
    a = alpha_of(t["query"]) if alpha is None else alpha
    sp = [c for c, _ in corpus(repo)[1][i][:sparse_depth]]
    return fuse([(a, dense_order), (1 - a, sp), *extra])


def selftest():
    def run(repo):
        v, q = dense("blink-int8", repo)
        return [score(rank(repo, t["query"], pipeline(repo, i, topk(v @ q[i], 50))), t)
                for i, t in enumerate(tasks_by_repo()[repo])]
    got, want = pmap(run), baseline()
    diff = [(r, i, a, b) for r in got for i, (a, b) in enumerate(zip(got[r], want[r])) if abs(a - b) > 1e-9]
    print("all", split_mean(got, "all"), split_mean(want, "all"), "queries that differ:", len(diff), diff[:5])
    assert abs(split_mean(got, "all") - split_mean(want, "all")) < 5e-4


if __name__ == "__main__":
    if sys.argv[1] == "build":
        with get_context("fork").Pool(2) as pool:
            for r, n in pool.imap_unordered(_build, tasks_by_repo()):
                print(r, n, flush=True)
    else:
        selftest()
