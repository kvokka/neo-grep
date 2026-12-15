"""Third blind pool: the results of recipe 040 that nobody has judged, hidden among results of semble and zvec-grep that 025, 034 and 036 judged.

    P="mise x -- uv run --project ../bench python"     # from this directory
    $P pool.py build       # /tmp/judge-041/<part>.md (all that a judge gets), pooled.jsonl (no sources yet), pool.sha256, _cache/041/sources.json (not shown)
    $P pool.py again       # after verdicts/: the sample of the second judge, /tmp/judge-041/<set>-again.md
    $P pool.py join        # verdicts/ and verdicts-again/ -> labels `by: pool-041`, pooled.jsonl with sources and grades, statistics
    $P pool.py selftest
The brief, the grades and the form of a verdict are those of 036. How a verdict becomes a label is in `new_label`, what makes a label doubtful in `join`.
"""

import hashlib
import importlib.util
import json
import random
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
spec = importlib.util.spec_from_file_location("pool036", EXP / "036-heldout-sets-2/pool.py")
p36 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p36)  # puts 025, 021 and bench on the path
p36.HERE = HERE  # its verdicts() reads from here
from pool import queries, ranges, touch  # noqa: E402  (025; this file is run as a script, so the name is free)
from repos import HELDOUT, REPOS, block_end, files, lines, set_dir, with_doc  # noqa: E402

agreement, merge, span = p36.agreement, p36.merge, p36.span

CACHE, OUT = EXP / "_cache/041", Path("/tmp/judge-041")  # outside of the project, so that nothing next to a pool file tells what it is for
EARLIER = {"iggy": "034-blind-judging", "galaxy": "034-blind-judging", "gravitino": "036-heldout-sets-2", "velox": "036-heldout-sets-2"}  # where the runs of the other tools are
KNOWN_FROM = ("semble", "semble-all", "zvec-grep")
DEPTH, SEED, PARTS, OLD, AGAIN = 5, 41, 3, 3, 18


def hits(tool, repo):
    path = EXP / f"040-symbol-repair/results/040-{repo}.json" if tool == "neo-grep" else EXP / EARLIER[repo] / f"results/{tool}-{repo}.json"
    return {q["id"]: q["hits"] for q in json.loads(path.read_text())["queries"]}


def labels(q):
    return [r for r in q["relevant"] if r.get("by") != "pool-041"]


def read_before(repo):
    """Every place that 025, 034 or 036 showed to a judge or that has a label, per query."""
    seen = {q["id"]: [span(r) for r in labels(q)] for q in queries(repo, "queries-fair.jsonl")}
    pools = [EXP / f"036-heldout-sets-2/pooled_{repo}.jsonl"] if EARLIER[repo].startswith("036") else [EXP / f"025-fair-labels/pooled_{repo}.jsonl", EXP / "034-blind-judging/pooled.jsonl"]
    for c in (json.loads(t) for f in pools for t in f.read_text().splitlines()):
        if c["id"] in seen:
            seen[c["id"]].append(span(c))
    return seen


def whole(repo, path, s, e):
    """As in 036. It left files outside of its languages as the tool cut them; here they grow to the block around the result too."""
    if path.endswith((".rst", ".md", ".mdx", ".java", ".cpp", ".h", ".cu", ".cuh", ".py", ".rs")):
        return p36.whole(repo, path, s, e)
    blocks = [(with_doc(repo, path, i), block_end(repo, path, i)) for i in range(max(1, e - p36.LONG), e + 1) if lines(repo, path)[i - 1].strip()]
    fit = [b for b in blocks if min(e, b[1]) - max(s, b[0]) + 1 > 0.6 * (e - s + 1) and b[1] - b[0] < p36.LONG]
    a, b = min(fit, key=lambda b: b[1] - b[0], default=(s, e))
    return min(a, s), max(b, e)


