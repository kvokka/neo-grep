"""Wall, CPU and peak RSS of one search per process, the variants in turn. From experiments/bench, alone on the machine:
    flock HEAVY.LOCK mise x -- uv run --with numpy python ../051-agent-names/cost.py ROUNDS SET...
main: the binary of main with the question; frozen: the new binary with the question; +names: with the names; line: main with both in one line.
Every variant searches the same index. Half of the queries are `nl-code`, the others are of the other classes.
"""
import os
import subprocess
import sys

from lab import CACHE, EXP, MAIN, answers, ask_with, json, np, t3, tasks

NG, SPAWN = os.environ.get("NG_FROZEN", str(EXP / "_cache/ng-frozen")), CACHE / "spawn"
RIVALS = "rivals" in sys.argv


def spawn(cmd, cwd, env):
    wall, cpu, rss, code = subprocess.run([SPAWN, *cmd], cwd=cwd, env=env, capture_output=True, text=True).stdout.split()
    assert int(code) == 0, (cmd[0], code)
    return float(wall), float(cpu), int(rss) / 1024


def main(rounds, sets):
    subprocess.run(["cc", "-O2", "-o", SPAWN, EXP / "047-final-measurement/spawn.c"], check=True)
    env = {**os.environ, "NG_INDEX_DIR": str(CACHE / "index"), "NG_AUTO_INDEX": "0", "SEMBLE_CACHE_LOCATION": str(CACHE / "semble")}
    out = {}
    for s in sets:
        ts = [t for t in tasks(s) if not t["query"].startswith("-")]
        nl, other = [t for t in ts if t["class"] == "nl-code"][:15], [t for t in ts if t["class"] != "nl-code"][::7][:15]
        runs = {}
        for n in range(rounds + 1):  # the first round warms the page cache
            for t in nl + other:
                q, names = ask_with("list", t)
                line = ask_with("line", t)[0]
                cmds = {"main": [MAIN, "search", "--", q], "frozen": [NG, "search", "--", q],
                        "+names": [NG, "search", "--names", names, "--", q], "line": [MAIN, "search", "--", line]}
                order = list(cmds)[n % 4:] + list(cmds)[:n % 4]
                for v in order:
                    got = spawn(cmds[v], t["root"], env)
                    if n:
                        runs.setdefault(v, {}).setdefault(t["id"], []).append(got)
        table = {v: np.array([np.median(x, 0) for x in by.values()]) for v, by in runs.items()}
        rng = np.random.default_rng(0)
        print(f"\n### {s}, {len(nl) + len(other)} queries, {rounds} rounds, median per query\n\n| variant | wall, ms | against main | CPU, ms | against main | peak RSS, MB | nl-code only: wall |\n" + "| --- " * 7 + "|")
        for v, x in table.items():
            cells = []
            for i in (0, 1):
                a, b = table["main"][:, i], x[:, i]
                at = rng.integers(0, len(a), (20_000, len(a)))
                r = b[at].mean(1) / a[at].mean(1)
                cells += [f"{b.mean():.2f}", f"{b.mean() / a.mean():.3f} [{np.percentile(r, 2.5):.3f}, {np.percentile(r, 97.5):.3f}]"]
            print(f"| {v} | " + " | ".join(cells) + f" | {np.median(x[:, 2]):.1f} | {x[:len(nl), 0].mean():.2f} |", flush=True)
        out[s] = {v: x.tolist() for v, x in table.items()}
    assert t3 and answers and json


if __name__ == "__main__":
    main(int(sys.argv[1]), sys.argv[2:])
