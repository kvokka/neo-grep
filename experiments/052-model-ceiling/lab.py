"""Shared by the scripts of 052: the queries, the trees and the metrics of `t3.py`. Caches: experiments/_cache/052."""
import json
import sys
from pathlib import Path

import numpy as np

EXP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP / "bench"))
import t3  # noqa: E402

CACHE = EXP / "_cache/052"
TREES = ("fair", "juju", "otp", "gravitino", "velox")  # `fair` is t3code; only open sets are named here


def queries(tree):
    """The open queries of a tree. Of t3code only the dev half."""
    rows = t3.load_queries(t3.scope_of(tree)[2])
    if tree == "fair":
        dev = set(json.loads((EXP / "bench/t3-splits.json").read_text())["dev"])
        rows = [q for q in rows if q["id"] in dev]
    return rows


class Tree:
    """The chunks of a tree as `ng` cuts them."""

    def __init__(self, name):
        self.name, self.dir = name, CACHE / "dump" / name
        self.paths = json.loads((self.dir / "files.json").read_text())
        rows = [json.loads(line) for line in (self.dir / "chunks.jsonl").open()]
        self.file = np.array([r[0] for r in rows])
        self.lines = np.array([r[1:3] for r in rows])
        self.head, self.text = [r[3] for r in rows], [r[4] for r in rows]
        self.first = np.searchsorted(self.file, np.arange(len(self.paths) + 1))
        self.number = {p: i for i, p in enumerate(self.paths)}
        self.queries = queries(name)

    def document(self, chunk):
        """What every model reads: the path, the header that `ng` has for the chunk, and the text."""
        return f"{self.paths[self.file[chunk]]}\n{self.head[chunk]}\n{self.text[chunk]}".strip()

    def targets(self, q, grade=2):
        """(chunks that overlap a target, files of targets) with at least this grade."""
        spans = [s for s in q["relevant"] if s["grade"] >= grade and s["path"] in self.number]
        chunks = [c for s in spans for f in [self.number[s["path"]]] for c in range(self.first[f], self.first[f + 1])
                  if self.lines[c, 0] <= s["end_line"] and s["start_line"] <= self.lines[c, 1]]
        return sorted(set(chunks)), sorted({self.number[s["path"]] for s in spans})


GAP, CONTEXT = 3.0, 40  # src/search/recipe.rs


def show(t, files, k=10):
    """The first k results as `ng` prints them, from (value, chunks best first) per file: a further chunk loses GAP, and the n-th result grows to 40 / n lines."""
    order = sorted(((value - GAP * n, chunk) for value, chunks in files for n, chunk in enumerate(chunks)), key=lambda x: -x[0])
    hits, shown = [], set()
    for _, chunk in order:
        if len(hits) == k:
            break
        if chunk in shown:
            continue
        a, b, f = chunk, chunk, t.file[chunk]
        size = lambda a, b: t.lines[b, 1] + 1 - t.lines[a, 0]  # noqa: E731
        while True:
            wider = [(size(x, y), x, y) for x, y, new in ((a - 1, b, a - 1), (a, b + 1, b + 1)) if t.first[f] <= new < t.first[f + 1] and new not in shown]
            if not wider or min(wider, key=lambda w: w[0])[0] > CONTEXT // (len(hits) + 1):
                break
            _, a, b = min(wider, key=lambda w: w[0])
        shown.update(range(a, b + 1))
        hits.append({"path": t.paths[f], "start_line": int(t.lines[a, 0]), "end_line": int(t.lines[b, 1])})
    return hits


def measure(hits, q):
    """file and span NDCG@10, r100L, lines of the top 5."""
    s = t3.score(hits, q["relevant"])
    return s["file"]["ndcg10"], s["span"]["ndcg10"], s["span"]["r100L"], s["lines5"]


def interval(d, groups=None, draws=10_000):
    """Mean and 95% interval of paired differences. groups: they are drawn first, then the queries inside."""
    d, random = np.asarray(d, float), np.random.default_rng(0)
    if groups is None:
        means = np.concatenate([d[random.integers(0, len(d), (1000, len(d)))].mean(1) for _ in range(draws // 1000)])
    else:
        parts = [d[np.asarray(groups) == g] for g in sorted(set(groups))]
        means = [np.concatenate([p[random.integers(0, len(p), len(p))] for p in (parts[i] for i in random.integers(0, len(parts), len(parts)))]).mean() for _ in range(draws)]
    low, high = np.percentile(means, [2.5, 97.5])
    return d.mean(), low, high


def cell(d, groups=None):
    mean, low, high = interval(d, groups)
    return f"{mean:+.3f} [{low:+.3f}, {high:+.3f}]" + ("*" if low > 0 or high < 0 else "")


def ask():
    for tree in TREES:
        root = t3.scope_of(tree)[0]
        (CACHE / "ask").mkdir(parents=True, exist_ok=True)
        (CACHE / f"ask/{tree}.json").write_text(json.dumps({"root": str(root), "queries": [q["query"] for q in queries(tree)]}))


if __name__ == "__main__":
    {"ask": ask}[sys.argv[1]]()
