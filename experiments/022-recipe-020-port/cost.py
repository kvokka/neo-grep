"""Cost of some variants of `ng search`, run in turns, since the machine is shared: wall, CPU and peak RSS.

    python3 cost.py DIR FILE LABEL=BINARY[@RECIPE]...

DIR is a copy: after the first queries one line is added to FILE. Queries: every fourth of t3code's, and the queries of at most
3 words, where the gate of 020 is open or nearly so.
"""
import json
import os
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

cwd, edited = sys.argv[1:3]
variants = dict(v.split("=", 1) for v in sys.argv[3:])
lines = (Path(__file__).parents[1] / "005-t3code-evalset" / "queries.jsonl").read_text().splitlines()
every = [json.loads(line)["query"] for line in lines]
short = [q for q in every if len(q.split()) <= 3]
dirs = {v: tempfile.mkdtemp(prefix="ng-cost-") for v in variants}


def run(v, *args):
    binary, _, recipe = variants[v].partition("@")
    env = {**os.environ, "NG_INDEX_DIR": dirs[v], "NG_AUTO_INDEX": "0", "NG_RECIPE": recipe}
    started = time.perf_counter()
    process = subprocess.Popen([binary, *args], cwd=cwd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    _, status, usage = os.wait4(process.pid, 0)
    assert status in (0, 256), (v, args)
    return (time.perf_counter() - started) * 1e3, (usage.ru_utime + usage.ru_stime) * 1e3, usage.ru_maxrss / 1024


def show(what, rounds, cold=False):
    rows = {v: [] for v in variants}
    for args in rounds:
        for v in variants:
            if cold:
                shutil.rmtree(dirs[v], ignore_errors=True)
            rows[v].append(run(v, *args))
    for v in variants:
        cells = [f"{min(x):.1f} / {statistics.median(x):.1f} / {statistics.quantiles(x, n=20)[-1]:.1f}" for x in zip(*rows[v])]
        print(f"| {what} | {v} | {' | '.join(cells)} |", flush=True)


ask = lambda queries: [("search", "--json", "--", q) for q in queries]  # noqa: E731
print("| min / median / p95 | variant | wall, ms | CPU, ms | RSS, MB |\n| --- | --- | ---: | ---: | ---: |")
show("cold index", [("index",)] * 5, cold=True)
show("warm up", ask(every[:8]))
show("query", ask(every[::4] * 2))
show(f"query, {len(short)} short ones", ask(short * 2))
with open(edited, "a") as f:
    f.write("\n")
show("query after an edit", ask(every[::4] * 2))
for v in variants:
    binary = variants[v].partition("@")[0]
    print(v, f"binary {os.path.getsize(binary) / 1e6:.1f} MB, index", {p.suffix: f"{p.stat().st_size / 1e6:.1f} MB" for p in Path(dirs[v]).iterdir()}, f"load {os.getloadavg()[0]:.1f}")
    shutil.rmtree(dirs[v])
