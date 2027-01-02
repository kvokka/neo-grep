"""Cost of `ng search`, semble and zvec-grep on one repository, the tools in turns.

    cd experiments/bench
    mise x -- uv run ../029-search-cost/cost.py trees                                  # copies of the three repositories
    flock ../_cache/heavy.lock mise x -- uv run ../029-search-cost/cost.py build juju   # then query, resident, edit
    python3 ../029-search-cost/tables.py                                              # the tables of README.md

Every stage writes all its samples to results/cost-REPO-STAGE.json. ng and semble share one tree; zvec-grep has its own copy,
because it writes its index into the tree. `build` leaves the indexes that the other stages use.
"""

import json
import os
import random
import tempfile
from contextlib import ExitStack
import re
import shutil
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
sys.path.insert(0, str(EXP / "bench"))
import daemon  # noqa: E402

WORK = EXP / "_cache" / "029"
DATA = EXP / "_data"
NG = str(WORK / "ng")
ZG = str(DATA / "zg-install/node_modules/.bin/zg")
SEMBLE = str(Path.home() / ".local/bin/semble")
ALL = ["--content", "all"]
K = "10"
PHRASE = "quixotic walrus ledger reconciliation"
# checkout, queries, a source file of 15 KB to edit, and the two things that are appended to it: a comment and a function
REPOS = {
    "t3code": ("t3code-fair", "005-t3code-evalset/queries.jsonl", "apps/server/src/environment/ServerEnvironment.ts",
               "// {}\n", 'export function quixoticWalrus() {{\n  return "{}";\n}}\n'),
    "juju": ("heldout/juju", "021-heldout-sets/juju/queries-fair.jsonl", "cmd/juju/commands/upgradecontroller.go",
             "// {}\n", 'func quixoticWalrus() string {{\n\treturn "{}"\n}}\n'),
    "galaxy": ("heldout/galaxy", "025-fair-labels/galaxy/queries-fair.jsonl", "lib/galaxy/security/vault.py",
               "# {}\n", 'def quixotic_walrus():\n    return "{}"\n'),
}
SEMBLE_SERVER = """
import json, os, resource, sys, time
from semble import SembleIndex
from semble.types import ContentType
content = [ContentType.CODE] if sys.argv[1] == "code" else list(ContentType)
index = SembleIndex.from_path(".", content)  # loads the index that the CLI has stored
index.search("warm up", top_k=10)
print("ready", flush=True)
for line in sys.stdin:
    wall, cpu = time.perf_counter(), time.process_time()
    hits = index.search(json.loads(line), top_k=10)
    assert hits
    print(json.dumps([(time.perf_counter() - wall) * 1e3, (time.process_time() - cpu) * 1e3]), flush=True)
"""


def env_of(repo, tool):
    index = WORK / "idx" / repo / tool
    index.mkdir(parents=True, exist_ok=True)
    if tool == "zvec":
        return daemon.environment(os.environ["ZVEC_GREP_HOME"], DATA / "zg-models", "direct")
    return {**os.environ, "NG_INDEX_DIR": str(index), "SEMBLE_CACHE_LOCATION": str(index)}


def private_run(main):
    def run():
        with daemon.managed() as stack:
            home = stack.enter_context(tempfile.TemporaryDirectory(prefix="zg-direct-"))
            old = os.environ.get("ZVEC_GREP_HOME")
            os.environ["ZVEC_GREP_HOME"] = home
            try:
                return main()
            finally:
                if old is None:
                    del os.environ["ZVEC_GREP_HOME"]
                else:
                    os.environ["ZVEC_GREP_HOME"] = old
    return run


def tree_of(repo, tool):
    return WORK / "trees" / f"{repo}-{'zg' if tool.startswith('zvec') else 'main'}"


def ask(tool, query, *extra):
    """The command an agent would call: the output format is the tool's default, the number of results is the same for all."""
    if tool.startswith("ng"):
        return [NG, "search", "-k", K, *extra, "--", query]
    if tool.startswith("semble"):
        return [SEMBLE, "search", "-k", K, *(ALL if "all" in tool else []), *extra, "--", query, "."]
    if tool == "zvec-server":
        # Positional paths otherwise bypass the daemon even in server mode.
        return [ZG, "--limit", K, *extra, f"--hybrid={query}"]
    return [ZG, "--limit", K, *extra, "--", query]


def run(cmd, cwd, env, output=None, ok=(0,)):
    """Wall and CPU time in ms, the latter with the children that were waited for, and the largest RSS of one process in MB."""
    with open(output or os.devnull, "w") as out:
        started = time.perf_counter()
        process = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.DEVNULL)
        try:
            with daemon.deadline():
                _, status, usage = os.wait4(process.pid, 0)
        except BaseException:
            daemon.stop(process)
            raise
        wall = (time.perf_counter() - started) * 1e3
    process.returncode = os.waitstatus_to_exitcode(status)
    if process.returncode not in ok:
        raise RuntimeError((cmd[0], process.returncode))
    return {"wall": wall, "code": process.returncode, "cpu": (usage.ru_utime + usage.ru_stime) * 1e3, "rss": usage.ru_maxrss / 1024}


