"""semble with all content on its own benchmark (bench.py only has the default): _cache/017/semble-all.json, rows as in bench.py."""
import json
import os

os.environ.setdefault("SEMBLE_CACHE_LOCATION", "/tmp/semble-017")
from lab import CACHE, bench

specs, rows = bench.load_specs(), []
search = bench._semble_api(("code", "docs", "config"))
for t in bench.load_tasks(specs):
    h = search(bench.repo_dir(specs[t["repo"]]), t["query"], 10)
    n, r, m = bench.score_query(h, t["targets"])
    rows.append({"repo": t["repo"], "query": t["query"], "ndcg10": n, "recall10": r, "mrr10": m})
(CACHE / "semble-all.json").write_text(json.dumps(rows))
print(len(rows))
