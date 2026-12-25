"""Which targets are younger than the training data of the model that writes the names. From experiments/bench:
    mise x -- uv run python ../051-agent-names/fresh.py > ../051-agent-names/results/fresh.json

The commit is the last one before November 2026, the month after the knowledge cutoff of Claude Opus 5.6. A query is
`file` when no grade-2 file existed at its path or under its name then, `lines` when at most half of the lines of its best target did, else `old`.
"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench"))
import t3  # noqa: E402

BEFORE = {
    "fair": "575579d68ac4bae09f8426a345d4a3eac1e90c67",
    "juju": "e262ecd18552e38e41ed13361eed1ec00f0f9bf9",
    "otp": "6ff996e64bc126401224e41f2a85e218ac279f31",
    "gravitino": "bb634defdc5663a8124be5fca1c8d9e52ac096ac",
    "velox": "2463cebd00d4ed2ae75b9cc9ce52ba3df4acb7bd",
}


def git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, errors="replace")


def ages(scope):
    root, _, queries = t3.scope_of(scope)
    if scope == "fair":
        root = t3.SOURCE  # has the history
    now, then = t3.scope_of(scope)[1], BEFORE[scope]
    names = {p.rsplit("/", 1)[-1]: p for p in git(root, "ls-tree", "-r", "--name-only", then).stdout.splitlines()}
    for q in t3.load_queries(queries):
        shares = []
        for t in (t for t in q["relevant"] if t["grade"] == 2):
            old = git(root, "show", f"{then}:{t['path']}")
            if old.returncode and (moved := names.get(t["path"].rsplit("/", 1)[-1])):
                old = git(root, "show", f"{then}:{moved}")
            if old.returncode:
                shares.append(None)
                continue
            lines = git(root, "show", f"{now}:{t['path']}").stdout.splitlines()[t["start_line"] - 1:t["end_line"]]
            known, lines = {x.strip() for x in old.stdout.splitlines()}, [x.strip() for x in lines if len(x.strip()) > 3]
            shares.append(sum(x in known for x in lines) / max(len(lines), 1))
        best = max((s for s in shares if s is not None), default=None)
        yield q["id"], "file" if best is None else "lines" if best <= 0.5 else "old"


if __name__ == "__main__":
    print(json.dumps({i: age for scope in BEFORE for i, age in ages(scope)}, indent=0))
