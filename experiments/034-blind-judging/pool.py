"""Second blind pool: what nobody has judged in the top 5 of recipe 031, semble and zvec-grep, mixed with results that 021 and 025 judged.

    P="mise x -- uv run --project ../bench python"     # from this directory
    $P pool.py build       # _cache/034/judge/<part>.md (all that a judge gets) and _cache/034/sources.json (not shown)
    $P pool.py join        # verdicts/<part>.txt -> pooled.jsonl, queries-fair.jsonl of the four sets, calibration
A verdict is a line `<candidate> <grade 0|1|2> [first-last]  # why`, one for every candidate.
"""

import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / d) for d in ("025-fair-labels", "021-heldout-sets", "bench")]
from jev import MAX_LINES, definition, window  # noqa: E402
from pool import queries, ranges, touch  # noqa: E402  (025; this file is run as a script, so the name is free)
from repos import HELDOUT, REPOS, files, lines, set_dir  # noqa: E402

REPOS = {r: REPOS[r] for r in ("juju", "otp", "iggy", "galaxy")}  # the sets of this round, there are more now
CACHE = HERE.parent / "_cache" / "034"
TOOLS = ("neo-grep", "semble", "semble-all", "zvec-grep", "zvec-grep-short")
KNOWN_FROM = ("semble", "semble-all", "zvec-grep")  # whose judged results go along, for the queries where neo-grep has an unjudged one
DEPTH, SEED, PARTS = 5, 34, 3


def span(x):
    return x["path"], x["start_line"], x["end_line"]


def before(repo):
    """What 021 and 025 decided, per query: the labels and the rejected candidates."""
    known = {q["id"]: [(*span(r), r["grade"]) for r in q["relevant"] if r.get("by") != "pool-034"] for q in queries(repo, "queries-fair.jsonl")}
    for t in (HERE.parent / f"025-fair-labels/pooled_{repo}.jsonl").read_text().splitlines():
        c = json.loads(t)
        known[c["id"]].append((*span(c), 0))  # also an accepted one: its label can be narrower, the rest was read and refused
    return known


def earlier(known, place):
    """The earlier grade of a place, None if nobody saw it. A label wins over a rejected neighbour."""
    return max((k[3] for k in known if touch(k, place)), default=None)


def grown(repo, query, hit, printed):
    """As in 025: the definition or section around a hit, so that the cut does not tell the tool."""
    for s, e in ranges(repo, query, hit, printed):
        s, e = definition(repo, hit["path"], s, e)
        yield hit["path"], s, e


def clip(known, hit, place):
    """The grown place without the lines that were judged before: no earlier verdict changes, and an old label does not answer for a new result."""
    path, s, e = place
    s = max([s, *(k[2] + 1 for k in known if k[0] == path and k[2] < hit["start_line"])])
    return path, s, min([e, *(k[1] - 1 for k in known if k[0] == path and k[1] > hit["end_line"])])


def merge(groups, new, found):
    for g in [g for g in groups if touch(g, new)]:
        groups.remove(g)
        new, found = (new[0], min(g[1], new[1]), max(g[2], new[2])), found | g[3]
    groups.append((*new, found))


def build():
    out = CACHE / "judge"
    out.mkdir(parents=True, exist_ok=True)
    rows, n = [], 0
    for repo in REPOS:
        runs = {t: {q["id"]: q["hits"] for q in json.loads((HERE / f"results/{t}-{repo}.json").read_text())["queries"]} for t in TOOLS}
        known, exists, parts = before(repo), set(files(repo)), []
        for q in queries(repo):
            i, new, old = q["id"], [], []
            top = [(t, r, h) for t in TOOLS for r, h in enumerate(runs[t][i][:DEPTH], 1) if h["path"] in exists]
            unseen = [(t, r, h) for t, r, h in top if earlier(known[i], span(h)) is None]
            for t, r, h in unseen:
                for place in grown(repo, q["query"], h, None):
                    merge(new, clip(known[i], h, place), {(t, r)})
            if any(t == "neo-grep" for t, _, _ in unseen):
                for t, r, h in top:
                    if t in KNOWN_FROM and earlier(known[i], span(h)) is not None:
                        printed = runs["zvec-grep-short"][i][r - 1] if t == "zvec-grep" else None
                        for place in grown(repo, q["query"], h, printed):
                            if earlier(known[i], place) is not None:  # the window of a long entity can miss the place that was judged
                                merge(old, place, {(t, r)})
            found = [{"id": i, "path": p, "start_line": s, "end_line": e, "new": g is new, "sources": sorted(f)} for g in (new, old) for p, s, e, f in g]
            random.Random(f"{SEED}-{i}").shuffle(found)
            if found:
                parts.append((q, found))
        random.Random(f"{SEED}-{repo}").shuffle(parts)
        for part in range(PARTS):
            text = []
            for q, found in parts[part::PARTS]:
                text.append(f"\n\n# QUERY: {q['query']}\n")
                for c in found:
                    n += 1
                    c["n"], c["part"] = n, f"{repo}-{part + 1}"
                    shown = list(enumerate(lines(repo, c["path"])[c["start_line"] - 1:c["end_line"]], c["start_line"]))
                    cut = len(shown) > MAX_LINES * 2
                    if cut:  # several results merged into a long range
                        s, e = window(repo, q["query"], c["path"], c["start_line"], c["end_line"])
                        shown = [x for x in shown if s <= x[0] <= e]
                    text.append(f"\n## [{n}] {c['path']}:{c['start_line']}-{c['end_line']}{' (excerpt)' * cut}\n"
                                + "\n".join(f"{k}: {t[:200]}" for k, t in shown if t.strip()))
                    rows.append(c)
            (out / f"{repo}-{part + 1}.md").write_text(f"repository: {(HELDOUT / REPOS[repo]['dir']).resolve()}\n" + "\n".join(text) + "\n")
    (CACHE / "sources.json").write_text(json.dumps(rows))
    print(len(rows), "candidates,", sum(c["new"] for c in rows), "new; per set", Counter((c["part"][:-2], c["new"]) for c in rows))
    print("new, by tool:", Counter(t for c in rows if c["new"] for t in {t for t, _ in c["sources"]}), "| judged before, by tool:",
          Counter(t for c in rows if not c["new"] for t in {t for t, _ in c["sources"]}))


