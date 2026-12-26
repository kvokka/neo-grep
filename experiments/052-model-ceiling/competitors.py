"""Runs `ng` (NG_BIN) and the competitors on the open queries of the five trees: _cache/052/competitors, hits and scores per query.
semble needs 2.6 GB: run it under the shared lock. zvec-grep runs without its daemon, whose port other checkouts may use."""
import json
import os
import resource
import subprocess
import sys
import time

import lab
from lab import CACHE, TREES, t3

bench = t3.bench
ZG = lab.EXP / "_data/zg-install/node_modules/.bin/zg"


def zg_tree(repo):
    return t3.ZG_TREE if repo == t3.FAIR else repo.with_name(repo.name + "-zg")


TOOLS = {
    "ng": bench.ADAPTERS["neo-grep"],
    "zvec-grep": lambda: bench._zvec("full", zg_tree, "direct"),
    "zvec-grep-short": lambda: bench._zvec("short", zg_tree, "direct"),
    "semble": bench.ADAPTERS["semble"],
    "semble-all": lambda: bench._semble_api(("code", "docs", "config")),
}


def main(tools):
    os.chdir(lab.EXP / "bench")  # semble also obeys the .gitignore files between the current directory and the tree, and ours leaves out _data
    os.environ.setdefault("NG_INDEX_DIR", str(CACHE / "ng-index"))
    os.environ.setdefault("SEMBLE_CACHE_LOCATION", str(CACHE / "semble"))
    for tool in tools:
        search = TOOLS[tool]()
        for tree in TREES:
            out = CACHE / f"competitors/{tool}-{tree}.json"
            if out.exists():
                continue
            root = t3.scope_of(tree)[0]
            started = time.time()
            if tool == "zvec-grep":
                search.index(zg_tree(root))
            if tool == "ng":
                subprocess.run([os.environ["NG_BIN"], "index", str(root)], check=True, capture_output=True)
            search(root, "warm up the index", 10)
            built = time.time() - started
            rows, summary = t3.evaluate(search, root, lab.queries(tree))
            assert sum(bool(r["hits"]) for r in rows) > len(rows) / 2, f"{tool} finds nothing in {tree}"
            who = resource.RUSAGE_SELF if tool.startswith("semble") else resource.RUSAGE_CHILDREN
            out.write_text(json.dumps({"tool": tool, "tree": tree, "build_s": round(built, 2), "rss_mb": resource.getrusage(who).ru_maxrss // 1024, "queries": rows}))
            print(tool, tree, f"build {built:.1f} s", {c: (v["file"]["ndcg10"], v["span"]["ndcg10"]) for c, v in summary.items()}, sum("error" in r for r in rows), "errors", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:] or list(TOOLS))
