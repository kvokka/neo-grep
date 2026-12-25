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


def ask():
    for tree in TREES:
        root = t3.scope_of(tree)[0]
        (CACHE / "ask").mkdir(parents=True, exist_ok=True)
        (CACHE / f"ask/{tree}.json").write_text(json.dumps({"root": str(root), "queries": [q["query"] for q in queries(tree)]}))


if __name__ == "__main__":
    {"ask": ask}[sys.argv[1]]()
