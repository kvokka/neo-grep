"""semble's own top 10 for the tuning half, kept in _cache/020/semble-top10.json. classify.py reads them."""
import json
from collections import defaultdict

from common import CACHE, DEV, bench

specs = bench.load_specs()
by = defaultdict(list)
for t in bench.load_tasks(specs):
    by[t["repo"]].append(t)


def semble_lists():
    f = CACHE / "semble-top10.json"
    if not f.exists():
        s, out = bench.ADAPTERS["semble"](), {}
        for r in DEV:
            for q, t in enumerate(by[r]):
                out[f"{r}/{q}"] = s(bench.repo_dir(specs[r]), t["query"], 10)
        f.write_text(json.dumps(out))
    return json.loads(f.read_text())
