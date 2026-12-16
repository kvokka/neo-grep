"""The stages of 029 (build, query, edit) and 030 (latency, pause, memory, and edit as `editmcp`) with the binary of this experiment.

    cd experiments/bench
    STAGE_CACHE=$PWD/../_cache/049 ../047-final-measurement/stage.sh NAME mise x -- uv run ../049-final-measurement-2/semantic.py STAGE REPO...

Changed against the originals: the binary and the index directory; a command without kept output starts from spawn.c, because the
peak RSS of a child starts with that of its parent, and Python is as large as `ng search`; no binary of before; background builds
are on, as for a user. The trees are those of 029. galaxy is asked the queries of juju: its own are a held-out set that stays closed.
"""
import os, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "030-resident-mode"))
import resident  # noqa: E402

cost = resident.cost
for name in ("NG_AUTO_INDEX", "NG_INDEX_DIR"):
    os.environ.pop(name, None)
C = cost.EXP / "_cache/049"
cost.WORK = C / "029"
cost.WORK.mkdir(exist_ok=True)
if not (cost.WORK / "trees").exists():
    (cost.WORK / "trees").symlink_to(cost.EXP / "_cache/029/trees")
cost.NG = resident.NG = resident.MAIN = str(C / "ng")
cost.HERE = resident.HERE = HERE
galaxy = cost.REPOS["galaxy"]
cost.REPOS["galaxy"] = (galaxy[0], cost.REPOS["juju"][1], *galaxy[2:])
run_029, serve_030 = cost.run, resident.serve


def run(cmd, cwd, env, output=None, ok=(0,)):
    if output:
        return run_029(cmd, cwd, env, output, ok)
    wall, cpu, rss, code = subprocess.run([C / "bin/spawn", *cmd], cwd=cwd, env=env, capture_output=True, text=True).stdout.split()
    assert int(code) in ok, (cmd[0], code)  # not the query: some sets are held out
    return {"wall": float(wall), "cpu": float(cpu), "rss": int(rss) / 1024, "code": int(code)}


cost.run = run
resident.serve = lambda repo, work: serve_030(repo, lambda tools: work({t: f for t, f in tools.items() if t != "ng-main"}))
if __name__ == "__main__":
    stage = sys.argv[1]
    if stage in ("build", "query", "edit"):
        cost.main()
    else:
        if stage == "editmcp":
            resident.stage_editmcp = resident.stage_edit
        resident.main()
