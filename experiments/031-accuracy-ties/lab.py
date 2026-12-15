"""The last step of `ng search` in Python on dumped candidates (dump.patch): recipe 024 by default, the variants of 031 as arguments.

    cd experiments/bench; NG_BIN=... mise x -- uv run --with numpy python ../031-accuracy-ties/lab.py same [024]
"""
import json
import re
import sys
from collections import defaultdict
from functools import cache
from pathlib import Path

import numpy as np

EXP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP / "bench"))
import bench  # noqa: E402
import t3  # noqa: E402

DUMP = EXP / "_cache/031/dump"
NAMES = "bm dens shimmer file_vec def_name lang is_test ex_func extra_frac depth_frac n_lines path_vec doc75".split()
WEIGHTS = np.array([1.24, 2.68, 3.43, 2.54, 2.65, 2.12, -3.88, 1.86, -0.91, -1.89, 4.08, 1.59, -4.16])
GAP = 3.0
RULES, CONTEXT = {"outer": True, "defines": 3, "named": 1}, 40  # recipe 031
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")
SPECS = bench.load_specs()
SPLIT = json.loads((EXP / "bench/splits.json").read_text())
T3SPLIT = json.loads((EXP / "bench/t3-splits.json").read_text())


@cache
def dump(repo, probe=False):
    """The features of the dump are before the gate."""
    d = json.loads((DUMP.with_name("probe" if probe else "dump") / f"{repo}.json").read_text())
    for q in d["queries"]:
        q["raw"] = {p: np.array(f) for p, (f, _) in q["files"].items()}
        q["files"] = {p: (gated(q["raw"][p], q["gate"]), s) for p, (_, s) in q["files"].items()}
    return d


def gated(raw, gate):
    return np.concatenate([raw[:8], raw[8:] * gate])


def tasks(half):
    """(repo, number of the query in its dump, task) of semble's benchmark."""
    n = defaultdict(int)
    for t in bench.load_tasks(SPECS):
        i, n[t["repo"]] = n[t["repo"]], n[t["repo"]] + 1
        if half == "all" or t["repo"] in SPLIT[half]:
            yield t["repo"], i, t


def t3tasks(half):
    for i, q in enumerate(t3.load_queries()):
        if half == "all" or q["id"] in T3SPLIT[half]:
            yield "t3code", i, q


def is_symbol(text):
    """rank.rs: a qualified name, or one identifier that is not a plain lowercase word."""
    plain = text.replace("::", ".").replace("->", ".").replace("\\", ".")
    return all(IDENTIFIER.match(x) for x in plain.split(".")) and bool(re.search(r"[._A-Z]", plain))


def stem_of(path):
    name = path.rsplit("/", 1)[-1]
    return name.rsplit(".", 1)[0] if "." in name[1:] else name


def rank(files, q, k=10, weights=WEIGHTS, gap=GAP, outer=False, defines=0, only_first=True, named=0):
    """[(path, chunk number, score)], best first, not cut to k. The defaults are Search::rank of recipe 024.
    outer: the first definition of a name in a file comes before the others. defines, named: what its chunk gains if the whole
    query is this symbol, and if the file is called like it too."""
    wanted, symbol = set(q["wanted"]), is_symbol(q["query"])
    items = [(p, float(np.dot(f, weights)), s) for p, (f, s) in q["files"].items()]
    names = {w.lower() for w in wanted}
    of = {p: [(n, line) for n, line, _ in files[p][2] if n in wanted] if wanted else [] for p, _, _ in items}
    if symbol and named:
        items = [(p, v + (named if of[p] and stem_of(p).lower() in names else 0), s) for p, v, s in items]
    if symbol and defines and only_first:
        items = [(p, v + (defines if of[p] else 0), s) for p, v, s in items]
    items.sort(key=lambda x: -x[1])
    out = []
    for order, (path, value, scores) in enumerate(items[:k]):
        chunks, best, seen = files[path][1], max(s for _, s in scores), set()
        share = {i: s / best for i, s in scores}
        raw = dict(share)
        for name, line in of[path]:
            step = 2 if outer and name not in seen else 1
            seen.add(name)
            for i, (a, b, _) in enumerate(chunks):
                if a <= line <= b:
                    share[i] = max(share.get(i, 0), step + raw.get(i, 0)) if outer else 1 + min(share.get(i, 0), 1)
        top = sorted(share, key=lambda i: (-share[i], i))
        for n, c in enumerate(top):
            less = gap * n + (defines if symbol and defines and only_first and of[path] and n else 0)
            more = defines if symbol and defines and not only_first and share[c] > 1 else 0
            out.append((value - less + more, order, n, path, c))
    out.sort(key=lambda x: (-x[0], x[1], x[2]))
    return [(p, c, v) for v, _, _, p, c in out]


