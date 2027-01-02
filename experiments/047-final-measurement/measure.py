"""`ng grep` and `ng ast` against ripgrep and ast-grep, check by check: the same output, and wall, CPU and peak RSS with intervals.

Usage: measure.py OUT.json ROUNDS GROUP[,GROUP...] [ONLY_REGEX]      (through stage.sh, which sets the environment)
  GROUP  suite (the 79 rows of 003), juju otp iggy galaxy gravitino velox orchard flow (run.py of 023), cpp (039),
         moved (the table of 038 for -u, a hidden directory and absolute paths), walk (without an index)

Every round runs the competitor, the competitor without huge pages and `ng` in a new random order, each from a parent of 1 MB
(spawn.c). The verdict is the 95% bootstrap interval of the ratio of the medians, `ng` / competitor: won below 1, lost above 1,
a tie when 1 is in it. A check with an upper bound above 0.95 in any metric runs again for 30 rounds, and only the second run
counts, whatever it says: so a close win is tested as hard as a loss.
"""
import json, os, random, re, shlex, statistics, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
sys.path.insert(0, str(EXP / "021-heldout-sets"))
from repos import HELDOUT, REPOS, set_dir  # noqa: E402

NG, SPAWN = os.environ["NG"], os.environ["SPAWN"]
T3 = Path.home() / "proj/work/t3code"
METRICS = ("wall", "cpu", "rss")
MOVED = ["-u import", "-u -F Effect.gen", "--no-ignore -F Effect.gen", "-u --files", "-uu import", "-uu -F 'yield*'", "-uuu -F Effect.gen",
         "-uuu -F zvec_never", "-F Effect.gen .repos", "name .github", f"-F Effect.gen {T3}", f"-F ProviderService {T3}/apps", f"--files {T3}"]
WALK = ["import", "--hidden -F Effect.gen", "-F zvec_never", "--files", "--hidden --files"]


def checks(group):
    """(id, tool, directory, arguments, variables of `ng`)"""
    if group == "suite":
        for line in (EXP / "003-exact-structural-baselines/queries.tsv").read_text().splitlines()[1:]:
            check, tool, _, args = line.split("\t")
            yield check, tool, T3, shlex.split(args), {}
    elif group in ("moved", "walk"):
        for args in MOVED if group == "moved" else WALK:
            yield args.replace(str(T3), "/abs/t3code"), "rg", T3, shlex.split(args), {"NG_NO_INDEX": "1"} if group == "walk" else {}
    else:
        repo = HELDOUT / REPOS["velox" if group == "cpp" else group]["dir"]
        if group != "cpp":
            for c in map(json.loads, (set_dir(group) / "exact.jsonl").read_text().splitlines()):
                yield c["id"], "rg", repo, [*c["flags"], "-e", c["pattern"], c["path"]], {}
        for c in map(json.loads, (EXP / "039-ast-cpp/cpp.jsonl" if group == "cpp" else set_dir(group) / "structural.jsonl").read_text().splitlines()):
            yield c["id"], "sg", repo, ["run", "-l", c["lang"], "-p", c["pattern"], c["path"]], {}


def grep_json(stdout, ripgrep):
    # Only ripgrep prints a final summary (including elapsed_total). Keep an unexpected one from ng.
    lines = stdout.splitlines(keepends=True)
    if ripgrep and lines and json.loads(lines[-1])["type"] == "summary":
        lines.pop()
    for i, line in enumerate(lines):
        if b'"elapsed"' in line and json.loads(line)["type"] == "end":
            # Mask the flat duration object, keeping every other byte for --sort path.
            lines[i] = re.sub(rb'"elapsed":\s*\{[^}]*\}', b'"elapsed":{}', line)
    return b"".join(lines)


def statuses(group, check, tool):
    # The C++ suite deliberately includes one invalid structural pattern.
    return (8,) if (group, check, tool) == ("cpp", "cpp-06", "sg") else (0, 1)


def search(argv, cwd, env=None, allowed=(0, 1)):
    result = subprocess.run(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, capture_output=True)
    if result.returncode not in allowed:
        raise RuntimeError((argv, "unexpected exit", result.returncode, result.stderr[:300]))
    structural = argv[0] == "ast-grep" or argv[1] == "ast"
    if not structural and "--json" in argv:
        result.stdout = grep_json(result.stdout, argv[0] == "rg")
    return result


