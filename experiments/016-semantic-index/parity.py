"""Compares the output of `ng search --json -k 10` from the index on disk with the in-memory pipeline, byte by byte.

    cd experiments/bench; NG_BIN=... BENCH_REPOS=... mise x -- uv run ../016-semantic-index/parity.py [bench|t3]

Builds the index of every directory first, in NG_INDEX_DIR. `bench`: 1251 queries in 63 repos. `t3`: 240 queries in
t3code without `.repos/`."""

import json
import os
import subprocess
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench"))
import bench  # noqa: E402
import t3  # noqa: E402

NG = os.environ.get("NG_BIN", "ng")
ENV = {"NG_INDEX_DIR": tempfile.mkdtemp(prefix="ng-parity-"), **os.environ, "NG_AUTO_INDEX": "0"}


def search(root, query, **env):
    command = [NG, "search", "--json", "-k", "10", "--", query]
    run = subprocess.run(command, cwd=root, env=ENV | env, capture_output=True, text=True)
    if run.returncode > 1 or run.stderr:
        raise RuntimeError(f"{root}: {query}: {run.stderr}")
    return run.stdout


if sys.argv[1:] == ["t3"]:
    fair = bench.REPOS_DIR.parent / "t3code-fair"
    queries = {fair: [q["query"] for q in t3.load_queries()]}
else:
    specs, queries = bench.load_specs(), defaultdict(list)
    for task in bench.load_tasks(specs):
        queries[bench.repo_dir(specs[task["repo"]])].append(task["query"])

total = exact = same_chunks = same_top = 0
for root, texts in queries.items():
    subprocess.run([NG, "index", "."], cwd=root, env=ENV, check=True, capture_output=True)
    for text in texts:
        stored, memory = search(root, text), search(root, text, NG_NO_INDEX="1")
        chunks = [[tuple(json.loads(line).values())[:3] for line in out.splitlines()] for out in (stored, memory)]
        total += 1
        exact += stored == memory
        same_chunks += chunks[0] == chunks[1]
        same_top += chunks[0][:1] == chunks[1][:1]
        if stored != memory:
            moved = len(set(chunks[0]) - set(chunks[1]))
            print(f"{root.name}: {text!r}: {moved} of 10 chunks differ", flush=True)
print(f"{total} queries: {exact} with equal output, {same_chunks} with the same chunks in order, {same_top} with the same first")
