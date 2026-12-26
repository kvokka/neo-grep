"""The open queries, the scores and the intervals. Nothing here reads a query of a closed set unless `closed` is asked for."""
import json
import sys
from pathlib import Path

import numpy as np

EXP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP / "bench"))
import bench  # noqa: E402
import t3  # noqa: E402

OWN = EXP / "_cache/053"
TREES = ("t3code", "juju", "otp", "gravitino", "velox")
CLOSED = ("iggy", "galaxy", "orchard", "flow")
SPECS = bench.load_specs()


def tasks(half="dev", trees=TREES):
    """(set, tree, class, query, targets, id, directory), by tree."""
    split = set(json.loads((EXP / "bench/splits.json").read_text())[half])
    n = {}
    for t in bench.load_tasks(SPECS):
        i = n[t["repo"]] = n.get(t["repo"], -1) + 1
        if t["repo"] in split:
            yield "semble", t["repo"], t["category"], t["query"], t["targets"], f"{t['repo']}-{i}", bench.repo_dir(SPECS[t["repo"]])
    ours = set(json.loads((EXP / "bench/t3-splits.json").read_text())[half])
    for s in trees:
        root, _, path = t3.scope_of("fair" if s == "t3code" else s)
        for q in t3.load_queries(path):
            if s != "t3code" or q["id"] in ours:
                yield s, s, q["class"], q["query"], q["relevant"], q["id"], root


def measure(which, hits, targets):
    """NDCG@10 by file and by span, lines in the top 5."""
    hits = [h if isinstance(h, dict) else dict(zip(("path", "start_line", "end_line"), h)) for h in hits]
    lines = sum(h["end_line"] - h["start_line"] + 1 for h in hits[:5] if h.get("start_line") is not None)
    if which == "semble":
        s = bench.score_query(hits, targets)[0]
        return s, s, lines
    s = t3.score(hits, targets)
    return s["file"]["ndcg10"], s["span"]["ndcg10"], lines


class Draws:
    """Paired bootstrap with the same draws for every comparison. semble: repositories, then queries in each, and the mean over
    repositories. Trees: queries inside each tree, and the mean over all."""

    def __init__(self, groups, by_group, n=10_000, seed=53):
        groups = np.asarray(groups)
        self.parts = [np.flatnonzero(groups == g) for g in dict.fromkeys(groups)]
        self.by_group = by_group
        self.n, self.seed = n, seed

    def mean(self, d):
        return np.mean([d[p].mean() for p in self.parts]) if self.by_group else d.mean()

    def interval(self, d):
        """(mean, low, high) of a difference per query."""
        d, rng = np.asarray(d, float), np.random.default_rng(self.seed)
        inside = np.array([d[p][rng.integers(0, len(p), (self.n, len(p)))].mean(1) for p in self.parts])
        if self.by_group:
            # A repository that is drawn twice has two draws of its queries.
            k = len(self.parts)
            pick, at = rng.integers(0, k, (self.n, k)), rng.integers(0, self.n, (self.n, k))
            means = inside[pick, at].mean(1)
        else:
            means = (inside * np.array([len(p) for p in self.parts])[:, None]).sum(0) / len(d)
        return self.mean(d), *np.percentile(means, [2.5, 97.5])


def cell(i):
    star = "*" if i[1] > 0 or i[2] < 0 else ""
    return f"{i[0]:+.4f} [{i[1]:+.4f}, {i[2]:+.4f}]{star}"


if __name__ == "__main__":  # writes the files for dump.patch
    ask = {}
    for _, tree, _, query, _, _, root in tasks():
        ask.setdefault(tree, {"root": str(root), "queries": []})["queries"].append(query)
    (OWN / "ask").mkdir(parents=True, exist_ok=True)
    for tree, a in ask.items():
        (OWN / f"ask/{tree}.json").write_text(json.dumps(a))
    print(len(ask), sum(len(a["queries"]) for a in ask.values()))
