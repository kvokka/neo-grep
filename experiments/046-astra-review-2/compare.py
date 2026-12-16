"""The search of `ng mcp` and the indexed `ng search` against a search without any index, while the trees change.

    mise x -- cargo build --release
    mise x -- python experiments/046-astra-review-2/compare.py [SEEDS] [BINARY]

One server per seed searches two repositories, a directory in one of them and all hidden directories in turns. Between
the rounds files and directories are edited, renamed, replaced by links, pipes or each other, and ignore rules change.
"""

import json
import os
import random
import select
import shutil
import subprocess as sp
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORDS = "walrus badger ocelot weasel heron magpie".split()
DIRS = [
    ".", "src", "src/web", "src/.config", ".github", ".github/workflows", ".github/.cache", ".claude/skills", ".tools",
    ".claude/worktrees/copy", ".claude/worktrees/copy/.github", "src/.claude/worktrees/copy", ".hg", "gen",
]  # fmt: skip
NAMES = ["a.py", "b.py", "c.md", "Cargo.lock", "d.min.js", ".e.toml", "skipped.lua"]
RULES = ["*.lua", "gen/", "b.py", "!.claude/", "!.tools/", "!.github/", "!.hg/", ".config/", "!*.lua", "c.*"]
ROUNDS, SCOPES = 25, [(0, ".", False), (1, ".", False), (0, "src", False), (0, ".", True), (0, ".claude", False)]


def content(rng):
    word = rng.choice(WORDS)
    large = "x = 1\n" * 170_000 if rng.random() < 0.05 else ""
    return f"def {word}_{rng.randrange(9)}():\n    return '{rng.choice(WORDS)}'\n{large}"


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def remove(path):
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    else:
        path.unlink(missing_ok=True)


def change(rng, repo, outside):
    """Changes something in `repo` and returns what."""
    below = [path for path in repo.rglob("*") if ".git" not in path.relative_to(repo).parts]
    files = [p for p in below if p.is_file() and not p.is_symlink() and "ignore" not in p.name]
    dirs = [p for p in below if p.is_dir() and not p.is_symlink()]
    kind = rng.choice(["edit", "add", "delete", "rename", "rename dir", "rules", "link", "link file", "pipe", "file", "dir"])
    path = rng.choice(dirs if kind in ("rename dir", "link", "file") else files) if files and dirs else None
    if kind in ("add", "dir") or path is None:
        directory = repo / rng.choice(DIRS)
        path = directory / (f"new{rng.randrange(9)}" if kind == "dir" else "") / rng.choice(NAMES)
        # What is in its place by now can be a link out of the repository, or a pipe that blocks the one who writes to it.
        there = next(up for up in [path, *path.parents] if os.path.lexists(up))
        if there.resolve() == there and (there.is_dir() or there == path and there.is_file()):
            put(path, content(rng))
    elif kind == "edit":
        path.write_text(content(rng))
    elif kind == "delete":
        path.unlink()
    elif kind.startswith("rename"):
        target = path.with_name(f"moved{rng.randrange(99)}{path.suffix}")
        if not os.path.lexists(target):
            path.rename(target)
    elif kind == "rules":
        where = repo / rng.choice([".gitignore", ".ignore", "src/.gitignore"])
        if where.parent.is_dir():
            put(where, "\n".join(rng.sample(RULES, 4)) + "\n")
    else:
        remove(path)
        if kind == "link":  # to a tree outside, or to one inside
            path.symlink_to(rng.choice([outside, repo / "src"]))
        elif kind == "link file":
            path.symlink_to(outside / "a.py")
        elif kind == "pipe":
            os.mkfifo(path)
        else:
            path.write_text(content(rng))
    return kind


class Server:
    def __init__(self, ng, cwd, env):
        self.process = sp.Popen([ng, "mcp"], cwd=cwd, env=env, stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.DEVNULL)

    def search(self, query, path, hidden):
        arguments = {"query": query, "path": str(path), "k": 10, "hidden": hidden}
        params = {"name": "search", "arguments": arguments}
        message = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params}
        self.process.stdin.write(json.dumps(message).encode() + b"\n")
        self.process.stdin.flush()
        if not select.select([self.process.stdout], [], [], 10)[0]:
            return "blocked"
        text = json.loads(self.process.stdout.readline())["result"]["content"][0]["text"]
        return "" if text == "No matches" else text


def cli(ng, query, path, hidden, env):
    args = [ng, "search", "-k10", *["--hidden"] * hidden, query, path]
    try:
        out = sp.run(args, env=env, stdin=sp.DEVNULL, capture_output=True, text=True, timeout=10, check=False)
    except sp.TimeoutExpired:
        return "blocked"
    return out.stdout


def compare(ng, seed, totals):
    rng = random.Random(seed)
    with tempfile.TemporaryDirectory() as work:
        work = Path(work).resolve()
        env = {**os.environ, "HOME": str(work), "NG_INDEX_DIR": str(work / "cache"), "NG_AUTO_INDEX": "0"}
        env.pop("NG_NO_INDEX", None)
        repos, outside = [work / "one", work / "two"], work / "outside"
        put(outside / "a.py", "".join(f"def {word}_outside(): pass\n" for word in WORDS))
        for repo in repos:
            (repo / ".git").mkdir(parents=True)
            put(repo / ".gitignore", "\n".join(rng.sample(RULES, 4)) + "\n")
            for directory in DIRS:
                for name in rng.sample(NAMES, 4):
                    put(repo / directory / name, content(rng))

        def index():
            # Old enough for the index to vouch for them: otherwise it reads every file again and hides what it kept wrong.
            for path in [work, *work.rglob("*")]:
                os.utime(path, (1, 1), follow_symlinks=False)
            time.sleep(0.05)
            for repo, directory, hidden in SCOPES:
                if (repos[repo] / directory).is_dir():
                    args = [ng, "index", *["--hidden"] * hidden, repos[repo] / directory]
                    sp.run(args, env=env, check=True, capture_output=True, stdin=sp.DEVNULL)

        index()
        server, done = Server(ng, repos[0], env), []
        for round_ in range(ROUNDS):
            if round_:
                done = [change(rng, rng.choice(repos), outside) for _ in range(rng.choice([1, 1, 1, 3]))]
                if rng.random() < 0.15:
                    index()
                    done.append("index")
            for repo, directory, hidden in SCOPES:
                path = repos[repo] / directory
                if not path.is_dir():
                    continue
                query = rng.choice([*WORDS, "who returns the walrus", "def badger heron"])
                expected = cli(ng, query, path, hidden, env | {"NG_NO_INDEX": "1"})
                for what, got in [("server", server.search(query, path, hidden)), ("process", cli(ng, query, path, hidden, env))]:
                    totals[what] += 1
                    if got != expected:
                        totals[f"{what} different"] += 1
                        print(f"seed {seed} round {round_} {what} {directory} hidden={hidden} {query!r} after {done}")
                    if got == "blocked":
                        server.process.kill()
                        totals["blocked"] += 1
                        return
            totals.update(done)
        server.process.stdin.close()
        server.process.wait(timeout=10)


totals = Counter()
for seed in range(int(sys.argv[1]) if len(sys.argv) > 1 else 20):
    compare(sys.argv[2] if len(sys.argv) > 2 else str(ROOT / "target/release/ng"), seed, totals)
print(dict(totals))