def write(part, asked):
    """One file of a judge: [(query, its candidates)]."""
    repo, text = part.split("-")[0], []
    for q, found in asked:
        text.append(f"\n\n# QUERY: {q['query']}\n")
        for c in found:
            path, s, e = span(c)
            a, b = p36.window(repo, q["query"], path, s, e) if e - s >= p36.MAX_LINES * 2 else (s, e)
            text.append(f"\n## [{c['n']}] {path}:{s}-{e}{' (excerpt)' * ((a, b) != (s, e))}\n"
                        + "\n".join(f"{k}: {t[:200]}" for k, t in enumerate(lines(repo, path)[a - 1:b], a) if t.strip()))
    (OUT / f"{part}.md").write_text(f"repository: {OUT / 'repo' / repo}\n" + "\n".join(text) + "\n")


def build():
    (OUT / "repo").mkdir(parents=True, exist_ok=True)
    CACHE.mkdir(parents=True, exist_ok=True)
    rows, found_new = [], []
    for repo in EARLIER:
        link = OUT / "repo" / repo
        if not link.exists():
            link.symlink_to((HELDOUT / REPOS[repo]["dir"]).resolve())
        mine, runs = hits("neo-grep", repo), {t: hits(t, repo) for t in KNOWN_FROM}
        seen, exists, asked = read_before(repo), set(files(repo)), []
        for t, run in {**runs, "zvec-grep-short": hits("zvec-grep-short", repo)}.items():
            print(repo, t, "results in the top 5 that nobody judged:", sum(h["path"] in exists and not any(touch(span(h), x) for x in seen[i]) for i, hs in run.items() for h in hs[:DEPTH]))
        for q in queries(repo, "queries-fair.jsonl"):
            i, new, old = q["id"], [], []
            for rank, h in enumerate(mine[i][:DEPTH], 1):
                if not any(touch(span(h), x) for x in seen[i]):
                    found_new.append({"set": repo, "id": i, "rank": rank, **h})
                    merge(new, (h["path"], *whole(repo, *span(h))), {("neo-grep", rank)})
            if not new:
                continue
            for t, run in runs.items():
                for rank, h in enumerate(run[i][:DEPTH], 1):
                    for s, e in ranges(repo, q["query"], h, None) if h["path"] in exists else ():
                        if any(touch((h["path"], s, e), x) for x in seen[i]):  # the window of a long entity can miss the place that was judged
                            merge(old, (h["path"], *whole(repo, h["path"], s, e)), {(t, rank)})
            old = [g for g in old if not any(touch(g, n) for n in new)]
            random.Random(f"{SEED}-{i}-old").shuffle(old)
            groups = [{"id": i, "path": p, "start_line": s, "end_line": e, "new": g is new, "sources": sorted(f)} for g in (new, old[:OLD]) for p, s, e, f in g]
            random.Random(f"{SEED}-{i}").shuffle(groups)
            asked.append((q, groups))
        random.Random(f"{SEED}-{repo}").shuffle(asked)
        for part in range(PARTS):
            for _, groups in asked[part::PARTS]:
                for c in groups:
                    c["n"], c["part"] = len(rows) + 1, f"{repo}-{part + 1}"
                    rows.append(c)
            write(f"{repo}-{part + 1}", asked[part::PARTS])
    assert found_new == [json.loads(t) for t in (EXP / "040-symbol-repair/unjudged.jsonl").read_text().splitlines()]
    (CACHE / "sources.json").write_text(json.dumps(rows))
    (HERE / "pooled.jsonl").write_text("".join(json.dumps({k: c[k] for k in ("n", "part", "id", "path", "start_line", "end_line")}) + "\n" for c in rows))
    (HERE / "pool.sha256").write_text("".join(f"{hashlib.sha256(f.read_bytes()).hexdigest()}  {f.name}\n" for f in (*(OUT / f"{r}-{p + 1}.md" for r in EARLIER for p in range(PARTS)), CACHE / "sources.json")))
    print(len(rows), "candidates, per set and new or not", dict(Counter((c["part"][:-2], c["new"]) for c in rows)), "| old ones per tool", Counter(t for c in rows if not c["new"] for t in {t for t, _ in c["sources"]}))


