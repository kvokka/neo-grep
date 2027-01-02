"""`ng mcp` next to a resident semble, the daemon of zvec-grep and one `ng search` per query, on the trees of 029.

    cd experiments/bench      # ../_cache/030/ng is the binary to measure, ng-main the one of the commit before
    mise x -- uv run ../030-resident-mode/resident.py equal      # the same results from both binaries and from the server
    flock ../_cache/heavy.lock mise x -- uv run ../030-resident-mode/resident.py latency juju     # then edit, memory, stages, child
    python3 ../030-resident-mode/tables.py

Needs the indexes that `cost.py build` of 029 has left. Every stage writes its samples to results/REPO-STAGE.json.
"""

from contextlib import ExitStack
import json
import os
import re
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "029-search-cost"))
import cost  # noqa: E402

NG = str(cost.EXP / "_cache/030/ng")
MAIN = str(cost.EXP / "_cache/030/ng-main")
cost.NG = NG
K = int(cost.K)
# As in 029, and "reload" loads the index again, which brings it up to date: what a resident semble has to do to show an edit.
SEMBLE_SERVER = """
import json, sys, time
from semble import SembleIndex
from semble.types import ContentType
content = [ContentType.CODE] if sys.argv[1] == "code" else list(ContentType)
index = SembleIndex.from_path(".", content)
index.search("warm up", top_k=10)
print("ready", flush=True)
for line in sys.stdin:
    request = json.loads(line)
    wall, cpu = time.perf_counter(), time.process_time()
    if request["reload"]:
        index = SembleIndex.from_path(".", content)
    hits = index.search(request["query"], top_k=10)
    row = [(time.perf_counter() - wall) * 1e3, (time.process_time() - cpu) * 1e3]
    print(json.dumps(row + [any(request["seen"] in hit.chunk.content for hit in hits)]), flush=True)
"""


