"""Binaries on the tuning data: semble's dev half, the dev half of t3code, juju, otp, gravitino, velox. From experiments/bench:
    $P/compare.py BEFORE AFTER [SETS] [-v]     SETS: e.g. velox,semble. -v: the queries that move. The hits of every binary are kept in _cache/043/hits
"""
import hashlib
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "037-tune-otp-juju"))
import lab  # noqa: E402
from lab import bench, interval, l31, measure, t3  # noqa: E402

OWN = lab.EXP / "_cache/043"
BIG = ("t3code", "juju", "otp", "gravitino", "velox")


def tasks(sets=("semble", *BIG)):
    """(set, repository, class, query, targets, id, directory)"""
    specs = {s["name"]: s for s in json.loads((lab.EXP / "bench/data/repos.json").read_text())}
    if "semble" in sets:
        for repo, i, t in l31.tasks("dev"):
            yield "semble", repo, t["category"], t["query"], t["targets"], f"{repo}-{i}", bench.REPOS_DIR / repo / (specs[repo].get("benchmark_root") or ".")
    dev = set(l31.T3SPLIT["dev"])
    for s in BIG:
        if s in sets:
            root, _, path = t3.scope_of("fair" if s == "t3code" else s)
            for q in t3.load_queries(path):
                if s != "t3code" or q["id"] in dev:
                    yield s, s, q["class"], q["query"], q["relevant"], q["id"], root


def ask(exe, root, query, k=10):
    env = {**os.environ, "NG_INDEX_DIR": str(OWN / f"idx/{Path(exe).name}"), "NG_AUTO_INDEX": "0"}
    out = subprocess.run([exe, "search", "--json", "-k", str(k), "--", query], cwd=root, env=env, capture_output=True, text=True, check=True).stdout
    return [json.loads(x) for x in out.splitlines() if x.strip()]


def hits(exe, sets):
    """Per set, the hits of every query, kept by the contents of the binary."""
    exe = str(Path(exe).resolve())
    mark, out = hashlib.sha256(Path(exe).read_bytes()).hexdigest()[:12], {}
    for s in sets:
        path = OWN / f"hits/{mark}-{s}.json"
        if not path.exists():
            asked = list(tasks((s,)))
            env = {**os.environ, "NG_INDEX_DIR": str(OWN / f"idx/{Path(exe).name}")}
            for root in dict.fromkeys(t[6] for t in asked):
                subprocess.run([exe, "index"], cwd=root, env=env, check=True, capture_output=True)
            with ThreadPoolExecutor(4) as pool:
                found = list(pool.map(lambda t: ask(exe, t[6], t[3]), asked))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(found))
        out[s] = json.loads(path.read_text())
    return out


def star(text):
    low, high = (float(x) for x in text.split("[")[1].rstrip("]").split(","))
    return "*" if low > 0 or high < 0 else ""


def report(a, b, asked):
    """a, b: rows of `measure` for the tasks `asked`. Sets, then classes that move."""
    sets, cls, repo = (np.array([t[n] for t in asked]) for n in (0, 2, 1))
    big = sets != "semble"

    def row(name, m, groups=None):
        d = (b - a)[m]
        if len(d) == 0 or np.abs(d).max() < 1e-9:
            return
        f, s = (interval(d[:, i], groups) for i in (0, 1))
        span = "" if groups is not None or not big[m].any() else f" span {a[m][:, 1].mean():.3f}->{b[m][:, 1].mean():.3f} {s}{star(s)} {(d[:, 1] > 1e-9).sum()}/{(d[:, 1] < -1e-9).sum()} r100L {d[:, 2].mean():+.3f} cov5 {d[:, 4].mean():+.3f}"
        print(f"{name:27}{m.sum():4} file {a[m][:, 0].mean():.3f}->{b[m][:, 0].mean():.3f} {f}{star(f)} {(d[:, 0] > 1e-9).sum()}/{(d[:, 0] < -1e-9).sum()}{span} lines {a[m][:, 3].mean():.0f}->{b[m][:, 3].mean():.0f}")

    for s in ("semble", *BIG):
        row(s, sets == s, list(repo[sets == s]) if s == "semble" else None)
    row("the five large", big)
    row("gravitino + velox", np.isin(sets, ("gravitino", "velox")))
    for c in sorted(set(cls)):
        row(f"  {c}", cls == c)
    for s in ("semble", *BIG):
        for c in sorted(set(cls[sets == s])):
            row(f"    {s} {c}", (sets == s) & (cls == c))


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "-v"]
    which = args[2].split(",") if len(args) > 2 else ("semble", *BIG)
    asked = [t for s in which for t in tasks((s,))]
    rows = []
    for exe in args[:2]:
        found = hits(exe, which)
        rows.append(np.array([measure(t[0], h, t[4]) for t, h in zip(asked, [h for s in which for h in found[s]])]))
    report(*rows, asked)
    if "-v" in sys.argv:
        for t, x, y in zip(asked, *rows):
            if abs(y[0] - x[0]) > 1e-9 or abs(y[1] - x[1]) > 1e-9:
                print(f"{t[5]:28} {y[0] - x[0]:+.2f}/{y[1] - x[1]:+.2f} {t[3][:100]}")
