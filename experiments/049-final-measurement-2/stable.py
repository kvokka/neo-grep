"""`ng ast --json=stream` against ast-grep byte for byte, where ast-grep itself gives the same bytes every time; no timing.

Usage: stable.py RUNS GROUP[,GROUP...]      (through stage.sh of 047; the groups are those of its measure.py)
The threads of ast-grep decide the order of the files, and a hash map that of the keys of `metaVariables`. So every check is
compared at the strictest of three levels at which RUNS runs of ast-grep agree:
  bytes    the whole output
  files    the lines of every file, in their order
  records  the same with the keys of every object sorted; lists, so `labels` too, keep their order
"""
import json, sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "047-final-measurement"))
import measure  # noqa: E402


def run(argv, cwd, allowed):
    done = measure.search([*argv, "--json=stream"], cwd, allowed=allowed)
    return done.returncode, done.stdout


def files(done, record=lambda line, _: line):
    by = {}
    for line in done[1].splitlines():
        parsed = json.loads(line)
        by.setdefault(parsed["file"], []).append(record(line, parsed))
    return done[0], by


LEVELS = {"bytes": lambda done: done, "files": files, "records": lambda done: files(done, lambda _, parsed: json.dumps(parsed, sort_keys=True))}
total = Counter()
for group in sys.argv[2].split(","):
    for check, tool, cwd, args, _ in measure.checks(group):
        if tool != "sg":
            continue
        allowed = measure.statuses(group, check, tool)
        theirs, ours = ([run([*command, *args], cwd, allowed) for _ in range(int(sys.argv[1]))] for command in (["ast-grep"], [measure.NG, "ast"]))
        for level, view in LEVELS.items():
            first = view(theirs[0])
            if all(view(r) == first for r in theirs):
                verdict = "equal" if all(view(r) == first for r in ours) else "DIFFERENT"
                break
        else:
            level, verdict = "none", "ast-grep differs from itself"
        total[level, verdict] += 1
        print(group, check, level, verdict, len(first[1]), flush=True)
for key, n in sorted(total.items()):
    print("total", *key, n)
if not total or any(verdict == "DIFFERENT" for _, verdict in total):
    sys.exit("Missing or different structural results")