def new_label(c, v, known, seen, results):
    """(what happens, the label or None) for the verdict `v` of a candidate with a result that nobody had judged.

    Only what is new counts: an answer that touches a label is there already. From any other answer the lines that an earlier judge read are taken out, so no
    earlier verdict changes; of what is left, the piece that most of a result shows is the label."""
    if not v["grade"]:
        return "rejected", None
    path, (s, e) = c["path"], v["label"]
    if any(touch(span(r), (path, s, e)) for r in known):
        return "has a label already", None
    free = [n for n in range(s, e + 1) if not any(p == path and a <= n <= b for p, a, b in seen)]
    if not free:
        return "refused before", None
    pieces = [[free[0]]]
    for n in free[1:]:
        if n == pieces[-1][-1] + 1:
            pieces[-1].append(n)
        else:
            pieces.append([n])
    best = max(pieces, key=lambda p: (sum(h["path"] == path and h["start_line"] <= n <= h["end_line"] for h in results for n in p), len(p)))
    return "new label", {"path": path, "start_line": best[0], "end_line": best[-1], "grade": v["grade"], "by": "pool-041"}


def judged():
    """The candidates with sources, verdict, earlier grade and new label."""
    rows = json.loads((CACHE / "sources.json").read_text())
    given = p36.verdicts(rows)
    assert len(given) == len(rows)
    unsure = {int(n) for f in (HERE / "verdicts").glob("*.txt") for t in f.read_text().splitlines() if t.startswith("# unsure:") for n in t[9:].replace(",", " ").split()}
    for repo in EARLIER:
        asked, seen, mine = {q["id"]: labels(q) for q in queries(repo, "queries-fair.jsonl")}, read_before(repo), hits("neo-grep", repo)
        for c in (c for c in rows if c["part"].startswith(repo)):
            c.update(given[c["n"]], unsure=c["n"] in unsure)
            c["earlier"] = max((r["grade"] for r in asked[c["id"]] if touch(span(r), span(c))), default=None if c["new"] else 0)
            if c["new"]:
                results = [mine[c["id"]][rank - 1] for _, rank in c["sources"]]
                c["outcome"], c["added"] = new_label(c, c, asked[c["id"]], seen[c["id"]], results)
                c["shown"] = bool(c["added"]) and any(touch(span(h), span(c["added"])) for h in results)
    return rows


def sample(rows):
    """What the second judge reads: per set every query with a new label, and others at random up to AGAIN, at least six."""
    out = []
    for repo in EARLIER:
        ids = list(dict.fromkeys(c["id"] for c in rows if c["part"].startswith(repo)))
        hot = {c["id"] for c in rows if c.get("added")}
        rest = [i for i in ids if i not in hot]
        random.Random(f"{SEED}-{repo}-again").shuffle(rest)
        mine = [i for i in ids if i in hot]
        mine += rest[:max(6, AGAIN - len(mine))]
        random.Random(f"{SEED}-{repo}-order").shuffle(mine)
        asked = {q["id"]: q for q in queries(repo)}
        out.append((repo, [(asked[i], [c for c in rows if c["id"] == i]) for i in mine]))
    return out


def again():
    for repo, asked in sample(judged()):
        write(f"{repo}-again", asked)
        print(repo, len(asked), "queries", sum(len(f) for _, f in asked), "candidates")


