"""Variants, runs and scores of 051. From experiments/bench:
    P="mise x -- uv run --with numpy python ../051-agent-names"
    $P/lab.py open              the variants of the plan on the open sets, tables
    $P/tune.py                  the settings of the list
Hits are kept in _cache/051/hits by tool, variant and set. NG_MAIN: the binary of main, NG_PROTO: with names.patch.
"""
import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
sys.path[:0] = [str(EXP / "bench"), str(HERE)]
import bench  # noqa: E402
import t3  # noqa: E402

CACHE = EXP / "_cache/051"
MAIN, PROTO = os.environ.get("NG_MAIN", str(EXP / "_cache/ng-main")), os.environ.get("NG_PROTO", str(EXP / "_cache/ng-proto"))
BIG, CLOSED = ("t3code", "juju", "otp", "gravitino", "velox"), ("iggy", "galaxy", "orchard", "flow")
IDENTIFIER = re.compile(r"[a-z0-9][A-Z]|\w_\w|\w(\.|::|->|#)[A-Za-z]\w|\w\(\)")


@cache
def tasks(name):
    """[{id, set, repo, class, query, targets, root}]"""
    specs, out = bench.load_specs(), []
    if name == "semble":
        split, n = json.loads((EXP / "bench/splits.json").read_text())["dev"], defaultdict(int)
        for t in bench.load_tasks(specs):
            i, n[t["repo"]] = n[t["repo"]], n[t["repo"]] + 1
            if t["repo"] in split:
                out.append({"id": f"{t['repo']}-{i}", "set": name, "repo": t["repo"], "class": t["category"], "query": t["query"],
                            "targets": t["targets"], "root": bench.repo_dir(specs[t["repo"]])})
        return out
    dev = json.loads((EXP / "bench/t3-splits.json").read_text())["dev"]
    root, _, path = t3.scope_of("fair" if name == "t3code" else name)
    return [{"id": q["id"], "set": name, "repo": name, "class": q["class"], "query": q["query"], "targets": q["relevant"], "root": root}
            for q in t3.load_queries(path) if name != "t3code" or q["id"] in dev]


@cache
def answers(kind, name, tag="opus"):
    path = HERE / f"names/{kind}-{tag}-{name}.jsonl"
    packed = path.with_name(path.name + ".gz")  # the held-out sets, so that no search or editor shows them
    text = path.read_text() if path.exists() else gzip.decompress(packed.read_bytes()).decode() if packed.exists() else ""
    return {a["id"]: a["answer"] for a in map(json.loads, text.splitlines())}


def is_named(question):
    """Whether a tool description could tell the caller to leave the names out."""
    return " " not in question.strip() or bool(IDENTIFIER.search(question))


def swapped(t):
    """The names of the next query of the same set and class."""
    same = [x["id"] for x in tasks(t["set"]) if x["class"] == t["class"]]
    return same[(same.index(t["id"]) + 1) % len(same)]


def ask_with(variant, t):
    """(question, names) as a tool gets them."""
    q, (kind, _, tag) = t["query"], variant.partition(":")
    tag = tag or "opus"
    if kind == "base":
        return q, None
    if kind == "para":
        return f"{q} {answers('para', t['set'], tag)[t['id']]}", None
    names = answers("names", t["set"], tag)[swapped(t) if "swap" in kind else t["id"]]
    if kind.startswith("list"):
        return q, names
    if kind == "only":
        return " ".join(names.split("\n")), None
    return (q if kind == "guarded" and is_named(q) else " ".join([q, *names.split("\n")])), None


def ng(exe, knobs, root, query, names, k=10):
    env = {**os.environ, "NG_INDEX_DIR": str(CACHE / "index"), "NG_AUTO_INDEX": "0", "NG_CANDIDATES": "1", **knobs}
    more = ["--names", names] if names else []
    p = subprocess.run([exe, "search", "--json", "-k", str(k), *more, "--", query], cwd=root, env=env, capture_output=True, text=True)
    assert p.returncode in (0, 1), p.stderr[:300]
    seen = next((json.loads(x) for x in p.stderr.splitlines() if x.startswith("[")), None)
    return [json.loads(x) for x in p.stdout.splitlines() if x.strip()], seen


def hits(variant, name, exe=None, knobs=None, jobs=5):
    """[(hits, candidates)] of every task of the set."""
    exe, knobs = exe or PROTO, knobs or {}
    asked = [ask_with(variant, t) for t in tasks(name)]
    mark = hashlib.sha256(json.dumps([hashlib.sha256(Path(exe).read_bytes()).hexdigest(), sorted(knobs.items()), asked]).encode()).hexdigest()[:16]
    path = CACHE / f"hits/ng-{variant.replace(':', '-')}-{name}-{mark}.json"
    if not path.exists():
        for root in dict.fromkeys(t["root"] for t in tasks(name)):
            subprocess.run([exe, "index"], cwd=root, env={**os.environ, "NG_INDEX_DIR": str(CACHE / "index")}, check=True, capture_output=True)
        with ThreadPoolExecutor(jobs) as pool:
            found = list(pool.map(lambda x: ng(exe, knobs, x[0]["root"], *x[1]), zip(tasks(name), asked)))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(found))
    return json.loads(path.read_text())


