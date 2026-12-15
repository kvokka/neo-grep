"""Blind pool of 036: the top 5 of every system, labeled places included, so that the judge also judges the first labels without knowing it.

    P="mise x -- uv run --project ../bench python"     # from this directory
    $P pool.py build       # _cache/036/judge/<part>.md (all that a judge gets) and _cache/036/sources.json (not shown)
    $P pool.py join        # verdicts/<part>.txt -> <set>/queries-fair.jsonl, pooled_<set>.jsonl, statistics
    $P pool.py selftest
A verdict is a line `<candidate> <grade 0|1|2> [first-last]  # why`, one for every candidate.
034 cut a new candidate where an earlier label began, which left half an answer in view. Here a candidate is always the whole definition or section. Only an
answer that touches no first label becomes a new label.
"""

import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / d) for d in ("025-fair-labels", "021-heldout-sets", "bench")]
import t3  # noqa: E402
from jev import MAX_LINES, window  # noqa: E402
from pool import queries, ranges, touch  # noqa: E402  (025; this file is run as a script, so the name is free)
from repos import HELDOUT, REPOS, block_end, files, lines, rst_heads, set_dir, units  # noqa: E402

CACHE, SETS = HERE.parent / "_cache" / "036", ("gravitino", "velox")
TOOLS = ("neo-grep", "semble", "semble-all", "zvec-grep", "zvec-grep-short")
DEPTH, SEED, PARTS, LONG = 5, 36, 18, 200


def whole(repo, path, s, e):
    """The smallest definition or section that holds most of the lines s-e, so that neither the tool nor a label shows in the cut."""
    if path.endswith((".rst", ".md", ".mdx")):
        ls = lines(repo, path)
        starts = [i for i, _ in rst_heads(ls)] if path.endswith(".rst") else [i for i, t in enumerate(ls, 1) if re.match(r"#+ ", t)]
        blocks = [(i, block_end(repo, path, i)) for i in starts]
    elif path.endswith((".java", ".cpp", ".h", ".cu", ".cuh", ".py", ".rs")):
        blocks = [(u[2], u[4]) for u in units(repo, path)]
    else:
        return s, e
    fit = [b for b in blocks if min(e, b[1]) - max(s, b[0]) + 1 > 0.6 * (e - s + 1) and b[1] - b[0] < LONG]
    if not fit:
        return s, e
    a, b = min(fit, key=lambda b: b[1] - b[0])
    return min(a, s), max(b, e)  # 025 could lose the edge of a result here


def merge(groups, new, found):
    for g in [g for g in groups if touch(g, new)]:
        groups.remove(g)
        new, found = (new[0], min(g[1], new[1]), max(g[2], new[2])), found | g[3]
    groups.append((*new, found))


def load_runs(repo):
    return {t: {q["id"]: q["hits"] for q in json.loads((HERE / f"results/{t}-{repo}.json").read_text())["queries"]} for t in TOOLS}


def build():
    out = CACHE / "judge"
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for repo in SETS:
        runs, exists, asked = load_runs(repo), set(files(repo)), []
        for q in queries(repo):
            groups = []
            for tool in TOOLS:
                for rank, h in enumerate(runs[tool][q["id"]][:DEPTH], 1):
                    if h["path"] not in exists:
                        continue
                    for s, e in ranges(repo, q["query"], h, None):  # an entity too long to read: its best window; its printed lines come as a result of their own
                        merge(groups, (h["path"], *whole(repo, h["path"], s, e)), {(tool, rank)})
            random.Random(f"{SEED}-{q['id']}").shuffle(groups)
            asked.append((q, groups))
        random.Random(f"{SEED}-{repo}").shuffle(asked)
        for part in range(PARTS):
            text = []
            for q, groups in asked[part::PARTS]:
                text.append(f"\n\n# QUERY: {q['query']}\n")
                for path, s, e, found in groups:
                    rows.append({"n": len(rows) + 1, "part": f"{repo}-{part + 1:02}", "id": q["id"], "path": path, "start_line": s, "end_line": e, "sources": sorted(found)})
                    a, b = window(repo, q["query"], path, s, e) if e - s >= MAX_LINES * 2 else (s, e)
                    text.append(f"\n## [{len(rows)}] {path}:{s}-{e}{' (excerpt)' * ((a, b) != (s, e))}\n"
                                + "\n".join(f"{k}: {t[:200]}" for k, t in enumerate(lines(repo, path)[a - 1:b], a) if t.strip()))
            (out / f"{repo}-{part + 1:02}.md").write_text(f"repository: {(HELDOUT / REPOS[repo]['dir']).resolve()}\n" + "\n".join(text) + "\n")
    (CACHE / "sources.json").write_text(json.dumps(rows))
    print(len(rows), "candidates", Counter(c["part"][:-3] for c in rows), "| per system", Counter(t for c in rows for t in {t for t, _ in c["sources"]}))


