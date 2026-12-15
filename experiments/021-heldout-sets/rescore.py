"""Score the stored hits of every tool again with the current labels: no tool runs.

    cd ../bench && uv run python ../021-heldout-sets/rescore.py      # updates results/t3-<tool>-<repo>.json, prints the tables
"""

import json
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent / "bench"), str(Path(__file__).resolve().parent)]
import bench  # noqa: E402
import t3  # noqa: E402
from build import overlap  # noqa: E402

for repo in t3.REPOS:
    queries = {q["id"]: q for q in t3.load_queries(t3.scope_of(repo)[2])}
    plain = {i for i, q in queries.items() if q["class"] != "symbol" and not overlap(repo, q)[0]}
    paths = sorted(bench.RESULTS_DIR.glob(f"t3-*-{repo}.json"))
    for p in paths:
        run = json.loads(p.read_text())
        for r in run["queries"]:
            r.update(t3.score(r["hits"], queries[r["id"]]["relevant"]))
        run["summary"] = t3.summarize(run["queries"])
        p.write_text(json.dumps(run, indent=1) + "\n")
        mean = lambda level, rows: bench._mean([r[level]["ndcg10"] for r in rows])  # noqa: E731
        rows = [[r for r in run["queries"] if (r["id"] in plain) == want] for want in (True, False)]
        print(f"{run['tool']} ({repo}), NDCG@10 file / span: no word of the target {mean('file', rows[0]):.3f} / {mean('span', rows[0]):.3f} (n={len(rows[0])}), "
              f"other queries {mean('file', rows[1]):.3f} / {mean('span', rows[1]):.3f} (n={len(rows[1])})")
    if paths:  # the runs of 036 are in its own directory
        t3.print_tables(paths)
    print()
