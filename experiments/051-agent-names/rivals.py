"""semble (default, all content) and zvec-grep 0.3.1 with the question and with the question and the names in one line. From experiments/bench:
    flock HEAVY.LOCK mise x -- uv run --with numpy python ../051-agent-names/rivals.py run TOOL SET...     TOOL: semble, semble-all, zvec-grep
    mise x -- uv run --with numpy python ../051-agent-names/rivals.py table SET...
zvec-grep runs without its daemon, and searches a copy of the tree: its index is written into the tree.
"""
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

from lab import BIG, CACHE, EXP, ask_with, bench, compare, interval, json, measure, np, rows_of, t3, table, tasks

VARIANTS = ("base", "line")
TOOLS = ("semble", "semble-all", "zvec-grep", "zvec-grep-short")


def copy_of(root):
    """The tree of zvec-grep, indexed."""
    base = root
    while not (base / ".git").exists():
        base = base.parent
    tree = CACHE / "zg" / base.name
    if not tree.exists():
        tree.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["cp", "-a", "--reflink=auto", base, tree], check=True)
    return tree / root.relative_to(base)


def run(tool, name):
    paths = {v: CACHE / f"hits/{tool}-{v}-{name}.json" for v in VARIANTS}
    if all(p.exists() for p in paths.values()):
        return
    if tool == "zvec-grep":
        search = bench._zvec("short", copy_of, "direct")
        whole = bench._zvec("full", copy_of, "direct")
        for root in dict.fromkeys(t["root"] for t in tasks(name)):
            try:
                search.index(copy_of(root))
            except RuntimeError as err:  # a few files of `galaxy` and `flow` that are not UTF-8: the rest is indexed
                if "completed with failed files" not in str(err) and "files, " not in str(err):
                    raise
    else:
        search = bench._semble_api(("code",) if tool == "semble" else ("code", "docs", "config"))
    for v, path in paths.items():
        asked = [(t["root"], ask_with(v, t)[0], 10) for t in tasks(name)]
        if tool == "zvec-grep":
            with ThreadPoolExecutor(4) as pool:
                found, short = (list(pool.map(lambda a: f(*a), asked)) for f in (whole, search))
            (CACHE / f"hits/{tool}-short-{v}-{name}.json").write_text(json.dumps(short))
        else:
            found = [search(*a) for a in asked]
        path.write_text(json.dumps(found))
        print(tool, name, v, len(found), flush=True)


def scores(tool, variant, sets):
    return np.array([measure(t, (h, None)) for s in sets for t, h in zip(tasks(s), json.loads((CACHE / f"hits/{tool}-{variant}-{s}.json").read_text()))])


if __name__ == "__main__":
    if sys.argv[1] == "run":
        (CACHE / "hits").mkdir(parents=True, exist_ok=True)
        for s in sys.argv[3:]:
            run(sys.argv[2], s)
    else:
        sets = sys.argv[2:]
        for tool in TOOLS:
            compare(f"{tool}: names in one line against the question", scores(tool, "base", sets), scores(tool, "line", sets), sets, False)
