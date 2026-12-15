"""Measure semble's cost on one directory: CLI build/warm query, API build/query, phase breakdown, RSS, index size.

Run with the bench venv (it has semble 0.9.1):
    cd experiments/bench && uv run ../001-semble/measure.py DIR --runs 5 --query "..." --query "..."
Prints one JSON object. Wall times in ms, RSS in MB, medians over --runs. ripgrep runs in the same loop as a
machine-independent reference.
"""

import argparse
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

API_SCRIPT = r"""
import json, os, sys, time, resource
t0 = time.perf_counter()
from semble import SembleIndex
from semble.cache import get_validated_cache
from semble.index.dense import load_model
from semble.index.sparse_index import load_sparse_model
from semble.types import ContentType
t_import = time.perf_counter()
load_model(); load_sparse_model()
t_model = time.perf_counter()
path, mode, queries = sys.argv[1], sys.argv[2], sys.argv[3:]
out = {"import_ms": (t_import - t0) * 1e3, "models_ms": (t_model - t_import) * 1e3}
if mode == "build":
    t = time.perf_counter(); idx = SembleIndex.from_path(path); out["build_ms"] = (time.perf_counter() - t) * 1e3
    out["chunks"] = len(idx.chunks); out["files"] = idx.stats.indexed_files
else:  # load a saved index the way the CLI does: validate (walk + stat every file), then load
    t = time.perf_counter(); cache = get_validated_cache(path, None, [ContentType.CODE])
    out["validate_ms"] = (time.perf_counter() - t) * 1e3
    t = time.perf_counter(); idx = SembleIndex.load_from_disk(cache); out["load_ms"] = (time.perf_counter() - t) * 1e3
lat = []
for q in queries * 3:
    t = time.perf_counter(); idx.search(q, top_k=10); lat.append((time.perf_counter() - t) * 1e3)
out["first_query_ms"] = lat[0]
out["query_p50_ms"] = sorted(lat[1:])[len(lat[1:]) // 2]
out["peak_rss_mb"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
print(json.dumps(out))
"""


def timed(cmd, env=None, cwd=None):
    """Run cmd under /usr/bin/time -v; return (wall_ms, max_rss_mb, stdout)."""
    t = time.perf_counter()  # /usr/bin/time's wall clock has 10 ms resolution, so time it here
    p = subprocess.run(["/usr/bin/time", "-v", *cmd], capture_output=True, text=True, env=env, cwd=cwd, timeout=3600)
    wall_ms = (time.perf_counter() - t) * 1000
    if p.returncode not in (0, 1):
        raise RuntimeError(f"{cmd[:3]} -> {p.returncode}: {p.stderr[-800:]}")
    rss = int(re.search(r"Maximum resident set size \(kbytes\): (\d+)", p.stderr).group(1))
    return wall_ms, rss / 1024, p.stdout


def med(xs):
    return round(statistics.median(xs), 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--query", action="append", required=True)
    a = ap.parse_args()
    d = str(Path(a.dir).resolve())
    semble = shutil.which("semble") or str(Path.home() / ".local/bin/semble")
    cache = Path(tempfile.mkdtemp(prefix="semble-cache-"))
    env = {**os.environ, "SEMBLE_CACHE_LOCATION": str(cache)}
    words = sorted({w for q in a.query for w in re.findall(r"\w{3,}", q)})
    rows = {k: [] for k in ("cli_build", "cli_warm", "cli_version", "rg", "api_build", "api_warm")}
    rss = {k: [] for k in rows}
    phases = {"build": [], "warm": []}
    for _ in range(a.runs):
        shutil.rmtree(cache, ignore_errors=True)
        cache.mkdir()
        q = a.query[0]
        for key, cmd in (
            ("cli_version", [semble, "--version"]),
            ("cli_build", [semble, "search", q, d, "-k", "10", "--max-snippet-lines", "0"]),
        ):
            w, r, _ = timed(cmd, env)
            rows[key].append(w)
            rss[key].append(r)
        for q in a.query:  # index is on disk now
            w, r, _ = timed([semble, "search", q, d, "-k", "10", "--max-snippet-lines", "0"], env)
            rows["cli_warm"].append(w)
            rss["cli_warm"].append(r)
            w, r, _ = timed(["rg", "-c", "-i", "-F", *sum((["-e", x] for x in re.findall(r"\w{3,}", q)), []), d])
            rows["rg"].append(w)
            rss["rg"].append(r)
        for mode in ("warm", "build"):  # warm uses the CLI's saved index; build uses an empty cache dir
            e = env if mode == "warm" else {**env, "SEMBLE_CACHE_LOCATION": tempfile.mkdtemp(prefix="semble-empty-")}
            w, r, out = timed([sys.executable, "-c", API_SCRIPT, d, mode, *a.query], e)
            rows[f"api_{mode}"].append(w)
            rss[f"api_{mode}"].append(r)
            phases[mode].append(json.loads(out.strip().splitlines()[-1]))
    size = sum(f.stat().st_size for f in cache.rglob("*") if f.is_file())
    res = {
        "dir": a.dir,
        "runs": a.runs,
        "wall_ms": {k: med(v) for k, v in rows.items()},
        "max_rss_mb": {k: med(v) for k, v in rss.items()},
        "api_phases_ms": {m: {k: med([p[k] for p in v]) for k in v[0]} for m, v in phases.items()},
        "index_bytes": size,
        "index_files": {str(f.relative_to(cache)): f.stat().st_size for f in cache.rglob("*") if f.is_file()},
    }
    print(json.dumps(res, indent=1))
    shutil.rmtree(cache, ignore_errors=True)


if __name__ == "__main__":
    main()