class Semble:
    def __init__(self, repo, tool):
        self.process = subprocess.Popen([sys.executable, "-c", SEMBLE_SERVER, "all" if "all" in tool else "code"], text=True,
                                        cwd=cost.tree_of(repo, tool), env=cost.env_of(repo, tool), stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            if cost.daemon.line(self.process) != "ready\n":
                raise RuntimeError(f"{tool} did not start")
        except BaseException:
            cost.daemon.stop(self.process)
            raise

    def search(self, query, reload=False, seen="\0"):
        print(json.dumps({"query": query, "reload": reload, "seen": seen}), file=self.process.stdin, flush=True)
        wall, cpu, shown = json.loads(cost.daemon.line(self.process))
        return {"wall": wall, "cpu": cpu, "seen": shown}


class Mcp:
    """The wall time is that of the client: from the first byte of the request to the last one of the answer."""

    def __init__(self, repo, **env):
        # The same index directory as that of the row of `ng search`.
        self.process = subprocess.Popen([NG, "mcp"], cwd=cost.tree_of(repo, "ng"), env=cost.env_of(repo, "ng") | env, stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE if env else None)
        try:
            self.ask("initialize", protocolVersion="2025-11-25", capabilities={}, clientInfo={"name": "bench", "version": "1"})
        except BaseException:
            cost.daemon.stop(self.process)
            raise

    def ask(self, method, **params):
        line = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode() + b"\n"
        started = time.perf_counter()
        self.process.stdin.write(line)
        self.process.stdin.flush()
        answer = cost.daemon.line(self.process)
        wall = (time.perf_counter() - started) * 1e3
        return json.loads(answer)["result"], wall

    def call(self, name, **arguments):
        before = cost.ticks(self.process.pid)
        result, wall = self.ask("tools/call", name=name, arguments=arguments)
        assert not result["isError"], result
        # The CPU time comes in steps of 10 ms: only its mean says something.
        return result["content"][0]["text"], {"wall": wall, "cpu": cost.ticks(self.process.pid) - before}

    def search(self, query):
        return self.call("search", query=query, k=K)


def one_process(binary, repo, query):
    return cost.run([binary, *cost.ask("ng", query)[1:]], cost.tree_of(repo, "ng"), cost.env_of(repo, "ng"))


def memory(pid):
    return cost.memory(pid) | {"peak": cost.proc_kb(pid, "status", "VmHWM")[0]}


# ---------------------------------------------------------------- stages


def stage_equal(repo):
    """All queries of the repository, not only the 30."""
    cost.bring_up_to_date(repo)
    tree, env, server = cost.tree_of(repo, "ng"), cost.env_of(repo, "ng"), Mcp(repo)
    queries = [json.loads(line)["query"] for line in (cost.EXP / cost.REPOS[repo][1]).read_text().splitlines()]
    different = []
    for query in queries:
        printed = [subprocess.run([ng, *cost.ask("ng", query)[1:]], cwd=tree, env=env, capture_output=True, text=True, check=True).stdout for ng in (NG, MAIN)]
        if not printed[0] == printed[1] == server.search(query)[0].replace("No matches", ""):
            different.append(query)
    server.process.kill()
    server.process.wait()
    print(repo, len(queries), "queries,", len(different), "different", different)
    return {"queries": len(queries), "different": different}


def serve(repo, work):
    """Runs `work` with a function per tool that asks it one question, and returns its result and the memory of the servers after it."""
    cost.bring_up_to_date(repo)
    with ExitStack() as stack:
        zg = stack.enter_context(cost.server())
        mcp, sembles = companions(stack, repo)

        def zvec(query):
            before = zg.sample(cost.ticks)
            row = cost.query(zg, repo, query)
            return row | {"daemon_cpu": zg.sample(cost.ticks) - before}

        tools = {"ng": lambda q: one_process(NG, repo, q), "ng-main": lambda q: one_process(MAIN, repo, q),
                 "ng-mcp": lambda q: mcp.search(q)[1], "zvec-server": zvec,
                 **{t: server.search for t, server in sembles.items()}}
        result = work(tools)
        time.sleep(30)
        return result, {"zvec-server": zg.sample(memory), "ng-mcp": memory(mcp.process.pid),
                        **{t: memory(s.process.pid) for t, s in sembles.items()}}


def companions(stack, repo):
    mcp, sembles = Mcp(repo), {}
    stack.callback(cost.daemon.stop, mcp.process)
    for tool in ("semble", "semble-all"):
        sembles[tool] = Semble(repo, tool)
        stack.callback(cost.daemon.stop, sembles[tool].process)
    return mcp, sembles


def stage_latency(repo):
    """One call right after the other, the tools in turns of 30 calls: the BLAS threads of semble go on spinning after an answer. See 029."""
    def work(tools):
        samples = {t: [] for t in tools}
        for round_ in range(-1, 5):
            for tool in cost.shuffled(list(tools), round_, 30):
                time.sleep(1)
                for i, q in enumerate(cost.queries(repo) if round_ >= 0 else cost.queries(repo)[:3]):
                    row = tools[tool](q)
                    if round_ >= 0:
                        samples[tool].append({"round": round_, "query": i, **row})
        return samples

    samples, idle = serve(repo, work)
    return {"samples": samples, "idle": idle}


def stage_pause(repo):
    """One second without work before every call, as with an agent that thinks between two: the cores have gone to sleep."""
    def work(tools):
        samples = {t: [] for t in tools}
        for round_ in range(2):
            for i, q in enumerate(cost.queries(repo)):
                for tool in cost.shuffled(list(tools), round_, i):
                    time.sleep(1)
                    samples[tool].append({"round": round_, "query": i, **tools[tool](q)})
        return samples

    return {"samples": serve(repo, work)[0]}


def stage_edit(repo):
    """The first call after an edit, and the one after that. The daemon of zvec-grep is in 029: 7.9 to 11.3 s."""
    cost.bring_up_to_date(repo)
    _, _, edited, comment, function = cost.REPOS[repo]
    path = cost.tree_of(repo, "ng") / edited
    original = subprocess.run(["git", "show", f"HEAD:{edited}"], cwd=cost.tree_of(repo, "ng"), capture_output=True, check=True).stdout
    out, rows = cost.WORK / "edit.out", []
    with cost.daemon.managed() as stack:
        mcp, sembles = companions(stack, repo)
        stack.callback(path.write_bytes, path.read_bytes())

        def ng(nonce):
            row = cost.run(cost.ask("ng", cost.PHRASE), cost.tree_of(repo, "ng"), cost.env_of(repo, "ng"), out)
            return row | {"seen": nonce in out.read_text()}

        def served(nonce):
            text, row = mcp.search(cost.PHRASE)
            return row | {"seen": nonce in text}

        ask = {"ng": ng, "ng-mcp": served}
        for tool, server in sembles.items():
            ask[tool] = lambda nonce, server=server: server.search(cost.PHRASE, seen=nonce)
            ask[f"{tool}, loaded again"] = lambda nonce, server=server: server.search(cost.PHRASE, reload=True, seen=nonce)
        for tool in ask:
            ask[tool]("warm up")
        for r, kind in enumerate(["comment"] * 5 + ["function"] * 5):
            nonce = f"nonce{r}d"
            text = {"comment": comment, "function": function}[kind].format(f"{cost.PHRASE} {nonce}")
            path.write_bytes(original + b"\n" + text.encode())
            for tool in cost.in_turns(["ng", "ng-mcp"], r):
                time.sleep(1)
                rows.append({"tool": tool, "call": 1, **ask[tool](nonce)})
                rows.append({"tool": tool, "call": 2, **ask[tool](nonce)})
            time.sleep(2.5)  # from here on the server trusts the modification time
            for call in (3, 4):
                rows.append({"tool": "ng-mcp", "call": call, **ask["ng-mcp"](nonce)})
            for tool in list(ask)[2:]:
                time.sleep(1)
                rows.append({"tool": tool, "call": 1, **ask[tool](nonce)})
            print(r, {f"{x['tool']} {x['call']}": (round(x["wall"], 1), x["seen"]) for x in rows[-10:]}, flush=True)
    return {"rows": rows}


def stage_memory(repo):
    """1,000 calls with all queries of the repository in turn, after the first 100."""
    cost.bring_up_to_date(repo)
    server = Mcp(repo)
    queries = [json.loads(line)["query"] for line in (cost.EXP / cost.REPOS[repo][1]).read_text().splitlines()]
    rows = [{"calls": 0, **memory(server.process.pid)}]
    for call in range(1, 1101):
        server.search(queries[call % len(queries)])
        if call in (1, 10) or call % 100 == 0:
            rows.append({"calls": call, **memory(server.process.pid)})
    before = cost.ticks(server.process.pid)
    time.sleep(10)
    idle_cpu = cost.ticks(server.process.pid) - before
    server.process.kill()
    server.process.wait()
    print(repo, [(r["calls"], round(r["rss"])) for r in rows], "idle CPU in 10 s:", idle_cpu)
    return {"rows": rows, "idle_cpu": idle_cpu, "queries": len(queries)}


# The stages of NG_TRACE that run next to the ranking.
FRESHNESS = {"open the text index", "stat rule files", "stat dirs", "stat files", "list changed dirs"}


def stage_stages(repo):
    """Where the time of a call goes. NG_TRACE prints the time since the last line of any thread."""
    cost.bring_up_to_date(repo)
    server, trace = Mcp(repo, NG_TRACE="1"), []
    reader = threading.Thread(target=lambda: trace.append(server.process.stderr.read().decode()))
    reader.start()
    walls = [server.search(q)[1]["wall"] for _ in range(6) for q in cost.queries(repo)]
    server.process.stdin.close()
    reader.join()
    rows = []
    for wall, lines in zip(walls, trace[0].split("ng trace: start")[1:], strict=True):
        now, last, spent = 0.0, {True: 0.0, False: 0.0}, {}
        for what, ms in re.findall(r"ng trace: (.*): ([\d.]+) ms", lines):
            now += float(ms)
            side = what in FRESHNESS
            spent[what] = now - last[side]
            last[side] = now
        rest = "the rest: compare the two lists of files, encode the answer, the pipe"
        rows.append({"wall": wall, "freshness, in parallel to the ranking": last[True], **spent, rest: wall - now})
    return {"rows": rows[30:]}


def stage_child(repo):
    """What the child process of `grep` and `ast` costs, against the command itself."""
    server, rows = Mcp(repo), []
    tree, env = cost.tree_of(repo, "ng"), cost.env_of(repo, "ng")
    calls = [("grep", {"pattern": "SessionStore"}, ["grep", "-e", "SessionStore"]),
             ("grep", {"pattern": "import", "files_with_matches": True, "max_results": 100000}, ["grep", "-l", "-e", "import"]),
             ("ast", {"pattern": "new Set($A)", "lang": "ts"}, ["ast", "-l", "ts", "-p", "new Set($A)"])]
    for round_ in range(-1, 30):
        for i, (tool, arguments, line) in enumerate(calls):
            for kind in cost.shuffled(["server", "command"], round_, i):
                if kind == "server":
                    row = server.call(tool, **arguments)[1]
                else:
                    row = cost.run([NG, *line], tree, env, cost.WORK / "030-child.out", (0, 1))
                if round_ >= 0:
                    rows.append({"call": " ".join(line), "kind": kind, "wall": row["wall"]})
    server.process.kill()
    server.process.wait()
    for call in dict.fromkeys(r["call"] for r in rows):
        print(repo, call, {k: round(statistics.median(r["wall"] for r in rows if (r["call"], r["kind"]) == (call, k)), 2) for k in ("server", "command")})
    return {"rows": rows}


@cost.private_run
def main():
    stage, repos = sys.argv[1], sys.argv[2:] or list(cost.REPOS)
    for repo in repos:
        start = os.getloadavg()
        result = {"repo": repo, "stage": stage, "started": time.strftime("%F %T"), **globals()[f"stage_{stage}"](repo)}
        result["load"] = [start, os.getloadavg()]
        (HERE / "results" / f"{repo}-{stage}.json").write_text(json.dumps(result) + "\n")
        print(repo, stage, "load", start[0], "->", os.getloadavg()[0], flush=True)


if __name__ == "__main__":
    main()
