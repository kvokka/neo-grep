"""One process per query on t3code: the two binaries, semble and zvec-grep in turns, and a build of each index. From experiments/bench,
under the shared lock: cost_others.py QUERIES [warm]. warm: with the indexes of the last run, no builds. The
queries are open ones."""
import os
import random
import shutil
import subprocess
import sys

import numpy as np

from common import EXP, OWN, t3, tasks
from others import tree_of

SEMBLE = EXP / "bench/.venv/bin/semble"
ZG = EXP / "_data/zg-install/node_modules/.bin/zg"
OUT = OWN / "cost-others"
WARM = sys.argv[2:] == ["warm"]
if not WARM:
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
env = {**os.environ, "NG_AUTO_INDEX": "0", "SEMBLE_CACHE_LOCATION": str(OUT / "semble"), "ZVEC_GREP_HOME": str(EXP / "_data/zg-home"),
       "ZVEC_GREP_MODEL_CACHE": str(EXP / "_data/zg-models"), "ZVEC_GREP_MODE": "direct"}
rng = random.Random(53)
queries = rng.sample([t[3] for t in tasks(trees=("t3code",)) if t[0] == "t3code"], int(sys.argv[1]))
ng = lambda name: (OWN / name, {**env, "NG_INDEX_DIR": str(OUT / name)}, t3.FAIR)  # noqa: E731
TOOLS = {
    "ng-main": (*ng("ng-main"), ["index"], lambda q: ["search", "-k", "10", "--", q]),
    "ng-4bit": (*ng("ng-4bit"), ["index"], lambda q: ["search", "-k", "10", "--", q]),
    "semble": (SEMBLE, env, t3.FAIR, ["search", "warm up", ".", "-k", "10"], lambda q: ["search", "-k", "10", "--", q, "."]),
    "zvec-grep": (ZG, env, tree_of(t3.FAIR), ["--index", ".", "--rebuild", "--color", "never"], lambda q: ["--limit", "10", "--color", "never", "--refresh", "off", "--", q]),
}


def run(tool, args):
    exe, e, cwd, *_ = TOOLS[tool]
    wall, cpu, rss, code = subprocess.run([OWN / "spawn", exe, *args], cwd=cwd, env=e, capture_output=True, text=True).stdout.split()
    assert code == "0", (tool, args[0], code)
    return float(wall), float(cpu), float(rss) / 1024


size = lambda path: int(subprocess.check_output(["du", "-sb", path], text=True).split()[0]) / 1e6  # noqa: E731
print("load", os.getloadavg())
for tool in () if WARM else TOOLS:
    wall, cpu, rss = run(tool, TOOLS[tool][3])
    where = {"semble": OUT / "semble", "zvec-grep": tree_of(t3.FAIR) / ".zvec-grep"}.get(tool, OUT / tool)
    print(f"build {tool}: wall {wall / 1000:.2f} s, CPU {cpu / 1000:.1f} s, peak RSS {rss:.0f} MB, index {size(where):.0f} MB", flush=True)
got = {tool: [] for tool in TOOLS}
for q in queries:
    for tool in rng.sample(list(TOOLS), len(TOOLS)):
        got[tool].append(run(tool, TOOLS[tool][4](q)))
for tool, rows in got.items():
    m = np.median(np.array(rows), axis=0)
    print(f"query {tool}, {len(rows)}: wall {m[0]:.1f} ms, CPU {m[1]:.1f} ms, peak RSS {m[2]:.0f} MB")
print("load", os.getloadavg())
