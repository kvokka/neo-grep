"""Tables from result files of the harness (bench/bench.py and bench/t3.py).

From experiments/bench:
    mise x -- uv run python ../022-recipe-020-port/scores.py reference LISTS    # 020's recipe-top10.json, scored by the harness
    mise x -- uv run --with numpy python ../022-recipe-020-port/scores.py interval A B [A2 B2]    # paired bootstrap, B - A; more pairs are pooled
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench"))
import bench  # noqa: E402
import t3  # noqa: E402

METRICS = [("file", "ndcg10"), ("span", "ndcg10"), ("file", "s1"), ("span", "s1")]


def reference(path):
    lists, n, by_repo = json.loads(Path(path).read_text()), defaultdict(int), defaultdict(list)
    for t in bench.load_tasks(bench.load_specs()):
        entry = lists[f"{t['repo']}/{n[t['repo']]}"]
        n[t["repo"]] += 1
        assert entry["query"] == t["query"]
        by_repo[t["repo"]].append(bench.score_query(entry["hits"], t["targets"])[0])
    print(f"semble's benchmark: {sum(sum(x) / len(x) for x in by_repo.values()) / len(by_repo):.4f}")
    by_query = {e["query"]: e["hits"] for key, e in lists.items() if key.split("/")[0] not in by_repo}
    s = t3.summarize([{"class": q["class"], **t3.score(by_query[q["query"]], q["relevant"])} for q in t3.load_queries()])["overall"]
    print(f"t3code: file {s['file']['ndcg10']:.4f}, span {s['span']['ndcg10']:.4f}, success@1 {s['file']['s1']:.4f} / {s['span']['s1']:.4f}, lines in the top 5 {s['lines5']}")


def interval(files):
    import numpy as np

    rng = np.random.default_rng(0)
    runs = [json.loads(Path(f).read_text())["queries"] for f in files]
    pairs = [(a, b) for x, y in zip(runs[::2], runs[1::2]) for a, b in zip(x, y, strict=True)]
    assert all(a["query"] == b["query"] for a, b in pairs)
    show = lambda name, mean, draws: print(f"| {name} | {mean:+.4f} | [{np.percentile(draws, 2.5):+.4f}, {np.percentile(draws, 97.5):+.4f}] |")  # noqa: E731
    if "repo" in pairs[0][0]:  # semble's benchmark: repositories are drawn, then their queries, as in 017
        diff = defaultdict(list)
        for a, b in pairs:
            diff[a["repo"]].append(b["ndcg10"] - a["ndcg10"])
        diff = [np.array(d) for d in diff.values()]
        draws = [np.mean([rng.choice(diff[i], len(diff[i])).mean() for i in rng.integers(0, len(diff), len(diff))]) for _ in range(10000)]
        return show("ndcg10", np.mean([d.mean() for d in diff]), draws)
    for group in ["all", *sorted({a["class"] for a, _ in pairs})]:
        some = [(a, b) for a, b in pairs if group in ("all", a["class"])]
        for level, metric in METRICS if group == "all" else METRICS[:2]:
            d = np.array([b[level][metric] - a[level][metric] for a, b in some])
            show(f"{group} {level} {metric}", d.mean(), rng.choice(d, (10000, len(d))).mean(1))


if __name__ == "__main__":
    interval(sys.argv[2:]) if sys.argv[1] == "interval" else reference(sys.argv[2])