def verdicts(rows, where="verdicts"):
    """{candidate: {grade, label, why}} of the parts that have a file; every candidate of a part needs its line."""
    out = {}
    for f in sorted((HERE / where).glob("*.txt")):
        mine = {c["n"]: c for c in rows if c["part"] == f.stem}
        for t in f.read_text().splitlines():
            row, _, why = t.partition("#")
            if not row.strip():
                continue
            n, grade, *place = row.split()
            c = mine[int(n)]
            s, e = map(int, place[0].strip("[]").split("-")) if place else (c["start_line"], c["end_line"])
            assert int(n) not in out and grade in "012" and c["start_line"] <= s <= e <= c["end_line"], (f.stem, t)
            out[int(n)] = {"grade": int(grade), "label": [s, e], "why": why.strip()}
        assert not mine.keys() - out.keys(), (f.stem, sorted(mine.keys() - out.keys()))
    return out


def classify(c, v, first):
    """The first grade of the place a candidate answers with (None: no first label there), and the new label it brings, if any.

    'first' is the first grade of the best label inside the whole candidate. The label is new only if the accepted lines touch no first label."""
    inside = [r for r in first if touch(span(r), span(c))]
    answer = (c["path"], *v["label"])
    new = bool(v["grade"]) and not any(touch(span(r), answer) for r in first)
    return max((r["grade"] for r in inside), default=None), ({"path": c["path"], "start_line": answer[1], "end_line": answer[2], "grade": v["grade"], "by": "pool-036"} if new else None)


def span(x):
    return x["path"], x["start_line"], x["end_line"]


def agreement(pairs):
    """(share accepted or not the same, kappa, share of the same grade) of [(grade, grade)]"""
    a, b, n = [bool(x) for x, _ in pairs], [bool(y) for _, y in pairs], len(pairs)
    same, chance = sum(x == y for x, y in zip(a, b)) / n, (sum(a) * sum(b) + (n - sum(a)) * (n - sum(b))) / n**2
    return same, (same - chance) / (1 - chance), sum(x == y for x, y in pairs) / n


