"""A blind check of queries and labels. `judge.py ask` writes _cache/052/judge/PART.txt: for 40 random queries a target of grade 2 mixed with the unlabelled
first 3 results of every system. `judge.py read` compares the verdicts PART.out with the labels: results/judge.txt."""
import json
import re
import sys

import numpy as np
from lab import CACHE, t3
from ranking import cases, current, order

PARTS, HOME = 4, CACHE / "judge"
SYSTEMS = ("edge", "denserepr", "lateon", "qwen", "reranker")


def labelled(hit, q):
    return any(hit["path"] == s["path"] and hit["start_line"] <= s["end_line"] and s["start_line"] <= hit["end_line"] for s in q["relevant"])


def ask():
    HOME.mkdir(exist_ok=True)
    random, C, key, number = np.random.default_rng(52), cases("pool"), {}, 0
    now = [[dict(zip(("path", "start_line", "end_line"), h)) for h in hits] for hits in current()]
    texts = [[] for _ in range(PARTS)]
    for n, at in enumerate(random.permutation(len(C))[:40]):
        o, items = C[at], {}
        q = o["q"]
        for name, hits in (("ng", now[at]), *((m, order(o, model=m, inner="model")) for m in SYSTEMS)):
            for h in hits[:3]:
                if not labelled(h, q):
                    items.setdefault((h["path"], h["start_line"], h["end_line"]), []).append(name)
        # Two systems can show parts of one place: the longer one is judged.
        best = random.choice([s for s in q["relevant"] if s["grade"] == 2])
        items[best["path"], best["start_line"], best["end_line"]] = ["target"]
        out = texts[n % PARTS]
        root = t3.scope_of(o["tree"])[0]
        out.append(f"# QUERY: {q['query'].strip()}\n(repository: {root})\n")
        rows = list(items.items())
        for i in random.permutation(len(rows)):
            (path, a, b), who = rows[i]
            number += 1
            key[number] = {"id": q["id"], "tree": o["tree"], "who": who, "place": [path, a, b]}
            lines = (root / path).read_text(errors="replace").split("\n")[a - 1 : b]
            shown = [f"{a + k}: {line[:160]}" for k, line in enumerate(lines) if line.strip()][:30]
            out.append(f"## [{number}] {path}:{a}-{b}{' (excerpt)' if len(lines) > 30 else ''}\n" + "\n".join(shown) + "\n")
    for n, text in enumerate(texts):
        (HOME / f"{n}.txt").write_text("\n".join(text))
    (CACHE / "judge-key.json").write_text(json.dumps(key))
    print(number, "candidates in", PARTS, "files")


def read():
    key, grade = json.loads((CACHE / "judge-key.json").read_text()), {}
    for n in range(PARTS):
        for line in (HOME / f"{n}.out").read_text().splitlines():
            if m := re.match(r"\s*\[?(\d+)\]?\s+([012])\b", line):
                grade[m[1]] = int(m[2])
    assert set(grade) == set(key), sorted(set(key) ^ set(grade))[:9]
    targets = [grade[n] for n, k in key.items() if k["who"] == ["target"]]
    print(f"{len(targets)} targets of grade 2, blind: grade 2 {targets.count(2)}, 1 {targets.count(1)}, 0 {targets.count(0)}")
    other = {n: k for n, k in key.items() if k["who"] != ["target"]}
    print(f"{len(other)} unlabelled results: grade 2 {sum(grade[n] == 2 for n in other)}, 1 {sum(grade[n] == 1 for n in other)}, 0 {sum(grade[n] == 0 for n in other)}")
    print(f"queries with an unlabelled result of grade 2: {len({k['id'] for n, k in other.items() if grade[n] == 2})} of {len(targets)}, of grade 1 or 2: {len({k['id'] for n, k in other.items() if grade[n]})}")
    for who in ("ng", *SYSTEMS):
        own = [grade[n] for n, k in other.items() if who in k["who"]]
        print(f"  {who}: {len(own)} unlabelled in the first 3, grade 2 {own.count(2)}, grade 1 {own.count(1)}")


if __name__ == "__main__":
    {"ask": ask, "read": read}[sys.argv[1]]()
