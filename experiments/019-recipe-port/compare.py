"""Scores the stages that `benchmark_queries` (src/search/parity.rs) wrote next to those of recipe.py, with the harness scorer.

From experiments/bench:  mise x -- uv run python ../019-recipe-port/compare.py [OURS_DIR]
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "bench"))
import bench  # noqa: E402
import t3  # noqa: E402

CACHE = HERE.parent / "_cache" / "019"
SPLIT = json.loads((bench.HERE / "splits.json").read_text())
T3DEV = set(json.loads((bench.HERE / "t3-splits.json").read_text())["dev"])
as_hits = lambda rows: [{"path": p, "start_line": a, "end_line": b} for p, a, b, _ in rows]  # noqa: E731


def load(where):
    out = {}
    for f in sorted((CACHE / where).glob("*.json")):
        data = json.loads(f.read_text())
        out[f.stem] = data["queries"] if isinstance(data, dict) else data
    return out


def scores(runs, stage):
    """{(split, metric): value} of both benchmarks."""
    by_repo, rows = defaultdict(list), []
    for t in bench.load_tasks(bench.load_specs()):
        q = runs[t["repo"]][len(by_repo[t["repo"]])]
        assert q["query"] == t["query"]
        by_repo[t["repo"]].append(bench.score_query(as_hits(q[stage]), t["targets"])[0])
    for q, ours in zip(t3.load_queries(), runs["t3code"], strict=True):
        assert q["query"] == ours["query"]
        rows.append({"id": q["id"], "class": q["class"], **t3.score(as_hits(ours[stage]), q["relevant"])})
    out = {}
    for split, repos in (("dev", SPLIT["dev"]), ("test", SPLIT["test"]), ("all", list(by_repo))):
        out[split, "semble"] = sum(sum(by_repo[r]) / len(by_repo[r]) for r in repos) / len(repos)
        some = [r for r in rows if split == "all" or (r["id"] in T3DEV) == (split == "dev")]
        s = t3.summarize(some)["overall"]
        out |= {(split, "t3 file"): s["file"]["ndcg10"], (split, "t3 span"): s["span"]["ndcg10"], (split, "lines top 5"): s["lines5"], (split, "r100L"): s["span"]["r100L"]}
    return out


def agreement(ours, ref):
    """Share of queries with the same first result, and why the others differ."""
    for name, repos in (("semble", [r for r in ref if r != "t3code"]), ("t3code", ["t3code"])):
        n, same, same_file, why = 0, 0, 0, Counter()
        for r in repos:
            for a, b in zip(ours[r], ref[r], strict=True):
                n += 1
                x, y = (a["hits"] or [[None] * 4])[0], (b["hits"] or [[None] * 4])[0]
                same += x[:3] == y[:3]
                same_file += x[0] == y[0]
                if x[:3] != y[:3]:
                    why["other lines of the same file" if x[0] == y[0] else "file not searched" if y[0] not in a["files"] else "other order of the files"] += 1
        print(f"| {name} | {n} | {same / n:.1%} | {same_file / n:.1%} | {dict(why)} |")


if __name__ == "__main__":
    ref, ours = load("reference"), load(sys.argv[1] if len(sys.argv) > 1 else "ours")
    for stage in ("bm25f", "hits"):
        a, b = scores(ours, stage), scores(ref, stage)
        print(f"\n| {stage} | ours | reference | difference |\n| --- | ---: | ---: | ---: |")
        for k in a:
            print(f"| {' '.join(k)} | {a[k]:.4f} | {b[k]:.4f} | {a[k] - b[k]:+.4f} |")
    print("\n| benchmark | queries | same first chunk | same first file | the others |\n| --- | ---: | ---: | ---: | --- |")
    agreement(ours, ref)
