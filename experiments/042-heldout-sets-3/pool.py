"""Blind pool of 042: that of 036 (the top 5 of every system, labeled places included) on `orchard` and `flow`, with the files of the judges outside of the project as in 041.

    P="mise x -- uv run --project ../bench python"     # from this directory
    $P pool.py build       # /tmp/judge-042/<part>.md (all that a judge gets), pooled_<set>.jsonl (no sources yet), pool.sha256, _cache/042/sources.json (not shown)
    $P pool.py again       # after verdicts/: the sample of the second judge, /tmp/judge-042/<set>-again-<k>.md
    $P pool.py join        # verdicts/ and verdicts-again/ -> <set>/queries-fair.jsonl (`by: pool-042`), pooled_<set>.jsonl with sources and grades, statistics
    $P pool.py selftest
The brief (036/judge.md), the form of a verdict and the rules of `join` are those of 036. The second judge reads, per set, 24 queries with a new label and 12 others, drawn at random.
"""

import hashlib
import importlib.util
import json
import random
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("pool041", HERE.parent / "041-blind-judging-2/pool.py")
p41 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p41)
p36 = p41.p36
from pool import queries  # noqa: E402  (025, which 036 puts on the path)
from repos import HELDOUT, REPOS, braces, units  # noqa: E402

CACHE, OUT = HERE.parent / "_cache" / "042", Path("/tmp/judge-042")
p36.HERE, p36.CACHE, p36.SETS, p36.SEED, p36.PARTS = HERE, CACHE, ("orchard", "flow"), 42, 26
AGAIN, HOT, COLD = 4, 24, 12  # per set: files of the second judge, queries with a new label, others
whole036, classify036, verdicts036 = p36.whole, p36.classify, p36.verdicts


def whole(repo, path, s, e):
    """The smallest definition (C#, PHP), section or block around a result; 036 knew no C# and no PHP, 041 added the block for every other file."""
    if not braces(repo, path):
        return p41.whole(repo, path, s, e) if not path.endswith((".rst", ".md", ".mdx", ".py", ".rs")) else whole036(repo, path, s, e)
    fit = [(u[2], u[4]) for u in units(repo, path) if min(e, u[4]) - max(s, u[2]) + 1 > 0.6 * (e - s + 1) and u[4] - u[2] < p36.LONG]
    a, b = min(fit, key=lambda b: b[1] - b[0], default=(s, e))
    return min(a, s), max(b, e)


def classify(c, v, first):
    grade, label = classify036(c, v, first)
    return grade, label and {**label, "by": "pool-042"}


def sample(rows, new):
    """{part of the second judge: its queries}: some of those in `new` and some of the others, at random."""
    out = {}
    for repo in p36.SETS:
        ids = list(dict.fromkeys(c["id"] for c in rows if c["part"].startswith(repo)))
        hot, rest = [i for i in ids if i in new], [i for i in ids if i not in new]
        rng = random.Random(f"{p36.SEED}-{repo}-again")
        rng.shuffle(hot)
        rng.shuffle(rest)
        mine = hot[:HOT] + rest[:COLD]
        rng.shuffle(mine)
        out |= {f"{repo}-again-{k + 1}": mine[k::AGAIN] for k in range(AGAIN)}
    return out


def verdicts(rows, where="verdicts"):
    if where == "verdicts-again":
        place = {i: part for part, ids in sample(rows, {c["id"] for c in rows if c.get("new")}).items() for i in ids}
        rows = [{**c, "part": place[c["id"]]} for c in rows if c["id"] in place]
    return verdicts036(rows, where)


p36.whole, p36.classify, p36.verdicts = whole, classify, verdicts


def build():
    p36.build()
    (OUT / "repo").mkdir(parents=True, exist_ok=True)
    rows = json.loads((CACHE / "sources.json").read_text())
    for repo in p36.SETS:
        link = OUT / "repo" / repo
        if not link.exists():
            link.symlink_to((HELDOUT / REPOS[repo]["dir"]).resolve())
        (HERE / f"pooled_{repo}.jsonl").write_text("".join(json.dumps({k: c[k] for k in ("n", "part", "id", "path", "start_line", "end_line")}) + "\n" for c in rows if c["part"].startswith(repo)))
    for f in sorted((CACHE / "judge").glob("*.md")):
        (OUT / f.name).write_text(f"repository: {OUT / 'repo' / f.name.split('-')[0]}\n" + f.read_text().split("\n", 1)[1])
    (HERE / "pool.sha256").write_text("".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in (*sorted(OUT.glob("*-??.md")), CACHE / "sources.json")))


def again():
    rows = json.loads((CACHE / "sources.json").read_text())
    given, first = verdicts(rows), {q["id"]: q for repo in p36.SETS for q in queries(repo)}
    new = {c["id"] for c in rows if classify(c, given[c["n"]], first[c["id"]]["relevant"])[1]}
    p41.OUT = OUT
    for part, ids in sample(rows, new).items():
        p41.write(part, [(first[i], [c for c in rows if c["id"] == i]) for i in ids])
        print(part, len(ids), "queries", sum(c["id"] in ids for c in rows), "candidates", sum(i in new for i in ids), "with a new label")


def selftest():
    p36.selftest()
    assert classify({"path": "a", "start_line": 1, "end_line": 9}, {"grade": 1, "label": [1, 9]}, [])[1]["by"] == "pool-042"
    rows = [{"id": f"{r}-{i}", "part": f"{r}-01"} for r in p36.SETS for i in range(40)]
    drawn = [i for ids in sample(rows, {"orchard-1", "flow-2", "flow-3"}).values() for i in ids]
    assert {"orchard-1", "flow-2", "flow-3"} < set(drawn) and Counter(i.split("-")[0] for i in drawn) == {"orchard": 13, "flow": 14}


if __name__ == "__main__":
    {"build": build, "again": again, "join": p36.join, "selftest": selftest}[sys.argv[1]]()
