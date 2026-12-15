"""Resolve queries_<repo>.txt (written by hand) into <repo>/queries.jsonl with exact line numbers.

    uv run python build.py juju [--overlap] [--show]
Source format: a query line `<class code>[*] | text | note`, then one line per relevant span: `<grade> <place>`.
A place is  path@Name  (definition with its comment; a name with a space matches its line), path#text  (block that starts at the only line with this text),
path#text ~N  (N lines from there) or path:a-b. `*` marks a query with typos or abbreviations on purpose.
--overlap lists the words that a query shares with its grade-2 spans.
"""

import json
import re
import statistics
import sys
from pathlib import Path

from repos import block_end, files, lines, units, with_doc

HERE = Path(__file__).parent
CLASSES = {"c": "nl-code", "i": "nl-ident", "s": "symbol", "d": "docs", "e": "config-error", "x": "cross-lang-misc"}
STOP = set("a an and are as at be by do does for from has have how if in is it not of on or the to was what when where which who why with "
           "this that into its their them they then than but can one two only any all some no so same own out up off after before each "
           "instead must should whose there these those between while without every other more most".split())


def resolve(repo, place):
    if m := re.fullmatch(r"(.+?):(\d+)-(\d+)", place):
        path, s, e = m[1], int(m[2]), int(m[3])
    elif "@" in place and "#" not in place:
        path, name = place.rsplit("@", 1)
        hits = [u for u in units(repo, path) if u[0] == name or (" " in name and name in lines(repo, path)[u[3] - 1])]
        types = [u for u in hits if u[1] == "type"]  # a Java constructor shares the name of its class
        if len(hits) != 1 and len(types) == 1:
            hits = types
        if len(hits) != 1:
            sys.exit(f"{place}: {len(hits)} definitions")
        s, e = hits[0][2], hits[0][4]
    else:
        path, text = place.split("#", 1)
        text, _, n = text.partition(" ~")
        hits = [i for i, t in enumerate(lines(repo, path), 1) if text in t]
        if len(hits) != 1:
            sys.exit(f"{place}: on lines {hits[:6]}")
        s = hits[0]
        e = s + int(n) - 1 if n else block_end(repo, path, s)
    if path not in files(repo) or not 1 <= s <= e <= len(lines(repo, path)):
        sys.exit(f"bad span {place}: {s}-{e}")
    return {"path": path, "start_line": s, "end_line": e}


def words(text):
    out = set()
    for w in re.findall(r"[A-Za-z][a-z]+|[A-Z]+(?![a-z])|\d+", text):
        w = w.lower()
        if len(w) > 2 and w not in STOP:
            out.add(re.sub(r"(?<=\w{3})(ations?|ings?|ions?|ers?|ed|es|ly|s|e)$", "", w))
    return out


def overlap(repo, q):
    """Share of the query's content words that occur in a grade-2 span (after stemming), identifiers split."""
    have = set()
    for r in q["relevant"]:
        if r["grade"] == 2:
            have |= words("\n".join(lines(repo, r["path"])[r["start_line"] - 1:r["end_line"]]))
    # An identifier that the query names on purpose (nl-ident) is not natural language: leave its words out.
    ask = words(" ".join(w for w in q["query"].split() if q["class"] != "nl-ident" or not re.search(r"[a-z][A-Z]|^[A-Z]{2}", w)))
    return ask & have, ask


def load(repo):
    out, count, bad = [], {}, []
    for t in (HERE / f"queries_{repo}.txt").read_text().splitlines():
        if not t.strip() or t.startswith("##"):
            continue
        if m := re.match(r"([a-z])(\*?) \| ([^|]+?)(?: \| (.*))?$", t):
            cls = CLASSES[m[1]]
            count[cls] = count.get(cls, 0) + 1
            out.append({"id": f"{repo}-{cls.split('-')[0] if cls[0] != 'n' else cls}-{count[cls]:02}", "class": cls, "query": m[3],
                        "relevant": [], "notes": m[4] or "", **({"typo": True} if m[2] else {})})
        else:
            g, place = t.split(" ", 1)
            try:
                out[-1]["relevant"].append({**resolve(repo, place.strip()), "grade": int(g)})
            except SystemExit as e:  # report every bad place, not only the first
                bad.append(str(e))
    if bad:
        sys.exit("\n".join(bad))
    by_id = {q["id"]: q for q in out}
    if (extra := HERE / repo / "second_opinion.jsonl").exists():  # results that jev.py proposed, with the verdict by hand
        for r in filter(lambda r: r["confirmed"], map(json.loads, extra.read_text().splitlines())):
            by_id[r["id"]]["relevant"].append({**{k: r[k] for k in ("path", "start_line", "end_line")}, "grade": 1, "by": r["by"]})
    return out


def main():
    repo = sys.argv[1]
    qs = load(repo)
    for q in qs:
        seen, q["relevant"] = {}, sorted(q["relevant"], key=lambda r: -r["grade"])
        for r in q["relevant"]:
            seen.setdefault((r["path"], r["start_line"], r["end_line"]), r)
        q["relevant"] = list(seen.values())
        if "--show" in sys.argv:
            print(q["id"], q["query"])
            for r in q["relevant"]:
                ls = lines(repo, r["path"])
                print(f"    {r['grade']} {r['path']}:{r['start_line']}-{r['end_line']} | {ls[r['start_line'] - 1].strip()[:60]} | {ls[r['end_line'] - 1].strip()[:40]}")
    if "--overlap" in sys.argv:
        rows = {}
        for q in qs:
            both, ask = overlap(repo, q)
            rows.setdefault(q["class"], []).append((len(both), len(both) / max(1, len(ask))))
            if q["class"] != "symbol":
                print(f"{q['id']:22} {len(both)}/{len(ask)} {' '.join(sorted(both))}")
        for c, r in rows.items():
            print(f"{c:16} n={len(r)} no shared word: {sum(n == 0 for n, _ in r)}  mean share {statistics.mean(s for _, s in r):.2f}")
    (HERE / repo).mkdir(exist_ok=True)
    (HERE / repo / "queries.jsonl").write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in qs))
    print(f"{len(qs)} queries", file=sys.stderr)


if __name__ == "__main__":
    main()