def join():
    rows = judged()
    second = p36.verdicts([{**c, "part": f"{repo}-again"} for repo, asked in sample(rows) for _, found in asked for c in found], "verdicts-again")
    for c in rows:
        c["second"] = second.get(c["n"], {}).get("grade")
        if c.get("added"):
            assert c["second"] is not None
            c["doubtful"] = c["unsure"] or not c["second"]  # the judge said so, or the second one rejects the passage
    added = [c for c in rows if c.get("added")]
    for repo in EARLIER:
        qs = queries(repo, "queries-fair.jsonl")
        for q in qs:
            q["relevant"] = labels(q) + [c["added"] for c in added if c["id"] == q["id"]]
        (set_dir(repo) / "queries-fair.jsonl").write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in qs))
    (HERE / "pooled.jsonl").write_text("".join(json.dumps({k: v for k, v in c.items() if k != "why" and (k != "label" or c["grade"])}) + "\n" for c in rows))  # the reasons are in verdicts/
    kinds = ("rejected", "has a label already", "refused before", "new label")
    print(f"| set | unjudged results | candidates | {' | '.join(kinds)} | grade 2 | doubtful | not in the result shown |\n| --- |" + " ---: |" * 9)
    for repo in (*EARLIER, ""):
        new = [c for c in rows if c["new"] and c["part"].startswith(repo)]
        yes = [c for c in new if c["added"]]
        print(f"| {repo or 'all'} | {sum(len(c['sources']) for c in new)} | {len(new)} | " + " | ".join(str(sum(c["outcome"] == k for c in new)) for k in kinds)
              + f" | {sum(c['grade'] == 2 for c in yes)} | {sum(c['doubtful'] for c in yes)} | {sum(not c['shown'] for c in yes)} |")
    old = [c for c in rows if not c["new"]]
    print("\n| hidden earlier verdict | now 0 | now 1 | now 2 |\n| --- |" + " ---: |" * 3)
    for g in (0, 1, 2):
        print(f"| {g} | " + " | ".join(str(sum(c["earlier"] == g and c["grade"] == now for c in old)) for now in (0, 1, 2)) + " |")
    print("\n| accepted or not, earlier against now | candidates | the same | kappa | same grade |\n| --- |" + " ---: |" * 4)
    for what, mine in (("all", old), *((r, [c for c in old if c["part"].startswith(r)]) for r in EARLIER), *((t, [c for c in old if t in {x for x, _ in c["sources"]}]) for t in KNOWN_FROM)):
        same, kappa, grade = agreement([(c["earlier"], c["grade"]) for c in mine])
        print(f"| {what} | {len(mine)} | {same:.1%} | {kappa:.2f} | {grade:.1%} |")
    print("\n| second judge | candidates | accepted or not: the same | kappa | same grade | grades (first, second) |\n| --- |" + " ---: |" * 4 + " --- |")
    both, hot = [c for c in rows if c["second"] is not None], {c["id"] for c in added}
    for what, mine in (("all", both), ("queries with a new label", [c for c in both if c["id"] in hot]), ("other queries, drawn at random", [c for c in both if c["id"] not in hot]), ("new results", [c for c in both if c["new"]])):
        pairs = [(c["grade"], c["second"]) for c in mine]
        same, kappa, grade = agreement(pairs)
        print(f"| {what} | {len(mine)} | {same:.1%} | {kappa:.2f} | {grade:.1%} | {', '.join(f'{a}-{b}: {n}' for (a, b), n in sorted(Counter(pairs).items()))} |")
    print("\n## Accepted new candidates\n\n| n | query | grade | second | unsure | outcome | label | shown by the result |\n| --- |" + " --- |" * 7)
    for c in (c for c in rows if c["new"] and c["grade"]):
        a = c["added"]
        print(f"| {c['n']} | {c['id']} | {c['grade']} | {c['second']} | {c['unsure']} | {c['outcome']} | " + (f"{a['path'].rsplit('/', 1)[-1]}:{a['start_line']}-{a['end_line']} | {c['shown']} |" if a else "| |"))


def selftest():
    c, hit = {"path": "a", "start_line": 1, "end_line": 30}, [{"path": "a", "start_line": 20, "end_line": 25}]
    take = lambda v, known=(), seen=(): new_label(c, v, known, seen, hit)  # noqa: E731
    yes = {"grade": 1, "label": [1, 30]}
    assert take({"grade": 0, "label": [1, 30]}) == ("rejected", None)
    assert take(yes, [{"path": "a", "start_line": 5, "end_line": 5}]) == ("has a label already", None)
    assert take(yes, seen=[("a", 1, 40)]) == ("refused before", None)
    assert [take(yes, seen=[("a", 8, 12), ("b", 1, 40)])[1][k] for k in ("start_line", "end_line")] == [13, 30]  # the piece with the result, not the earlier one
    print("selftest ok")


if __name__ == "__main__":
    {"build": build, "again": again, "join": join, "selftest": selftest}[sys.argv[1]]()
