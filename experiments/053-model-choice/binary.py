"""Binaries on the queries of a set: binary.py OUT SET,SET BIN... Writes `measure` per query and binary. SET: `open` (what tuning may read),
`rest` (the test halves of semble and t3code), `closed` (iggy, galaxy, orchard, flow: once, for a frozen recipe). Prints no query."""
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import CLOSED, EXP, OWN, measure, t3, tasks


def asked(name):
    if name == "open":
        yield from sorted(tasks(), key=lambda t: t[1])
    elif name == "rest":
        yield from tasks("test", ("t3code",))
    else:
        for s in CLOSED:
            root, _, path = t3.scope_of(s)
            for q in t3.load_queries(path):
                yield s, s, q["class"], q["query"], q["relevant"], q["id"], root


def hits(exe, listed):
    env = {**os.environ, "NG_INDEX_DIR": str(OWN / f"idx/{exe.name}"), "NG_AUTO_INDEX": "0"}
    for root in dict.fromkeys(t[6] for t in listed):
        subprocess.run([exe, "index"], cwd=root, env=env, check=True, capture_output=True)

    def ask(t):
        out = subprocess.run([exe, "search", "--json", "-k", "10", "--", t[3]], cwd=t[6], env=env, capture_output=True, text=True, check=True)
        return [json.loads(x) for x in out.stdout.splitlines()]

    with ThreadPoolExecutor(4) as pool:
        return list(pool.map(ask, listed))


if __name__ == "__main__":
    out, sets, *binaries = sys.argv[1:]
    rows = []
    for name in sets.split(","):
        listed = list(asked(name))
        found = {b: hits(Path(b).resolve(), listed) for b in binaries}
        for i, t in enumerate(listed):
            rows.append({"set": t[0], "repo": t[1], "class": t[2], "id": t[5], "rows": {Path(b).name: measure(t[0], found[b][i], t[4]) for b in binaries}})
    Path(out).write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(len(rows), "queries")