COLUMNS = ("file", "span", "r100L", "top10", "pool", "lines5")


def measure(t, found):
    """file, span, r100L, a grade-2 file in the top 10, among the candidates, lines in the top 5"""
    hits, seen = found
    if t["set"] == "semble":
        s = bench.score_query(hits, t["targets"])
        return s[0], np.nan, np.nan, float(s[1] > 0), np.nan, sum(h["end_line"] - h["start_line"] + 1 for h in hits[:5])
    s, best = t3.score(hits, t["targets"]), {x["path"] for x in t["targets"] if x["grade"] == 2}
    pool = np.nan if seen is None else float(bool(best & set(seen)))
    return s["file"]["ndcg10"], s["span"]["ndcg10"], s["span"]["r100L"], float(bool(best & {h["path"] for h in hits})), pool, s["lines5"]


def table(variant, sets, **how):
    return np.array([measure(t, h) for s in sets for t, h in zip(tasks(s), hits(variant, s, **how))])


def interval(d, groups=None, draws=200_000):
    """95% of the paired bootstrap of the mean. `groups`: repositories are drawn, and their means count."""
    if groups is not None:
        d = np.array([np.mean([x for x, g in zip(d, groups) if g == r]) for r in dict.fromkeys(groups)])
    rng = np.random.default_rng(0)
    means = np.concatenate([d[rng.integers(0, len(d), (10_000, len(d)))].mean(1) for _ in range(draws // 10_000)])
    return d.mean(), *np.percentile(means, (2.5, 97.5))


def show(d, groups=None):
    if np.isnan(d).all():
        return ""
    mean, low, high = interval(d, groups)
    return f"{mean:+.3f} [{low:+.3f}, {high:+.3f}]" + ("*" if low > 0 or high < 0 else "")


def rows_of(sets):
    ts = [t for s in sets for t in tasks(s)]
    return {k: np.array([t[k] for t in ts]) for k in ("id", "set", "repo", "class", "query")}


def compare(title, a, b, sets, detail=True):
    """a, b: tables. One line per class and set."""
    r = rows_of(sets)
    big = r["set"] != "semble"
    print(f"\n### {title}\n\n| queries | n | file | difference | span | difference | better / worse file, span | r100L | in top 10 | candidates | lines in the top 5 |\n" + "| --- " * 11 + "|")

    def row(name, m):
        if not m.any():
            return
        x, y, d = a[m], b[m], (b - a)[m]
        groups = list(r["repo"][m]) if not big[m].any() else None
        count = lambda i: f"{(d[:, i] > 1e-9).sum()}/{(d[:, i] < -1e-9).sum()}"  # noqa: E731
        cell = lambda i: "" if np.isnan(y[:, i]).all() else f"{x[:, i].mean():.3f} -> {y[:, i].mean():.3f}"  # noqa: E731
        print(f"| {name} | {m.sum()} | {cell(0)} | {show(d[:, 0], groups)} | {cell(1)} | {show(d[:, 1])} | {count(0)}, {count(1)} | {show(d[:, 2])} | {cell(3)} | {cell(4)} | {x[:, 5].mean():.0f} -> {y[:, 5].mean():.0f} |")

    if big.any():
        row("all of the large sets", big)
        for c in ("nl-code", "nl-ident", "config-error", "docs", "cross-lang-misc", "symbol"):
            row(c, big & (r["class"] == c))
        if detail:
            for s in dict.fromkeys(r["set"][big]):
                row(f"{s}, all", r["set"] == s)
                row(f"{s}, nl-code", (r["set"] == s) & (r["class"] == "nl-code"))
    if not big.all():
        row("semble dev", ~big)
        for c in ("semantic", "architecture", "symbol"):
            row(f"semble dev, {c}", ~big & (r["class"] == c))


if __name__ == "__main__":
    sets = (*BIG, "semble")
    base = table("base", BIG), table("base", ("semble",))
    compare("2 `para` against 1 `base`", base[0], table("para", BIG), BIG)
    whole = np.concatenate(base)
    for title, variant in (("3 `line`", "line"), ("3g `guarded`", "guarded")):
        compare(f"{title} against 1 `base`", whole, table(variant, sets), sets)
    compare("the names alone against 1 `base`", base[0], table("only", BIG), BIG, False)
    compare("3 with the names of another query against 1 `base`", base[0], table("line-swap", BIG), BIG, False)