def hits(files, ranked, k=10, context=0):
    """context: the n-th result grows by its smaller neighbours up to context / n lines. No line is shown twice."""
    shown = []
    for path, chunk, _ in ranked:
        chunks = files[path][1]
        taken = {i for p, a, b in shown if p == path for i in range(a, b + 1)}
        if chunk in taken:
            continue
        a = b = chunk
        while True:
            near = [(x, y) for i, x, y in ((a - 1, a - 1, b), (b + 1, a, b + 1)) if 0 <= i < len(chunks) and i not in taken]
            size = lambda r: chunks[r[1]][1] - chunks[r[0]][0] + 1  # noqa: B023, E731
            if not near or size(min(near, key=size)) > context // (len(shown) + 1):
                break
            a, b = min(near, key=size)
        shown.append((path, a, b))
        if len(shown) == k:
            break
    return [{"path": p, "start_line": files[p][1][a][0], "end_line": files[p][1][b][1]} for p, a, b in shown]


def interval(d, groups=None):
    d, rng = np.asarray(d, float), np.random.default_rng(0)
    if groups is None:
        draws = rng.choice(d, (10000, len(d))).mean(1)
        mean = d.mean()
    else:
        parts = [d[np.asarray(groups) == g] for g in dict.fromkeys(groups)]
        mean = np.mean([p.mean() for p in parts])
        means = np.array([rng.choice(p, (10000, len(p))).mean(1) for p in parts])
        draws = means[rng.integers(0, len(parts), (10000, len(parts))), rng.integers(0, 10000, (10000, len(parts)))].mean(1)
    return f"{mean:+.4f} [{np.percentile(draws, 2.5):+.3f}, {np.percentile(draws, 97.5):+.3f}]"


def same(name="031"):
    """The prototype against the binary, on every query of both benchmarks."""
    rules, context = ({}, 0) if name == "024" else (RULES, CONTEXT)
    place = lambda found: [(h["path"], h["start_line"], h["end_line"]) for h in found]  # noqa: E731
    ng, equal, total = bench._neo_grep(), 0, 0
    for repo in sorted(p.stem for p in DUMP.glob("*.json")):
        d = dump(repo)
        for q in d["queries"]:
            mine = hits(d["files"], rank(d["files"], q, **rules), context=context)
            total, equal = total + 1, equal + (place(mine) == place(ng(d["root"], q["query"], 10)))
    print(f"{name}: {equal} of {total} queries have the top 10 of the binary")


def golden(out):
    """The top 10 of the fixture of src/search/parity.rs: _cache/031/fixture is its dump."""
    d = json.loads((DUMP.with_name("fixture") / "fixture.json").read_text())
    found = {}
    for q in d["queries"]:
        q["files"] = {p: (gated(np.array(f), q["gate"]), s) for p, (f, s) in q["files"].items()}
        found[q["query"]] = [[h["path"], h["start_line"], h["end_line"]] for h in hits(d["files"], rank(d["files"], q, **RULES), context=CONTEXT)]
    Path(out).write_text("{\n" + ",\n".join(f"{json.dumps(k, ensure_ascii=False)}: {json.dumps(v)}" for k, v in found.items()) + "\n}\n")


if __name__ == "__main__":
    {"same": same, "golden": golden}[sys.argv[1]](*sys.argv[2:])
