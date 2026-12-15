"""Probes for symbol queries, drawn from the definitions of the dump: `Type.member` and `name kind`. Writes _cache/037/probeask. From experiments/bench: $P/probes.py"""
import json
import random
import re
from collections import defaultdict
from pathlib import Path

from lab import CACHE, Repo

KINDS = {"class", "interface", "struct", "enum", "record", "trait", "type", "function", "method", "func", "def", "fn", "object", "module"}
SAY = {"func": "function", "def": "function", "fn": "function"}


def draw(name):
    r, rng = Repo(name), random.Random(name)
    by, where = defaultdict(lambda: defaultdict(list)), defaultdict(set)
    for f, (path, *_, defs) in enumerate(r.files):
        for d, line, fn in defs:
            by[f][d].append((line, fn))
            where[d].add(f)
    member, kind = [], []
    for f, names in by.items():
        text = None
        types = sorted((at[0][0], d) for d, at in names.items() if not at[0][1] and re.search("[a-z]", d) and d[0].isupper())
        for d, at in names.items():
            if len(d) < 4:
                continue
            line, fn = min(at)
            if fn and len(at) == 1 and len(types) == 1 and types[0][0] < line and types[0][1] != d and len(where[types[0][1]]) == 1:
                sep = "::" if r.files[f][0].endswith((".rs", ".cpp", ".cc", ".h", ".php", ".rb")) else "."
                member.append({"category": "member", "query": f"{types[0][1]}{sep}{d}", "targets": [{"path": r.paths[f], "start_line": line, "end_line": line, "grade": 2}]})
            if len(where[d]) <= 3 and re.search("[A-Z_]", d):
                if text is None:
                    text = (Path(r.root) / r.paths[f]).read_text(errors="replace").splitlines()
                said = [w for w in re.findall(r"[a-z]+", " ".join(text[line - 1 : line + 2]).split(d)[0]) if w in KINDS]
                if said:
                    word = SAY.get(said[-1], said[-1])
                    kind.append({"category": "kind", "query": rng.choice([f"{d} {word}", f"{word} {d}"]),
                                 "targets": [{"path": r.paths[g], "start_line": min(by[g][d])[0], "end_line": min(by[g][d])[0], "grade": 2} for g in where[d]]})
    n = 100 if name in ("t3code", "juju", "otp") else 10
    return [x for k in (member, kind) for x in rng.sample(k, min(n, len(k)))], r.root


if __name__ == "__main__":
    (CACHE / "probeask").mkdir(exist_ok=True)
    total = defaultdict(int)
    for d in sorted((CACHE / "dump").iterdir()):
        tasks, root = draw(d.name)
        for t in tasks:
            total[t["category"], d.name if d.name in ("t3code", "juju", "otp") else "semble"] += 1
        (CACHE / "probeask" / f"{d.name}.json").write_text(json.dumps({"root": root, "queries": [t["query"] for t in tasks], "tasks": tasks}))
    print(dict(total))
