"""Does the model guess names, or does it remember the repository? From experiments/bench:
    mise x -- uv run python ../051-agent-names/probe.py       describes and names what is missing, writes probe.jsonl and names/names-opus-probe.jsonl

25 definitions from files added after October 2026 and 25 from files that existed before 2026-11-01, for each of four repositories. One call describes
the definition in the style of `nl-code`, another writes names and sees the description and the language only.
"""
import json
import random
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "bench"), str(HERE.parent / "021-heldout-sets")]
import names  # noqa: E402
from fresh import BEFORE  # noqa: E402
from repos import HELDOUT, REPOS, SKIP, files, is_generated, is_test, lines, units  # noqa: E402

N, MODEL = 25, "claude-opus-5-6"
DESCRIBE = """You get a definition from a code base. Write the question of a developer who needs this place and knows what it does, but not a single name in it.
One phrase of 10 to 20 words, no question mark. Do not use any identifier of the code, any part of one, or the name of the project. Use other words where you can. Examples from other code:
pick which download of Google's agent command-line tool fits the current OS and CPU, including alpine-style linux
loop run by every member of a fixed set of goroutines: take the next job, execute it, and stop all siblings once one of them fails
let API callers look up departures of one particular calendar day by key, or search them by line and operator
Answer with the phrase only."""


def draw(repo):
    root, ext = HELDOUT / REPOS[repo]["dir"], REPOS[repo]["ext"]
    git = lambda *a: subprocess.run(["git", "-C", str(root), *a], capture_output=True, text=True, check=True).stdout.splitlines()  # noqa: E731
    new = set(git("diff", "-M50%", "-l0", "--diff-filter=A", "--name-only", BEFORE[repo], REPOS[repo]["commit"]))
    old = set(git("ls-tree", "-r", "--name-only", BEFORE[repo]))
    rng = random.Random(f"51-{repo}")
    pool = [f for f in files(repo) if f.endswith(ext) and not SKIP.search(f) and not is_test(f)]
    rng.shuffle(pool)
    for age, known in (("new", new), ("old", old)):
        n = 0
        for f in pool:
            if n == N:
                break
            if f not in known or is_generated(repo, f):
                continue
            us = [u for u in units(repo, f) if u[4] - u[3] >= 5 and not (u[1] == "type" and u[4] - u[3] > 150)]
            if us:
                u, n = rng.choice(us), n + 1
                yield {"id": f"{repo}-{age}-{n:02}", "set": repo, "class": age, "relevant": [{"path": f, "start_line": u[2], "end_line": u[4], "grade": 2}]}


def main():
    path = HERE / "probe.jsonl"
    if not path.exists():
        drawn = [q for repo in ("juju", "otp", "gravitino", "velox") for q in draw(repo)]
        with tempfile.TemporaryDirectory() as cwd, ThreadPoolExecutor(6) as pool:
            def describe(q):
                t = q["relevant"][0]
                text = "\n".join(lines(q["set"], t["path"])[t["start_line"] - 1:t["end_line"]])[:12000]
                return names.ask(DESCRIBE, text, MODEL, cwd)["answer"]
            for q, text in zip(drawn, pool.map(describe, drawn)):
                q["query"] = text
        path.write_text("".join(json.dumps(q, ensure_ascii=False) + "\n" for q in drawn))
    asked = [json.loads(x) for x in path.read_text().splitlines()]
    names.run([(q["id"], q["class"], q["query"], names.LANGUAGE[q["set"]]) for q in asked], HERE / "names/names-opus-probe.jsonl", "names", MODEL)


if __name__ == "__main__":
    main()
