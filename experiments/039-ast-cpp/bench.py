"""`ng ast` against ast-grep on every structural check there is: medians and ranges of wall, CPU and peak RSS, and equal output.

Usage: bench.py ROUNDS OUT.tsv SET[,SET...] NAME=COMMAND...    e.g. bench.py 10 out.tsv velox,cpp sg="ast-grep run" ng="ng ast"
  SET  juju otp iggy galaxy gravitino velox (021, 025, 036), t3code (the 17 rows of 003), cpp (cpp.jsonl, on velox)
Every round runs all commands of a check in a new random order. The first command is the one to compare with. Peak RSS comes
from three more runs, for the first command also without huge pages, its best case (031). Build the index first.
"""
import ctypes, json, os, random, shlex, statistics, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "021-heldout-sets"))
from repos import REPOS, set_dir  # noqa: E402

DATA = Path(os.environ.get("HELDOUT", HERE.parent / "_data" / "heldout"))
NULL = os.open("/dev/null", os.O_RDWR)


def checks(name):
    """(id, directory, subcommand, arguments without the subcommand)"""
    if name == "t3code":
        for line in (HERE.parent / "003-exact-structural-baselines/queries.tsv").read_text().splitlines():
            check, tool, _, args = line.split("\t")
            if tool == "sg":
                yield check, Path.home() / "proj/work/t3code", shlex.split(args)
        return
    file = HERE / "cpp.jsonl" if name == "cpp" else set_dir(name) / "structural.jsonl"
    repo = DATA / REPOS["velox" if name == "cpp" else name]["dir"]
    for check in map(json.loads, file.read_text().splitlines()):
        yield check["id"], repo, ["run", "-l", check["lang"], "-p", check["pattern"], "--json=stream", check["path"]]


def run(argv, cwd):
    os.chdir(cwd)
    start = time.perf_counter()
    pid = os.posix_spawnp(argv[0], argv, os.environ, file_actions=[(os.POSIX_SPAWN_DUP2, NULL, fd) for fd in (0, 1, 2)])
    usage = os.wait4(pid, 0)[2]
    return (time.perf_counter() - start) * 1e3, (usage.ru_utime + usage.ru_stime) * 1e3


def memory(argv, cwd):
    """Peak RSS in MiB, the median of three runs. GNU time starts them: a child of this process would have our own peak."""
    cells = []
    for _ in range(3):
        done = subprocess.run(["/usr/bin/time", "-q", "-f", "%M", "-o", "/dev/stderr", "--", "sh", "-c", 'exec "$@" 2> /dev/null', "sh", *argv],
                              cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        cells.append(int(done.stderr.split()[-1]) / 1024)
    return statistics.median(cells)


def output(argv, cwd):
    """Every match with its file, range, text and meta-variables, in any order of files, and the exit code."""
    args = argv if "--json=stream" in argv else [*argv, "--json=stream"]
    done = subprocess.run(args, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True)
    records = [json.loads(line) for line in done.stdout.splitlines()]
    for record in records:
        for field in ("labels", "note"):  # `ng` leaves out what only a rule's author needs
            record.pop(field, None)
    return done.returncode, sorted(json.dumps(record, sort_keys=True) for record in records)


rounds, out, sets = int(sys.argv[1]), Path(sys.argv[2]).resolve(), sys.argv[3].split(",")
names = {name: shlex.split(command) for name, _, command in (arg.partition("=") for arg in sys.argv[4:])}
rows = []
load = os.getloadavg()[0]
for name in sets:
    for check, cwd, args in checks(name):
        calls = {n: [*command, *args] for n, command in names.items()}
        results = {n: [] for n in names}
        for call in calls.values():
            run(call, cwd)
        for _ in range(rounds):
            for n in random.sample(list(names), len(names)):
                results[n].append(run(calls[n], cwd))
        peaks = {n: memory(call, cwd) for n, call in calls.items()}
        ctypes.CDLL(None).prctl(41, 1, 0, 0, 0)  # PR_SET_THP_DISABLE, which a child inherits
        small = memory(next(iter(calls.values())), cwd)
        ctypes.CDLL(None).prctl(41, 0, 0, 0, 0)
        rows.append((name, check, cwd, calls, results, peaks, small))
        print(check, *(f"{n} " + " / ".join(f"{statistics.median(c):.1f}" for c in zip(*r)) + f" / {peaks[n]:.1f}" for n, r in results.items()), sep="  ", flush=True)
load = f"{load:.1f} to {os.getloadavg()[0]:.1f}"

base = next(iter(names))
lines = ["\t".join(["set", "id", "matches", *(f"{n} {m}" for n in names for m in ("wall ms", "wall range", "CPU ms", "CPU range")), *(f"{n} MiB" for n in names), f"{base} MiB, no huge pages", *(f"{n} same" for n in names if n != base)])]
for name, check, cwd, calls, results, peaks, small in rows:
    found = {n: output(call, cwd) for n, call in calls.items()}
    cells = [f"{f(c):.1f}" if f else f"{min(c):.1f}-{max(c):.1f}" for n in names for c in zip(*results[n]) for f in (statistics.median, None)]
    lines.append("\t".join([name, check, str(len(found[base][1])), *cells, *(f"{peaks[n]:.1f}" for n in names), f"{small:.1f}", *("yes" if found[n] == found[base] else "NO" for n in names if n != base)]))
out.write_text("\n".join(lines) + "\n")

print(f"{rounds} rounds, load {load}")
for name in [*sets, "all"]:
    part = [r for r in rows if name in (r[0], "all")]
    for n in names:
        if n == base:
            continue
        total = [[sum(statistics.median(list(zip(*r[4][m]))[c]) for r in part) for c in (0, 1)] for m in (base, n)]
        lower = [sum(statistics.median(list(zip(*r[4][n]))[c]) < statistics.median(list(zip(*r[4][base]))[c]) for r in part) for c in (0, 1)]
        smaller, least = sum(r[5][n] < r[5][base] for r in part), sum(r[5][n] < r[6] for r in part)
        print(f"{name} {n}: {len(part)} checks, lower than {base} in wall {lower[0]}, CPU {lower[1]}, RSS {smaller} ({least} without huge pages); "
              f"wall {total[0][0]:.0f} -> {total[1][0]:.0f} ms, CPU {total[0][1]:.0f} -> {total[1][1]:.0f} ms")
print("different:", [line.split("\t")[1] for line in lines[1:] if "NO" in line.split("\t")] or "none")
