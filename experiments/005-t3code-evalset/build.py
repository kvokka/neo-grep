"""Resolve the hand-written query source (queries_src.py) into queries.jsonl with exact line numbers.

Spans in the source name an anchor (a literal, unique substring of the start line) instead of
line numbers, so a typo fails loudly instead of silently pointing at the wrong line. Text comes
from `git show <commit>:<path>`, so the result is exact for the pinned commit.

Usage: uv run python build.py ~/proj/work/t3code [--show]
--show prints the first and last line of every span for review.
"""

import json
import re
import subprocess
import sys
from functools import cache
from pathlib import Path

COMMIT = "1b86da638c65818b59a5c166a7cd374294b442cd"
HERE = Path(__file__).parent
REPO = sys.argv[1] if len(sys.argv) > 1 else str(Path.home() / "proj/work/t3code")


@cache
def lines(path: str) -> list[str]:
    out = subprocess.run(["git", "-C", REPO, "show", f"{COMMIT}:{path}"], capture_output=True, check=True)
    text = out.stdout.decode("utf-8", "replace")
    return text.removesuffix("\n").split("\n")  # count lines like rg: only \n ends a line


def find(path: str, anchor: str, start: int = 1) -> int:
    ls = lines(path)
    hits = [i + 1 for i in range(start - 1, len(ls)) if anchor in ls[i]]
    if not hits:
        raise SystemExit(f"anchor not found: {path}: {anchor!r}")
    if len(hits) > 1 and start == 1:
        raise SystemExit(f"anchor not unique ({hits[:5]}): {path}: {anchor!r}")
    return hits[0]


def skip_regex(t: str, j: int) -> int:
    """Index of the closing `/` of the regex literal starting at t[j]."""
    in_class, k = False, j + 1
    while k < len(t):
        c = t[k]
        if c == "\\":
            k += 1
        elif c == "[":
            in_class = True
        elif c == "]":
            in_class = False
        elif c == "/" and not in_class:
            return k
        k += 1
    return j  # not a regex after all


def continues(ls: list[str], i: int) -> bool:
    """A balanced line still continues the statement: `x = (a) =>`, or the next line is `.pipe(`."""
    t = re.sub(r"//.*$", "", ls[i]).rstrip()
    if t.endswith(("=>", "=", "?", ":", "&&", "||", "+", "(")):
        return True
    nxt = next((x.strip() for x in ls[i + 1 :] if x.strip()), "")
    return nxt.startswith((".", "?", ":", "=>", ">", "|", "&"))


def block_end(path: str, s: int) -> int:
    ls = lines(path)
    ext = path.rsplit(".", 1)[-1]
    first = ls[s - 1]
    if ext in ("md", "mdx"):
        m = re.match(r"(#+) ", first)
        if not m:  # paragraph / list until blank line
            e = s
            while e < len(ls) and ls[e].strip():
                e += 1
            return e
        lvl = len(m.group(1))
        e = s
        in_fence = False
        while e < len(ls):
            t = ls[e]
            if t.startswith("```"):
                in_fence = not in_fence
            if not in_fence and (m2 := re.match(r"(#+) ", t)) and len(m2.group(1)) <= lvl:
                break
            e += 1
        while e > s and not ls[e - 1].strip():
            e -= 1
        return e
    if ext in ("yml", "yaml", "py", "toml"):
        ind = len(first) - len(first.lstrip())
        e = s
        while e < len(ls) and (not ls[e].strip() or len(ls[e]) - len(ls[e].lstrip()) > ind):
            e += 1
        while e > s and not ls[e - 1].strip():
            e -= 1
        return e
    if ext == "sql":
        e = s
        while ";" not in ls[e - 1]:
            e += 1
        return e
    if ext in ("sh", "bash") and first.rstrip().endswith("{"):  # shell function: case arms break brace counting
        ind = first[: len(first) - len(first.lstrip())]
        return next(i + 1 for i in range(s, len(ls)) if ls[i].rstrip() == ind + "}")
    # brace languages: scan chars, skipping strings and comments (template literals may span lines)
    hash_comments = ext in ("sh", "bash", "toml", "rb", "ps1")
    depth, opened, state = 0, False, None  # state: None | quote char | "block"
    for i in range(s - 1, len(ls)):
        t, j = ls[i], 0
        while j < len(t):
            c, nxt = t[j], t[j + 1 : j + 2]
            if state == "block":
                if c == "*" and nxt == "/":
                    state, j = None, j + 1
            elif state:
                if c == "\\":
                    j += 1
                elif c == state:
                    state = None
            elif c == "\\":  # escape outside strings: regex literal
                j += 1
            elif (c == "/" and nxt == "/") or (c == "#" and hash_comments):
                break
            elif c == "/" and ext in ("ts", "tsx", "js", "mjs", "cjs", "mts") and re.search(r"(^|[(,=:\[!&|?{};]|return)\s*$", t[:j]):
                j = skip_regex(t, j)  # regex literal: its brackets are not code
            elif c == "/" and nxt == "*":
                state, j = "block", j + 1
            elif c in "'\"`" and not (c == "'" and ext in ("rs", "md")):
                state = c
            elif c in "({[":
                depth, opened = depth + 1, True
            elif c in ")}]":
                depth -= 1
            j += 1
        if state in ("'", '"'):
            state = None  # unterminated quote on a line: treat as text
        if opened and depth <= 0 and not continues(ls, i):
            return i + 1
        if not opened and i == s - 1 and t.rstrip().endswith(";"):
            return s
    raise SystemExit(f"unbalanced block: {path}:{s}")


def resolve(path, start, end=None):
    if isinstance(start, int):
        s = start
        e = end if isinstance(end, int) else block_end(path, s)
    else:
        s = find(path, start)
        if end is None:
            e = block_end(path, s)
        elif isinstance(end, int):
            e = s + end - 1
        else:
            e = find(path, end, s)
    n = len(lines(path))
    if not (1 <= s <= e <= n):
        raise SystemExit(f"bad span {path}:{s}-{e} (file has {n} lines)")
    return s, e


def main() -> None:
    sys.path.insert(0, str(HERE))
    from queries_src import QUERIES

    show = "--show" in sys.argv
    out = []
    for q in QUERIES:
        rel = []
        for sp in q["spans"]:
            s, e = resolve(sp["path"], sp["start"], sp.get("end"))
            rel.append({"path": sp["path"], "start_line": s, "end_line": e, "grade": sp.get("g", 2)})
            if show:
                ls = lines(sp["path"])
                print(f"{q['id']} g{sp.get('g', 2)} {sp['path']}:{s}-{e}\n    | {ls[s-1].strip()[:110]}\n    | {ls[e-1].strip()[:110]}")
        out.append({"id": q["id"], "class": q["class"], "query": q["query"], "relevant": rel, "notes": q.get("notes", "")})
    with open(HERE / "queries.jsonl", "w") as f:
        for o in out:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")
    print(f"wrote {len(out)} queries", file=sys.stderr)


if __name__ == "__main__":
    main()
