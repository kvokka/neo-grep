"""`bench.py` with a record of all hits of every query, and with zvec-grep 0.2.1, the version semble's README has a number for.

    cd experiments/bench && mise x -- uv run ../029-search-cost/record.py run TOOL --out FILE.json

Takes the arguments of bench.py. Writes FILE.hits.jsonl next to FILE.json: what accuracy.py scores again in other ways.
`zvec-grep-0.2.1` runs the commands of semble's own harness, benchmarks/baselines/zvecgrep.py.
Install: mkdir _data/zg-install-021, then there `npm install @zvec/zvec-grep@0.2.1`.
"""

import json
import os
import re
import subprocess
import sys
from functools import cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench"))
import bench  # noqa: E402

DATA = bench.HERE.parent / "_data"
OLD = str(DATA / "zg-install-021/node_modules/.bin/zg")


def old_zvec():
    env = {**os.environ, "ZVEC_GREP_HOME": str(DATA / "zg-home-021"), "ZVEC_GREP_MODEL_CACHE": str(DATA / "zg-models-021")}
    hit = re.compile(r"#\d+\s+matchedBy=\S+\s+(.+):(\d+)-(\d+)$")

    @cache
    def tree_of(repo_path):
        name, copies = repo_path.relative_to(bench.REPOS_DIR), DATA / "semble-bench-zg021"
        copies.mkdir(exist_ok=True)
        if not (copies / name.parts[0]).exists():
            subprocess.run(["cp", "-a", "--reflink=auto", bench.REPOS_DIR / name.parts[0], copies], check=True)
        bench._run([OLD, "index", ".", "--embedding", "local/potion-code-16m-v2", "--mode", "direct"], copies / name, env=env)
        return copies / name

    def search(repo_path, query, top_k):
        out = bench._run([OLD, "query", query, "--limit", str(top_k), "--mode", "direct", "--refresh", "off"], tree_of(repo_path), env=env)
        found = [m for line in out.splitlines() if (m := hit.match(line.strip()))]
        return [{"path": m[1], "start_line": int(m[2]), "end_line": int(m[3])} for m in found]

    return search


def recorded(make):
    def adapter():
        search, log = make(), Path(sys.argv[sys.argv.index("--out") + 1]).with_suffix(".hits.jsonl").open("w")

        def wrapped(repo_path, query, top_k):
            hits = search(repo_path, query, top_k)
            row = {"repo": repo_path.relative_to(bench.REPOS_DIR).parts[0], "query": query,
                   "hits": [[h["path"], h["start_line"], h["end_line"]] for h in hits]}
            log.write(json.dumps(row) + "\n")
            return hits

        return wrapped

    return adapter


bench.ADAPTERS["zvec-grep-0.2.1"] = old_zvec
bench.ADAPTERS = {name: recorded(make) for name, make in bench.ADAPTERS.items()}
bench.main()
