"""Questions in natural language with a known answer, from the dev repositories only: the first sentence of the comment of a definition, asked to a
copy of the tree from which this comment is removed. Writes _cache/035/trees/REPO and _cache/035/probeask/REPO.json.
From experiments/bench: mise x -- uv run --with numpy --with scipy python ../035-nl-code-recall/probes.py
"""
import json
import random
import re
import shutil
import sys
from pathlib import Path

from lab import CACHE, Repo, t3

LINE = re.compile(r"^\s*(///?!?|#+|--+\|?|\*|/\*\*?|;+|%+|\"\"\"|\{-\|?)(?!\[)")
ATTRIBUTE = re.compile(r"^\s*(@\w|#\[|\[\w)")
CODE = re.compile(r"[a-z0-9][A-Z]|_|`|::|\(\)|->|=|\{|\}|<|>|https?:|@|\\|\w\.\w")
STOP = set("a an and are as at be by do does for from has have how if in is it its not of on or the to was what when where which who why with this that into "
           "return returns get gets set sets given then than can will should used use uses using each all any".split())
prefix = lambda w: w[:5]  # noqa: E731


def comment_of(lines, at):
    """First and last + 1 line of the comment that belongs to the definition at line `at` (from 0), and its text."""
    a = at
    while a > 0 and ATTRIBUTE.match(lines[a - 1]):
        a -= 1
    b = a
    while a > 0 and LINE.match(lines[a - 1]) and not re.match(r"^\s*#(include|define|if|end|el|un|pragma)", lines[a - 1]):
        a -= 1
    if a < b:
        return a, b, lines[a:b]
    for start in range(at + 1, min(at + 8, len(lines))):
        if m := re.match(r'^\s*[rR]?("""|\'\'\')', lines[start]):
            for end in range(start, min(start + 80, len(lines))):
                if lines[end].count(m[1]) >= (2 if end == start else 1):
                    return start, end + 1, lines[start : end + 1]
            return None
        if lines[start - 1].rstrip().endswith(":"):
            return None
    return None


def sentence(comment):
    out = []
    for line in comment:
        line = re.sub(r"^\s*(///?!?|#+|--+\|?|\*(?!/)|/\*\*?|;+|%+|\{-\|?)\s?", "", line)
        line = re.sub(r"\*/|-\}|\"\"\"|'''|</?\w+/?>", "", line).strip()
        if not line and out:
            break
        if re.match(r"^(@\w|:\w+|\\\w)", line):
            break
        if line:
            out.append(line)
    return re.split(r"(?<=[.!?])\s+(?=[A-Z])", " ".join(out))[0].strip(" .")


def probes(name, count):
    r, rng, found = Repo(name), random.Random(name), []
    held = set()
    if name == "t3code":
        held = {x["path"] for q in t3.load_queries() for x in q["relevant"]}  # the targets of the labelled queries keep their comments
    everything = []
    for f, (path, *_, defs) in enumerate(r.files):
        if not defs or path in held or re.search(r"(^|[/_.-])(tests?|testing|specs?|vendor|generated|examples?)([/_.-]|$)", path.lower()):
            continue
        text = (Path(r.root) / path).read_text(errors="replace")
        everything.append(text)
        lines, seen = text.split("\n"), set()
        for d, line, _ in defs:
            c = comment_of(lines, line - 1) if line <= len(lines) else None
            if c is None or c[0] in seen:
                continue
            seen.add(c[0])
            q = sentence(c[2])
            words = re.findall(r"[A-Za-z]+", q)
            if 7 <= len(words) <= 30 and not CODE.search(q) and q.isascii() and len(set(words)) > 5:
                found.append((path, line, c[0], c[1], q, d))
    rng.shuffle(found)
    whole, taken, by_file = " ".join(re.sub(r"[\s*/#]+", " ", t) for t in everything), [], {}
    for x in found:
        if len(taken) < count and x[4] not in {t[4] for t in taken} and whole.count(re.sub(r"[\s*/#]+", " ", x[4])) <= 1:
            taken.append(x)
            by_file.setdefault(x[0], []).append(x)
    if len(taken) < 4:
        return 0
    tree = CACHE / "trees" / name
    shutil.rmtree(tree, ignore_errors=True)
    for path in r.paths:
        (tree / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(Path(r.root) / path, tree / path)
    (tree / ".git").mkdir(exist_ok=True)  # only to mark the root
    tasks = []
    for path, xs in by_file.items():
        lines = (Path(r.root) / path).read_text(errors="replace").split("\n")
        gone = sorted({i for x in xs for i in range(x[2], x[3])})
        (tree / path).write_text("\n".join(x for i, x in enumerate(lines) if i not in set(gone)))
        for _, line, _, _, q, d in xs:
            at = line - sum(i < line - 1 for i in gone)
            body = [x for i, x in enumerate(lines) if i not in set(gone)][at - 1 : at + 29]
            have = {prefix(w.lower()) for w in re.findall(r"[A-Z]?[a-z]+|[A-Z]+", path + " " + " ".join(body))}
            said = {prefix(w.lower()) for w in re.findall(r"[A-Za-z]+", q) if w.lower() not in STOP and len(w) > 2}
            tasks.append({"query": q, "name": d, "overlap": round(len(said & have) / max(len(said), 1), 3),
                          "targets": [{"path": path, "start_line": at, "end_line": at, "grade": 2}]})
    ask = CACHE / ("probeaskwhole" if name.startswith("whole") else "probeask")
    ask.mkdir(exist_ok=True)
    (ask / f"{name}.json").write_text(json.dumps({"root": str(tree), "queries": [t["query"] for t in tasks], "tasks": tasks}))
    return len(tasks)


if __name__ == "__main__":
    assert sentence(["/** Opens the door. Then", " * walks."]) == "Opens the door"
    assert comment_of(["x", "// a", "// b", "@Foo", "def y():"], 4)[:2] == (1, 3)
    # `whole`: the larger dev repositories from their root, where files are lost; their dump needs no queries (askwhole).
    which = sys.argv[1:] or sorted(d.name for d in (CACHE / "dump").iterdir())
    for name in which:
        print(name, probes(name, 600 if name == "t3code" else 250 if name.startswith("whole") else 60), flush=True)
