"""Compares the stages of `ng` with golden.json of 020 on flask and express. From experiments/bench of a checkout with the benchmark:

    mise x -- uv run python ../022-recipe-020-port/golden.py ask OUT    # OUT/reference/*.json: the queries, for the test below
    ln -s OUT experiments/_cache/019; NG_RECIPE=020 cargo test --release -- --ignored benchmark_queries
    mise x -- uv run python ../022-recipe-020-port/golden.py check OUT
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "bench"))
import bench  # noqa: E402

golden = json.loads((HERE.parent / "020-semble-gap" / "golden.json").read_text())
names, out = golden["feature order"], Path(sys.argv[2])
if sys.argv[1] == "ask":
    (out / "reference").mkdir(parents=True, exist_ok=True)
    for repo, data in golden["repos"].items():
        root = str(bench.repo_dir(bench.load_specs()[repo]))
        (out / "reference" / f"{repo}.json").write_text(json.dumps({"root": root, "queries": [{"query": q} for q in data["queries"]]}))
    sys.exit()
for repo, data in golden["repos"].items():
    ours = {q["query"]: q for q in json.loads((out / "ours" / f"{repo}.json").read_text())}
    for query, theirs in data["queries"].items():
        mine = ours[query]
        worst = {}
        for path, values in theirs["files in order"].items():
            for name, a, b in zip(names, mine["files"].get(path, []), values):
                worst[name] = max(worst.get(name, 0), abs(a - b))
        off = {n: round(v, 4) for n, v in worst.items() if v > 1e-4}
        lists = [f"{p}:{a}-{b}" for p, a, b, _ in mine["hits"]] == [place for place, _ in theirs["top 10"]]
        print(f"{repo}: {query!r}: gate {abs(mine['gate'] - theirs['gate']):.4f}, files {len(mine['files'])} of {theirs['candidate files']}, same top 10: {lists}, features off by more than 1e-4: {off}")
