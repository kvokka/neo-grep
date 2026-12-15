"""The queries for the dump: _cache/031/ask (both benchmarks) and _cache/031/probeask (probes of 024, and the new kind `again`: a name that its
own file defines more than once, the answer is the first definition). From experiments/bench, HF_HUB_OFFLINE=1:
    flock ../_cache/heavy.lock mise x -- uv run --with snowballstemmer --with numpy python ../031-accuracy-ties/ask.py
Then, with dump.patch applied to src/:
    NG_RAW=1 ASK=ask DUMP=dump cargo test --release dump_candidates -- --ignored; the same with ASK=probeask DUMP=probe
"""
import json
import pickle
import random
import re
import sys
from collections import defaultdict
from multiprocessing import get_context
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / d) for d in ("024-one-recipe", "020-semble-gap", "017-consolidation", "bench")]
import bench  # noqa: E402
import t3  # noqa: E402
from probes import C20, CACHE, DEV, Lab, draw, loosen, t3dev  # noqa: E402, F401  the pickles name Lab

SPECS = bench.load_specs()
OUT = CACHE.parent / "031"


def go(a):
    name, n = a
    ix = pickle.load((C20 / "index" / f"{name}.pkl").open("rb"))
    rng = random.Random(name)
    out, where, again = draw(ix, n, rng), defaultdict(set), []
    for f, ds in enumerate(ix.defs):
        for d in ds:
            where[d[3]].add(f)
    for f, ds in enumerate(ix.defs):
        by = defaultdict(list)
        for d in ds:
            by[d[3]].append(d[2])
        again += [(nm, [{"path": ix.paths[f], "start_line": min(at), "end_line": min(at), "grade": 2}]) for nm, at in by.items()
                  if len(at) > 1 and len(nm) > 3 and len(where[nm]) == 1 and re.fullmatch(r"\w+", nm) and re.search("[A-Z_]", nm)]
    rng.shuffle(again)
    out["again"] = again[:n]
    if name == "t3code":  # not a held-out query
        held = " ".join(q["query"] for q in t3.load_queries() if not t3dev(q["id"])).lower()
        out = {k: [x for x in v if x[0].lower() not in held] for k, v in out.items()}
    out = defaultdict(list, out)
    loosen(out, random.Random(name))
    return name, [{"category": k, "query": q, "targets": ts} for k, v in out.items() for q, ts in v if q.strip()]


if __name__ == "__main__":
    for d in ("ask", "probeask"):
        (OUT / d).mkdir(parents=True, exist_ok=True)
    root, asked = {r: str(bench.repo_dir(s)) for r, s in SPECS.items()} | {"t3code": str(t3.FAIR)}, defaultdict(list)
    for t in bench.load_tasks(SPECS):
        asked[t["repo"]].append(t["query"])
    asked["t3code"] = [q["query"] for q in t3.load_queries()]
    for r, qs in asked.items():
        (OUT / "ask" / f"{r}.json").write_text(json.dumps({"root": root[r], "queries": qs}))
    with get_context("fork").Pool(4, maxtasksperchild=1) as p:
        for r, tasks in p.imap_unordered(go, [("t3code", 250)] + [(r, 12) for r in DEV]):
            (OUT / "probeask" / f"{r}.json").write_text(json.dumps({"root": root[r], "queries": [t["query"] for t in tasks], "tasks": tasks}))
