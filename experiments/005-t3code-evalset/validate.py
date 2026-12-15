"""Validate the t3code eval set against the pinned commit.

Usage: uv run python validate.py [~/proj/work/t3code] [--recompute]
Checks: ids unique across all three files, required fields and classes, every path exists at
commit 1b86da638c and is not under .repos/, line ranges lie inside the file, grades are 1 or 2,
each query has a grade-2 span. Prints class counts. --recompute reruns ripgrep and ast-grep on a
clean checkout at that commit and compares the expected counts.
Exit status 1 on any problem.
"""

import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

COMMIT = "1b86da638c65818b59a5c166a7cd374294b442cd"
HERE = Path(__file__).parent
CLASSES = {"nl-code", "nl-ident", "symbol", "docs", "config-error", "cross-lang-misc"}
args = [a for a in sys.argv[1:] if not a.startswith("--")]
REPO = args[0] if args else str(Path.home() / "proj/work/t3code")
problems: list[str] = []


def load(name: str) -> list[dict]:
    with open(HERE / name) as f:
        return [json.loads(line) for line in f if line.strip()]


def line_counts() -> dict[str, int]:
    """Line count of every blob at the commit, counted like rg: by '\\n', plus a final unterminated line."""
    tree = subprocess.run(["git", "-C", REPO, "ls-tree", "-r", "-z", COMMIT], capture_output=True, check=True).stdout
    paths = [entry.split(b"\t", 1)[1].decode() for entry in tree.split(b"\0") if entry]
    blobs = "".join(f"{COMMIT}:{p}\n" for p in paths)
    out = subprocess.run(["git", "-C", REPO, "cat-file", "--batch"], input=blobs.encode(), capture_output=True, check=True).stdout
    counts, pos = {}, 0
    for path in paths:
        header_end = out.index(b"\n", pos)
        size = int(out[pos:header_end].split()[2])
        data = out[header_end + 1 : header_end + 1 + size]
        counts[path] = data.count(b"\n") + (0 if data.endswith(b"\n") or not data else 1)
        pos = header_end + 1 + size + 1
    return counts


def main() -> None:
    queries, exact, structural = load("queries.jsonl"), load("exact.jsonl"), load("structural.jsonl")
    ids = [o["id"] for o in queries + exact + structural]
    for id_, n in Counter(ids).items():
        if n > 1:
            problems.append(f"duplicate id {id_}")
    sizes = line_counts()
    for q in queries:
        missing = {"id", "class", "query", "relevant", "notes"} - q.keys()
        if missing:
            problems.append(f"{q['id']}: missing {missing}")
        if q["class"] not in CLASSES:
            problems.append(f"{q['id']}: unknown class {q['class']}")
        if not q["query"].strip():
            problems.append(f"{q['id']}: empty query")
        if not any(r["grade"] == 2 for r in q["relevant"]):
            problems.append(f"{q['id']}: no grade-2 span")
        for r in q["relevant"]:
            path, s, e = r["path"], r["start_line"], r["end_line"]
            if path.startswith(".repos/"):
                problems.append(f"{q['id']}: vendored path {path}")
            if path not in sizes:
                problems.append(f"{q['id']}: {path} not in commit")
            elif not (1 <= s <= e <= sizes[path]):
                problems.append(f"{q['id']}: {path}:{s}-{e} outside 1-{sizes[path]}")
            if r["grade"] not in (1, 2):
                problems.append(f"{q['id']}: grade {r['grade']}")
    for c in exact:
        if not ({"id", "pattern", "flags", "expected_match_lines", "expected_files"} <= c.keys()):
            problems.append(f"{c['id']}: exact check fields")
    for c in structural:
        if not ({"id", "lang", "pattern", "expected_matches"} <= c.keys()):
            problems.append(f"{c['id']}: structural check fields")
    if "--recompute" in sys.argv:
        recompute(exact, structural)

    classes = Counter(q["class"] for q in queries)
    spans = Counter(len(q["relevant"]) for q in queries)
    print(f"queries {len(queries)}  exact {len(exact)}  structural {len(structural)}")
    for name in sorted(CLASSES):
        print(f"  {name:16} {classes[name]}")
    print("spans per query:", dict(sorted(spans.items())))
    print("files touched:", len({r['path'] for q in queries for r in q['relevant']}))
    for p in problems:
        print("PROBLEM", p)
    sys.exit(1 if problems else 0)


def recompute(exact: list[dict], structural: list[dict]) -> None:
    head = subprocess.run(["git", "-C", REPO, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", REPO, "status", "--porcelain"], capture_output=True, text=True).stdout
    if head != COMMIT or dirty:
        problems.append("--recompute needs a clean checkout at the pinned commit")
        return
    sys.argv[1:] = [REPO]
    import gen_checks

    for c in exact:
        got = gen_checks.exact_counts(c["pattern"], c["flags"], c.get("path", "."))
        if got != (c["expected_match_lines"], c["expected_files"]):
            problems.append(f"{c['id']}: rg gives {got}")
    for c in structural:
        got = gen_checks.structural_count(c["lang"], c["pattern"], c.get("path", "."))
        if got != c["expected_matches"]:
            problems.append(f"{c['id']}: ast-grep gives {got}")


if __name__ == "__main__":
    main()
