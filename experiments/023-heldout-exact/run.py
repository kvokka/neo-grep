"""`ng grep` and `ng ast` against ripgrep and ast-grep on held-out repositories: equal output, CPU, wall, peak RSS.

Usage: uv run run.py NG_BINARY [juju otp iggy galaxy gravitino velox orchard flow]  (default: juju otp; run `ng index` in each repository first)
"""
import json, os, resource, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "021-heldout-sets"))
from repos import HELDOUT, REPOS, set_dir  # noqa: E402


def run(cmd, cwd):
    """Output, wall ms, CPU ms and peak RSS in MB of the fastest of three runs. The RSS comes from GNU time in a fourth run: a child of this process starts with our own."""
    with tempfile.NamedTemporaryFile("r") as rss:
        timed = subprocess.run(["/usr/bin/time", "-f", "%M", "-o", rss.name, *cmd], cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        if timed.returncode not in (0, 1):
            raise RuntimeError((cmd, timed.returncode, timed.stderr[:300]))
        peak = int(rss.read().split()[-1]) / 1024  # "Command exited with non-zero status 1" comes first when nothing matches
    best = None
    for _ in range(3):
        before, start = resource.getrusage(resource.RUSAGE_CHILDREN), time.perf_counter()
        result = subprocess.run(cmd, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True)
        if result.returncode != timed.returncode:
            raise RuntimeError((cmd, result.returncode, result.stderr[:300]))
        out = result.stdout
        wall, after = (time.perf_counter() - start) * 1e3, resource.getrusage(resource.RUSAGE_CHILDREN)
        cpu = (after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime) * 1e3
        if best is None or wall < best[1]:
            best = (out, wall, cpu, peak)
    return (*best, timed.returncode)


def ast_key(out):
    keys = []
    for line in out.splitlines():
        m = json.loads(line)
        s, e = m["range"]["start"], m["range"]["end"]
        keys.append((m["file"].removeprefix("./"), s["line"], s["column"], e["line"], e["column"]))
    return sorted(keys)


def main(ng, names):
    rows, different = [], []
    for name in names:
        repo = HELDOUT / REPOS[name]["dir"]
        for check in map(json.loads, (set_dir(name) / "exact.jsonl").read_text().splitlines()):
            args = [*check["flags"], "-e", check["pattern"], check["path"]]
            base, cand = run(["rg", "-n", *args], repo), run([ng, "grep", *args], repo)
            same = base[4] == cand[4] and sorted(base[0].splitlines()) == sorted(cand[0].splitlines())
            rows.append(("grep", check["id"], same, base[1], cand[1], base[2], cand[2], base[3], cand[3]))
        for check in map(json.loads, (set_dir(name) / "structural.jsonl").read_text().splitlines()):
            args = ["run", "-l", check["lang"], "-p", check["pattern"], "--json=stream", check["path"]]
            base, cand = run(["ast-grep", *args], repo), run([ng, "ast", *args], repo)
            same = base[4] == cand[4] and ast_key(base[0]) == ast_key(cand[0])
            rows.append(("ast", check["id"], same, base[1], cand[1], base[2], cand[2], base[3], cand[3]))
    print("tool\tid\tsame\tbase ms\tng ms\tbase cpu\tng cpu\tbase MB\tng MB")
    for tool, check, same, bw, cw, bc, cc, bm, cm in rows:
        print(f"{tool}\t{check}\t{'yes' if same else 'NO'}\t{bw:.1f}\t{cw:.1f}\t{bc:.1f}\t{cc:.1f}\t{bm:.0f}\t{cm:.0f}")
        if not same:
            different.append(check)
    for tool in ("grep", "ast"):
        part = [r for r in rows if r[0] == tool]
        print(f"{tool}: {sum(r[2] for r in part)}/{len(part)} same, wall lower on {sum(r[4] < r[3] for r in part)}, "
              f"CPU lower on {sum(r[6] < r[5] for r in part)}; total wall {sum(r[3] for r in part):.0f} -> "
              f"{sum(r[4] for r in part):.0f} ms, total CPU {sum(r[5] for r in part):.0f} -> {sum(r[6] for r in part):.0f} ms, "
              f"peak RSS lower on {sum(r[8] < r[7] for r in part)}, largest {max(r[7] for r in part):.0f} -> {max(r[8] for r in part):.0f} MB")
    sys.exit(1 if different else 0)


main(os.path.abspath(sys.argv[1]), sys.argv[2:] or ["juju", "otp"])