def join():
    rows = json.loads((CACHE / "sources.json").read_text())
    given = verdicts(rows)
    assert len(given) == len(rows)
    first = {q["id"]: q["relevant"] for repo in SETS for q in queries(repo)}
    added = {}
    for c in rows:
        v = given[c["n"]]
        c.update(v)
        c["first"], label = classify(c, v, first[c["id"]])
        c["new"] = label is not None
        if label and label not in added.setdefault(c["id"], []):
            added[c["id"]].append(label)
    for repo in SETS:
        qs = queries(repo)
        for q in qs:
            q["relevant"] += added.get(q["id"], [])
        (set_dir(repo) / "queries-fair.jsonl").write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in qs))
        (HERE / f"pooled_{repo}.jsonl").write_text("".join(json.dumps({k: v for k, v in c.items() if k != "why" and (k != "label" or c["grade"])}) + "\n" for c in rows if c["part"].startswith(repo)))  # the reasons are in verdicts/
        for t in TOOLS:  # the stored scores with all labels
            f = HERE / f"results/{t}-{repo}.json"
            run = json.loads(f.read_text())
            for x, q in zip(run["queries"], qs, strict=True):
                x.update(t3.score(x["hits"], q["relevant"]))
            run["summary"] = t3.summarize(run["queries"])
            f.write_text(json.dumps(run, indent=1) + "\n")
    print("| set | candidates | hold a first label | others | new labels | grade 2 | queries with a new label |\n| --- |" + " ---: |" * 6)
    for repo in (*SETS, ""):
        mine = [c for c in rows if c["part"].startswith(repo)]
        new = [c for c in mine if c["new"]]
        print(f"| {repo or 'both'} | {len(mine)} | {sum(c['first'] is not None for c in mine)} | {sum(c['first'] is None for c in mine)} | {len(new)} | {sum(c['grade'] == 2 for c in new)} | {len({c['id'] for c in new})} |")
    print("\n| set | system | candidates | hold a first label | new, grade 2 | new, grade 1 | only it |\n| --- | --- |" + " ---: |" * 5)
    for repo in SETS:
        for t in TOOLS:
            mine = [(c, {x for x, _ in c["sources"]}) for c in rows if c["part"].startswith(repo)]
            mine = [(c, s) for c, s in mine if t in s]
            family = lambda s: {x.split("-")[0] for x in s}  # noqa: E731  semble with and without documents, zvec-grep whole and printed
            print(f"| {repo} | {t} | {len(mine)} | {sum(c['first'] is not None for c, _ in mine)} | {sum(c['new'] and c['grade'] == 2 for c, _ in mine)} | "
                  f"{sum(c['new'] and c['grade'] == 1 for c, _ in mine)} | {sum(c['new'] and family(s) == family({t}) for c, s in mine)} |")
    print("\n| first label in the candidate | now 0 | now 1 | now 2 |\n| --- |" + " ---: |" * 3)
    for g in (None, 1, 2):
        print(f"| {g or 'none'} | " + " | ".join(str(sum(c["first"] == g and c["grade"] == now for c in rows)) for now in (0, 1, 2)) + " |")
    print("\n| accepted or not, first labels against the judge | the same | kappa | same grade |\n| --- |" + " ---: |" * 3)
    for what, mine in [("all", rows), *((r, [c for c in rows if c["part"].startswith(r)]) for r in SETS), *((t, [c for c in rows if t in {x for x, _ in c["sources"]}]) for t in TOOLS)]:
        same, kappa, grade = agreement([(c["first"] or 0, c["grade"]) for c in mine])
        print(f"| {what}, {len(mine)} | {same:.1%} | {kappa:.2f} | {grade:.1%} |")
    again = verdicts(rows, "verdicts-again")
    if again:
        pairs = [(given[n]["grade"], v["grade"]) for n, v in again.items()]
        same, kappa, grade = agreement(pairs)
        print(f"\nA second judge for {len(pairs)} candidates: accepted or not the same {same:.1%}, kappa {kappa:.2f}, same grade {grade:.1%}; {Counter(pairs)}")


def selftest():
    first = [{"path": "a", "start_line": 10, "end_line": 10, "grade": 2}]
    c = {"path": "a", "start_line": 1, "end_line": 20}
    assert classify(c, {"grade": 2, "label": [1, 20]}, first) == (2, None)  # the whole definition around a label is not new
    assert classify(c, {"grade": 1, "label": [1, 9]}, first)[1]["end_line"] == 9  # an answer beside the label is
    assert classify(c, {"grade": 0, "label": [1, 20]}, first) == (2, None) and classify({**c, "path": "b"}, {"grade": 2, "label": [3, 4]}, first)[0] is None
    assert agreement([(1, 2), (0, 0)]) == (1, 1, 0.5)
    print("selftest ok")


if __name__ == "__main__":
    {"build": build, "join": join, "selftest": selftest}[sys.argv[1]]()