def verdicts(rows):
    out = {}
    for part in sorted({c["part"] for c in rows}):
        for t in (HERE / f"verdicts/{part}.txt").read_text().splitlines():
            row, _, why = t.partition("#")
            if not row.strip():
                continue
            n, grade, *place = row.split()
            c = rows[int(n) - 1]
            s, e = map(int, place[0].strip("[]").split("-")) if place else (c["start_line"], c["end_line"])
            assert c["part"] == part and int(n) not in out and grade in "012" and c["start_line"] <= s <= e <= c["end_line"], (part, t)
            out[int(n)] = {"grade": int(grade), "label": [s, e], "why": why.strip()}
    assert len(out) == len(rows), sorted({c["n"] for c in rows} - set(out))
    return out


def join():
    rows = json.loads((CACHE / "sources.json").read_text())
    given = verdicts(rows)
    for repo in REPOS:
        known = before(repo)
        qs = queries(repo, "queries-fair.jsonl")
        for q in qs:
            q["relevant"] = [r for r in q["relevant"] if r.get("by") != "pool-034"]
            for c in (c for c in rows if c["id"] == q["id"]):
                v = given[c["n"]]
                c.update(v, earlier=earlier(known[c["id"]], span(c)))
                assert c["new"] == (c["earlier"] is None), c
                if c["new"] and v["grade"]:
                    q["relevant"].append({"path": c["path"], "start_line": v["label"][0], "end_line": v["label"][1], "grade": v["grade"], "by": "pool-034"})
        (set_dir(repo) / "queries-fair.jsonl").write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in qs))
    (HERE / "pooled.jsonl").write_text("".join(json.dumps(c) + "\n" for c in rows))
    print("| set | new candidates | accepted | grade 2 | queries with a new label |\n| --- | ---: | ---: | ---: | ---: |")
    for repo in (*REPOS, ""):
        new = [c for c in rows if c["new"] and c["part"].startswith(repo)]
        yes = [c for c in new if c["grade"]]
        print(f"| {repo or 'all'} | {len(new)} | {len(yes)} | {sum(c['grade'] == 2 for c in yes)} | {len({c['id'] for c in yes})} |")
    print("\n| new, by tool | candidates | grade 2 | grade 1 | accepted |\n| --- | ---: | ---: | ---: | ---: |")
    for t in TOOLS:
        got = [c["grade"] for c in rows if c["new"] and t in {x for x, _ in c["sources"]}]
        print(f"| {t} | {len(got)} | {got.count(2)} | {got.count(1)} | {sum(map(bool, got)) / max(len(got), 1):.1%} |")
    print("\n| calibration | earlier | now 0 | now 1 | now 2 |\n| --- | --- | ---: | ---: | ---: |")
    for who in ("all", "semble", "semble-all", "zvec-grep"):
        old = [c for c in rows if not c["new"] and (who == "all" or who in {x for x, _ in c["sources"]})]
        for g in (0, 1, 2):
            print(f"| {who} | {g} | " + " | ".join(str(sum(c["earlier"] == g and c["grade"] == now for c in old)) for now in (0, 1, 2)) + " |")
        a, b = ([bool(c[k]) for c in old] for k in ("earlier", "grade"))
        same, chance = sum(x == y for x, y in zip(a, b)) / len(old), (sum(a) * sum(b) + (len(old) - sum(a)) * (len(old) - sum(b))) / len(old) ** 2
        print(f"| {who}, accepted or not | {same:.1%} of {len(old)} the same | kappa {(same - chance) / (1 - chance):.2f} | same grade {sum(c['earlier'] == c['grade'] for c in old) / len(old):.1%} | |")


if __name__ == "__main__":
    {"build": build, "join": join}[sys.argv[1]]()
