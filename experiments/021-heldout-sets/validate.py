"""Validate the held-out sets against the pinned commits.

    uv run python validate.py [--recompute]
Checks: unique ids, 25 queries per class (35 since 042), 10 typo queries (14), at least half of the natural-language queries without a word of the
target, every span inside an existing file, no generated or vendored target, a grade-2 span per query,
queries-fair.jsonl the same queries with the same labels first. --recompute reruns ripgrep
and ast-grep on clean checkouts and compares the counts. Exit status 1 on any problem.
"""

import json
import sys
from collections import Counter

from build import CLASSES, overlap
from repos import REPOS, SKIP, files, git, is_generated, lines, set_dir

problems = []


def load(repo, name):
    return [json.loads(line) for line in (set_dir(repo) / name).read_text().splitlines()]


def check(ok, message):
    if not ok:
        problems.append(message)


for repo in REPOS:
    queries, exact, structural = (load(repo, f"{n}.jsonl") for n in ("queries", "exact", "structural"))
    for id_, n in Counter(o["id"] for o in queries + exact + structural).items():
        check(n == 1, f"duplicate id {id_}")
    n_class = REPOS[repo].get("per_class", 25)
    classes = Counter(q["class"] for q in queries)
    check(classes == {c: n_class for c in CLASSES.values()}, f"{repo}: classes {classes}")
    check(sum(q.get("typo", False) for q in queries) == n_class * 2 // 5, f"{repo}: typo queries")
    check((len(exact), len(structural)) == (30, 15), f"{repo}: number of checks")
    clean = language = 0
    known, texts = set(files(repo)), [q["query"] for q in queries]
    check(len(set(texts)) == len(texts), f"{repo}: a query text occurs twice")
    fair = load(repo, "queries-fair.jsonl") if (set_dir(repo) / "queries-fair.jsonl").exists() else queries
    for q, f in zip(queries, fair, strict=True):
        check((q["id"], q["query"], q["relevant"]) == (f["id"], f["query"], f["relevant"][:len(q["relevant"])]), f"{q['id']}: the fair labels do not extend the first ones")
        check(any(r["grade"] == 2 for r in q["relevant"]), f"{q['id']}: no grade-2 span")
        for r in f["relevant"]:
            path, s, e = r["path"], r["start_line"], r["end_line"]
            if path not in known:
                problems.append(f"{q['id']}: {path} not in commit")
                continue
            check(1 <= s <= e <= len(lines(repo, path)), f"{q['id']}: {path}:{s}-{e} outside the file")
            check(r["grade"] in (1, 2), f"{q['id']}: grade {r['grade']}")
        first = q["relevant"][0]["path"]
        check(not SKIP.search(first) and not (first.endswith(REPOS[repo]["ext"]) and is_generated(repo, first)), f"{q['id']}: generated target {first}")
        # Quoted error messages (the first 13 of 25 or 18 of 35 in config-error) and symbol names are not natural language.
        if q["class"] != "symbol" and not (q["class"] == "config-error" and int(q["id"][-2:]) <= (n_class + 1) // 2):
            language += 1
            clean += not overlap(repo, q)[0]
    check(clean * 2 >= language, f"{repo}: only {clean} of {language} natural-language queries share no word with the target")
    spans = [r for q in queries for r in q["relevant"]]
    print(f"{repo}: {len(queries)} queries, {len(spans)} spans ({sum(r['grade'] == 2 for r in spans)} grade 2) in {len({r['path'] for r in spans})} files, "
          f"spans per query {dict(sorted(Counter(len(q['relevant']) for q in queries).items()))}, "
          f"{clean} of {language} natural-language queries share no word with a grade-2 span")
    if "--recompute" in sys.argv:
        import gen_checks

        check(git(repo, "rev-parse", "HEAD").decode().strip() == REPOS[repo]["commit"] and not git(repo, "status", "--porcelain"), f"{repo}: checkout not clean")
        for c in exact:
            got = gen_checks.exact_counts(repo, c["pattern"], c["flags"], c["path"])
            check(got == (c["expected_match_lines"], c["expected_files"]), f"{c['id']}: rg gives {got}")
        for c in structural:
            got = gen_checks.structural_count(repo, c["lang"], c["pattern"], c["path"])
            check(got == c["expected_matches"], f"{c['id']}: ast-grep gives {got}")
for p in problems:
    print("PROBLEM", p)
sys.exit(bool(problems))