def proc_kb(pid, file, *names):
    text = Path(f"/proc/{pid}/{file}").read_text()
    return [int(re.search(rf"^{n}:\s+(\d+)", text, re.M)[1]) / 1024 for n in names]


def tree_pss(pid):
    """Memory of a process and its descendants in MB, shared pages counted once."""
    total, todo = 0.0, [pid]
    while todo:
        p = todo.pop()
        try:
            total += proc_kb(p, "smaps_rollup", "Pss")[0]
            for task in Path(f"/proc/{p}/task").iterdir():
                todo += map(int, (task / "children").read_text().split())
        except (OSError, TypeError):  # it has ended
            pass
    return total


def build(cmd, cwd, env, ok):
    """As `run`, through /usr/bin/time -v, and the peak of the memory of all processes together, sampled every 50 ms."""
    started = time.perf_counter()
    process = subprocess.Popen(["/usr/bin/time", "-v", *cmd], cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    peak, done = [0.0], threading.Event()

    def sample():
        while not done.wait(0.05):
            peak[0] = max(peak[0], tree_pss(process.pid))

    sampler = threading.Thread(target=sample)
    sampler.start()
    err = process.stderr.read()
    _, status, usage = os.wait4(process.pid, 0)
    wall = (time.perf_counter() - started) * 1e3
    done.set()
    sampler.join()
    process.returncode = os.waitstatus_to_exitcode(status)
    if process.returncode not in ok:
        raise RuntimeError(err[-800:])
    rss = int(re.search(r"Maximum resident set size \(kbytes\): (\d+)", err)[1]) / 1024
    return {"wall": wall, "cpu": (usage.ru_utime + usage.ru_stime) * 1e3, "rss": rss, "tree": peak[0]}, err


def size_mb(path):
    files = [f.stat() for f in path.rglob("*") if f.is_file()]
    return {"mb": sum(f.st_size for f in files) / 1e6, "allocated_mb": sum(f.st_blocks for f in files) * 512 / 1e6}


def queries(repo):
    """30: five of each of the six classes."""
    by_class, rng = {}, random.Random(29)
    for line in (EXP / REPOS[repo][1]).read_text().splitlines():
        q = json.loads(line)
        by_class.setdefault(q["class"], []).append(q["query"])
    return [q for _, qs in sorted(by_class.items()) for q in rng.sample(qs, 5)]


def in_turns(tools, round_):
    """The tools in order, another one first in each round."""
    n = round_ % len(tools)
    return tools[n:] + tools[:n]


def shuffled(tools, *seed):
    """For the short queries: in a fixed cycle `ng` always runs right behind semble, which slows it down."""
    return random.Random(str(seed)).sample(tools, len(tools))


def bring_up_to_date(repo):
    """The indexes after `edit`: it restores the content of the file, but not its time."""
    run([NG, "index"], tree_of(repo, "ng"), env_of(repo, "ng"))
    for tool in ("semble", "semble-all"):
        run(ask(tool, "warm up"), tree_of(repo, tool), env_of(repo, tool))
    run([ZG, "--index", "."], tree_of(repo, "zvec"), env_of(repo, "zvec"), ok=(0, 1))


def server():
    return daemon.server(ZG, DATA / "zg-models")


def query(server, repo, phrase, *extra, **kwargs):
    return server.query(run, ask("zvec-server", phrase, *extra), tree_of(repo, "zvec"), **kwargs)


def ticks(pid):
    fields = Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()
    return (int(fields[11]) + int(fields[12])) * 1e3 / os.sysconf("SC_CLK_TCK")


def memory(pid):
    return dict(zip(("rss", "anon", "file"), proc_kb(pid, "status", "VmRSS", "RssAnon", "RssFile")))


# ---------------------------------------------------------------- stages


def stage_trees(_repo):
    (WORK / "trees").mkdir(parents=True, exist_ok=True)
    for repo, (source, *_) in REPOS.items():
        for tool in ("ng", "zvec"):
            if not tree_of(repo, tool).exists():
                subprocess.run(["cp", "-aH", "--reflink=auto", DATA / source, tree_of(repo, tool)], check=True)


def stage_build(repo):
    q = queries(repo)[0]
    commands = {
        "ng": [NG, "index"],
        "ng-semantic": [NG, "index", "--only", "semantic"],
        "ng-in-memory": ask("ng", q),  # NG_NO_INDEX: the first query of a repository without an index
        "semble": ask("semble", q),  # semble has no command that only builds: this is its first query
        "semble-all": ask("semble-all", q),
        "zvec": [ZG, "--index", ".", "--color", "never"],
    }
    for tool in ("ng", "zvec"):  # every file in the page cache
        subprocess.run("git ls-files -z | xargs -0 cat 2>/dev/null >/dev/null", shell=True, cwd=tree_of(repo, tool))
    samples, sizes, files = {t: [] for t in commands}, {}, {}
    for round_ in range(3):
        for tool in in_turns(list(commands), round_):
            tree, env = tree_of(repo, tool), env_of(repo, tool)
            index = tree / ".zvec-grep" if tool == "zvec" else Path(env["NG_INDEX_DIR"])
            if index.exists():
                shutil.rmtree(index)
            env_of(repo, tool)
            env |= {"NG_TRACE": "1"} | ({"NG_NO_INDEX": "1"} if tool == "ng-in-memory" else {})
            # zvec-grep ends with 1 when single files fail, as 3 binary fixtures of galaxy do; the rest is indexed
            sample, err = build(commands[tool], tree, env, (0, 1) if tool == "zvec" else (0,))
            samples[tool].append(sample)
            sizes[tool] = size_mb(index)
            print(tool, {k: round(v) for k, v in sample.items()}, f"load {os.getloadavg()[0]:.1f}", flush=True)
            if tool == "ng":
                files[tool] = int(re.search(r"(\d+) made", err)[1])
                sizes["ng parts"] = {f.suffix: f.stat().st_size / 1e6 for f in index.iterdir()}
            elif tool.startswith("semble"):
                files[tool] = len(json.loads(next(index.rglob("metadata.json")).read_text())["files"])
            elif tool == "zvec":
                status = subprocess.run([ZG, "--status", "--color", "never"], cwd=tree, env=env, capture_output=True, text=True, check=True).stdout
                files[tool] = int(re.search(r"([\d,]+) / [\d,]+ files", status)[1].replace(",", ""))
                files["zvec model"] = re.search(r"Embedding\s+(\S+)", status)[1]
    return {"samples": samples, "size": sizes, "files": files}


def stage_query(repo):
    bring_up_to_date(repo)
    tools = ["ng", "semble", "semble-all", "zvec"]
    samples = {t: [] for t in tools}
    for round_ in range(-1, 5):  # round -1 warms up
        for i, q in enumerate(queries(repo) if round_ >= 0 else queries(repo)[:3]):
            for tool in shuffled(tools, round_, i):
                row = run(ask(tool, q), tree_of(repo, tool), env_of(repo, tool))
                if round_ >= 0:
                    samples[tool].append({"round": round_, "query": i, **row})
    own = proc_kb("self", "status", "VmHWM")[0]  # a child starts as a copy of this process, so no RSS below this one shows
    return {"samples": samples, "own_rss": own}


def stage_resident(repo):
    bring_up_to_date(repo)
    with ExitStack() as stack:
        zg = stack.enter_context(server())
        servers, tools = {}, ["ng", "zvec-server", "semble", "semble-all"]
        samples, idle = {t: [] for t in tools}, {"zvec-server before the first query": zg.sample(memory)}
        for tool in tools[2:]:
            content = "all" if "all" in tool else "code"
            servers[tool] = subprocess.Popen([sys.executable, "-c", SEMBLE_SERVER, content], cwd=tree_of(repo, tool), text=True,
                                             env=env_of(repo, tool), stdin=subprocess.PIPE, stdout=subprocess.PIPE)
            stack.callback(daemon.stop, servers[tool])
            if daemon.line(servers[tool]) != "ready\n":
                raise RuntimeError(f"{tool} did not start")
        for round_ in range(-1, 5):
            # One tool at a time: the BLAS threads of semble go on spinning after an answer and slow down whoever runs next.
            for tool in shuffled(tools, round_):
                time.sleep(1)
                for i, q in enumerate(queries(repo) if round_ >= 0 else queries(repo)[:3]):
                    if tool in servers:
                        print(json.dumps(q), file=servers[tool].stdin, flush=True)
                        wall, cpu = json.loads(daemon.line(servers[tool]))
                        row = {"wall": wall, "cpu": cpu}
                    else:
                        before = zg.sample(ticks)
                        row = query(zg, repo, q) if tool == "zvec-server" else run(ask(tool, q), tree_of(repo, tool), env_of(repo, tool))
                        row["daemon_cpu"] = zg.sample(ticks) - before  # in steps of 10 ms: only the mean says something
                    if round_ >= 0:
                        samples[tool].append({"round": round_, "query": i, **row})
        time.sleep(30)
        before = zg.sample(ticks)
        time.sleep(30)
        idle["zvec-server"] = zg.sample(memory) | {"cpu_per_s": (zg.sample(ticks) - before) / 30}
        for tool, process in servers.items():
            idle[tool] = memory(process.pid)
    return {"samples": samples, "idle": idle}


def stage_edit(repo):
    _, _, edited, comment, function = REPOS[repo]
    original = subprocess.run(["git", "show", f"HEAD:{edited}"], cwd=tree_of(repo, "ng"), capture_output=True, check=True).stdout
    out, rows = WORK / "edit.out", []

    def edit(tool, kind, nonce):
        text = {"comment": comment, "function": function}[kind].format(f"{PHRASE} {nonce}")
        (tree_of(repo, tool) / edited).write_bytes(original + b"\n" + text.encode())

    def first_query(tool, kind, nonce, what, *extra, zg=None):
        if zg:
            before = zg.sample(ticks)
            # A failed file in galaxy makes --refresh wait return 1.
            ok = (0, 1) if repo == "galaxy" and extra[-2:] == ("--refresh", "wait") else (0,)
            row = query(zg, repo, PHRASE, *extra, output=out, ok=ok)
            row["daemon_cpu"] = zg.sample(ticks) - before
        else:
            row = run(ask(tool, PHRASE, *extra), tree_of(repo, tool), env_of(repo, tool), out)
            row["daemon_cpu"] = 0
        row |= {"tool": what, "edit": kind, "seen": nonce in out.read_text() if kind else None}
        print({k: round(v) if isinstance(v, float) else v for k, v in row.items()}, f"load {os.getloadavg()[0]:.1f}", flush=True)
        rows.append(row)
        return row["seen"]

    # zvec-grep prints the beginning of an entity: in full, the new line shows if it is found
    full, wait = ("--preview", "full"), ("--refresh", "wait")
    mains = ["ng", "semble", "semble-all"]
    index = Path(env_of(repo, "ng")["NG_INDEX_DIR"])
    stamps = lambda: sorted((f.name, f.stat().st_mtime_ns) for f in index.iterdir())  # noqa: E731
    before = stamps()
    with ExitStack() as cleanup:
        for tool in ("ng", "zvec"):
            path = tree_of(repo, tool) / edited
            cleanup.callback(path.write_bytes, path.read_bytes())
        for _ in range(3):
            for tool in (*mains, "zvec"):
                first_query(tool, None, "nonce", tool)
        for r, kind in enumerate(["comment"] * 5 + ["function"] * 5):
            nonce = f"nonce{r}a"
            edit("ng", kind, nonce)
            edit("zvec", kind, nonce)
            for tool in in_turns(mains, r):
                first_query(tool, kind, nonce, tool)
                first_query(tool, kind, nonce, f"{tool}, second query")
            first_query("zvec", kind, nonce, "zvec", *full)
            first_query("zvec", kind, nonce, "zvec --refresh wait", *full, *wait)
        rebuilt = stamps() != before or bool(subprocess.run(["pgrep", "-f", f"{NG} index"], capture_output=True).stdout)

        with server() as zg:
            for _ in range(3):
                first_query("zvec-server", None, "nonce", "zvec-server", zg=zg)
            for r in range(5):
                nonce, cpu, started = f"nonce{r}b", zg.sample(ticks), time.perf_counter()
                edit("zvec", "function", nonce)
                seen = first_query("zvec-server", "function", nonce, "zvec-server", *full, zg=zg)
                while not seen and time.perf_counter() - started < 120:
                    time.sleep(1)
                    query(zg, repo, PHRASE, *full, "--refresh", "off", output=out)
                    seen = nonce in out.read_text()
                rows[-1] |= {"seen_after_s": time.perf_counter() - started if seen else None, "refresh_cpu": zg.sample(ticks) - cpu}
                print(rows[-1], flush=True)
                nonce = f"nonce{r}c"
                edit("zvec", "function", nonce)
                first_query("zvec-server", "function", nonce, "zvec-server --refresh wait", *full, *wait, zg=zg)
            time.sleep(30)
            after = zg.sample(memory)
    return {"rows": rows, "ng_index_rebuilt": rebuilt, "daemon_after_refreshes": after, "edited": edited, "edited_bytes": len(original)}


@private_run
def main():
    stage, repos = sys.argv[1], sys.argv[2:] or list(REPOS)
    if stage == "trees":
        return stage_trees(None)
    for repo in repos:
        start = os.getloadavg()
        result = {"repo": repo, "stage": stage, "started": time.strftime("%F %T"), **globals()[f"stage_{stage}"](repo)}
        result["load"] = [start, os.getloadavg()]
        (HERE / "results" / f"cost-{repo}-{stage}.json").write_text(json.dumps(result) + "\n")
        print(repo, stage, "load", start[0], "->", os.getloadavg()[0], flush=True)


if __name__ == "__main__":
    main()