def output(argv, cwd, env, tool, allowed):
    """rg: the sorted lines. sg: every record with all of its fields, sorted. And the exit code."""
    done = search(argv, cwd, env, allowed)
    if tool == "rg":
        return done.returncode, sorted(done.stdout.split(b"\n"))
    return done.returncode, sorted(json.dumps(json.loads(line), sort_keys=True) for line in done.stdout.splitlines())


def same(tool, args, cwd, env, allowed):
    base, ng = (["rg", "-n", *args], [NG, "grep", *args]) if tool == "rg" else (["ast-grep", *args, "--json=stream"], [NG, "ast", *args, "--json=stream"])
    a, b = output(base, cwd, env, tool, allowed), output(ng, cwd, env, tool, allowed)
    matches = len(a[1]) - (tool == "rg")  # the last line ends with \n
    ordered = None
    if tool == "rg":  # in one order the two can be compared byte for byte
        ordered = [search([*c, "--sort", "path", *args], cwd, env) for c in (base[:2], ng[:2])]
        if [o.returncode for o in ordered] != [a[0], b[0]]:
            raise RuntimeError(("sorted search failed", args, [o.returncode for o in ordered]))
        ordered = ordered[0].stdout == ordered[1].stdout
    return {"matches": matches, "same": a == b, "bytes_sorted_by_path": ordered}, a[0]


def rounds_of(n, tool, args, cwd, env, expected):
    base = ["rg", "-n", *args] if tool == "rg" else ["ast-grep", *args]
    calls = {"base": [SPAWN, *base], "plain": [SPAWN, "-n", *base], "ng": [SPAWN, NG, "grep" if tool == "rg" else "ast", *args]}
    samples = {name: [] for name in calls}
    for i in range(-1, n):
        for name in random.sample(list(calls), 3):
            wall, cpu, rss, code = subprocess.run(calls[name], cwd=cwd, env=env, stdout=subprocess.PIPE, text=True, check=True).stdout.split()
            if int(code) != expected:
                raise RuntimeError((name, args, "exit", code, "expected", expected))
            if i >= 0:
                samples[name].append([float(wall), float(cpu), int(rss) / 1024])
    return samples


def ratio(base, ng):
    """The ratio of the medians, and its interval."""
    rng = random.Random(47)
    pick = lambda xs: statistics.median(rng.choices(xs, k=len(xs)))  # noqa: E731
    draws = sorted(pick(ng) / pick(base) for _ in range(2000))
    return statistics.median(ng) / statistics.median(base), draws[49], draws[1950]


def compare(samples):
    """Against the competitor as it runs, and its memory against the run without huge pages too."""
    column = lambda name, i: [row[i] for row in samples[name]]  # noqa: E731
    out = {m: ratio(column("base", i), column("ng", i)) for i, m in enumerate(METRICS)}
    out |= {f"{m} plain": ratio(column("plain", i), column("ng", i)) for i, m in enumerate(METRICS)}
    return out


def main():
    out, n, groups, only = Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3].split(","), re.compile(sys.argv[4] if len(sys.argv) > 4 else "")
    rows, start = [], os.getloadavg()
    for group in groups:
        for check, tool, cwd, args, extra in checks(group):
            if not only.search(check):
                continue
            env = {**os.environ, **extra}
            verdict, expected = same(tool, args, cwd, env, statuses(group, check, tool))
            row = {"group": group, "id": check, "tool": tool, "args": args, **verdict}
            samples, row["first"] = rounds_of(n, tool, args, cwd, env, expected), None
            ratios = compare(samples)
            if n < 30 and max(r[2] for r in ratios.values()) > 0.95:
                row["first"] = {"ratios": ratios, "samples": samples}
                samples = rounds_of(30, tool, args, cwd, env, expected)
                ratios = compare(samples)
            row |= {"ratios": ratios, "samples": samples, "rounds": len(samples["ng"])}
            rows.append(row)
            cells = "  ".join(f"{m} {r:.2f} [{lo:.2f} {hi:.2f}]{'' if hi < 1 else ' TIE' if lo <= 1 else ' LOST'}" for m, (r, lo, hi) in ratios.items() if m in (*METRICS, "rss plain"))
            print(f"{check:14} same {row['same']} {row['bytes_sorted_by_path']}  n={row['rounds']}  {cells}", flush=True)
            out.write_text(json.dumps({"load": [start, os.getloadavg()], "rows": rows}) + "\n")
    if not rows or not all(row["same"] and row["bytes_sorted_by_path"] is not False for row in rows):
        sys.exit("Missing or different search results")


if __name__ == "__main__":
    main()
