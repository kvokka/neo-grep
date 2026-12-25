"""The competitors on the open sets: others.py TOOL... Keeps `measure` per query in _cache/053/rows/others-TOOL.jsonl, and the cost.
Run it under the shared lock. zvec-grep runs without its daemon, whose port other checkouts can use."""
import json
import os
import resource
import sys
import time

from common import OWN, bench, measure, t3, tasks


def tree_of(root):
    """zvec-grep writes into the tree, so it has a copy."""
    if bench.REPOS_DIR in root.parents:
        name = root.relative_to(bench.REPOS_DIR)
        base, copy = bench.REPOS_DIR / name.parts[0], bench.REPOS_DIR.with_name("semble-bench-zg") / name.parts[0]
        inside = copy / "/".join(name.parts[1:])
    else:
        base, copy = root, root.with_name(root.name + "-zg")
        inside = copy
    if not copy.exists():
        copy.parent.mkdir(exist_ok=True)
        bench.subprocess.run(["cp", "-a", "--reflink=auto", base, copy], check=True)
    return inside


TOOLS = {
    "semble": bench.ADAPTERS["semble"],
    "semble-all": lambda: bench._semble_api(("code", "docs", "config")),
    "zvec-grep": lambda: bench._zvec("full", tree_of, "direct"),
    "zvec-grep-short": lambda: bench._zvec("short", tree_of, "direct"),
}

if __name__ == "__main__":
    os.environ.setdefault("SEMBLE_CACHE_LOCATION", str(OWN / "semble"))
    for tool in sys.argv[1:]:
        search, last = TOOLS[tool](), None
        out = OWN / f"rows/others-{tool}.jsonl"
        done = [json.loads(x) for x in out.read_text().splitlines()] if out.exists() else []
        with out.open("a") as f:
            for t in sorted(tasks(), key=lambda t: t[1])[len(done):]:
                if t[6] != last:
                    last, started = t[6], time.time()
                    if tool.startswith("zvec"):
                        search.index(tree_of(t[6]))
                    search(t[6], "warm up the index", 10)
                    who = resource.RUSAGE_SELF if tool.startswith("semble") else resource.RUSAGE_CHILDREN
                    print(tool, t[1], f"ready in {time.time() - started:.1f} s, peak RSS {resource.getrusage(who).ru_maxrss // 1024} MB", flush=True)
                started = time.perf_counter()
                hits = search(t[6], t[3], 10)
                ms = (time.perf_counter() - started) * 1000
                f.write(json.dumps({"set": t[0], "repo": t[1], "class": t[2], "id": t[5], "ms": round(ms, 2), "row": measure(t[0], hits, t[4])}) + "\n")
