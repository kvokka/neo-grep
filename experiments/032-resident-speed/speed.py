"""The stages of 030 again, with the server and the command of before in the same blocks, and two more: calls at the same time, and
directories in turns.

    cd experiments/bench      # ../_cache/032/ng is the binary to measure, ng-main the one of 030
    mise x -- uv run ../032-resident-speed/speed.py equal
    flock ../_cache/heavy.lock mise x -- uv run ../032-resident-speed/speed.py latency     # then pause, edit, memory, stages, together, turns, child
    python3 ../032-resident-speed/tables.py

Needs the trees and indexes of 029. Every stage writes its samples to results/REPO-STAGE.json.
"""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "030-resident-mode"))
import resident  # noqa: E402

cost = resident.cost
NG, MAIN = (str(cost.EXP / "_cache/032" / name) for name in ("ng", "ng-main"))
resident.HERE, resident.MAIN, cost.NG = HERE, MAIN, NG
resident.FRESHNESS |= {"select the files"}
serve_030, stages_030, memory_030 = resident.serve, resident.stage_stages, resident.stage_memory


def server(binary, repo, **env):
    resident.NG = binary
    try:
        return resident.Mcp(repo, **env)
    finally:
        resident.NG = NG


def serve(repo, work):
    """That of 030, and the server of before."""
    before = server(MAIN, repo)
    try:
        return serve_030(repo, lambda tools: work(tools | {"ng-mcp-main": lambda q: before.search(q)[1]}))
    finally:
        cost.daemon.stop(before.process)


def with_before(stage, repo):
    result = stage(repo)
    resident.NG = MAIN
    result["before"] = stage(repo)["rows"]
    resident.NG = NG
    return result


def stage_stages(repo):
    return with_before(stages_030, repo)


def stage_memory(repo):
    return with_before(memory_030, repo)


def stage_together(repo):
    """A search and a `grep` right behind a slow `ast`, without waiting for its answer."""
    rows, servers = [], {"ng-mcp": server(NG, repo), "ng-mcp-main": server(MAIN, repo)}
    calls = [("ast", {"pattern": "new Set($A)" if repo == "t3code" else "append($$$)", "lang": {"t3code": "ts", "juju": "go"}.get(repo, "py")}),
             ("search", {"query": cost.queries(repo)[0], "k": resident.K}), ("grep", {"pattern": "SessionStore"})]
    for tool in servers:
        servers[tool].search(cost.queries(repo)[0])
    for round_ in range(20):
        for tool in cost.shuffled(list(servers), round_):
            pipe, started = servers[tool].process, time.perf_counter()
            for name, arguments in calls:
                message = {"jsonrpc": "2.0", "id": name, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
                pipe.stdin.write(json.dumps(message).encode() + b"\n")
            pipe.stdin.flush()
            for _ in calls:
                answer = json.loads(pipe.stdout.readline())
                assert not answer["result"]["isError"], answer
                rows.append({"tool": tool, "call": answer["id"], "wall": (time.perf_counter() - started) * 1e3})
    for each in servers.values():
        each.process.kill()
    return {"rows": rows}


def stage_turns(_repo):
    """One server that searches one, two or three directories in turns: what a call in galaxy takes."""
    index = cost.EXP / "_cache/032/idx"
    index.mkdir(exist_ok=True)
    trees, env_of = {repo: str(cost.tree_of(repo, "ng").resolve()) for repo in ("galaxy", "juju", "t3code")}, cost.env_of
    cost.env_of = lambda repo, tool: {**os.environ, "NG_INDEX_DIR": str(index)}
    for tree in trees.values():
        subprocess.run([NG, "index"], cwd=tree, env=cost.env_of("", ""), check=True, capture_output=True)
    servers = {(tool, count): server(binary, "galaxy") for tool, binary in (("ng-mcp", NG), ("ng-mcp-main", MAIN)) for count in (1, 2, 3)}
    rows = []
    for round_ in range(-1, 5):
        for key in cost.shuffled(list(servers), round_):
            for query in cost.queries("galaxy"):
                for repo in list(trees)[:key[1]]:
                    _, row = servers[key].call("search", query=query, k=resident.K, path=trees[repo])
                    if round_ >= 0 and repo == "galaxy":
                        rows.append({"tool": key[0], "directories": key[1], **row})
    memory = [{"tool": tool, "directories": count, **resident.memory(s.process.pid)} for (tool, count), s in servers.items()]
    for each in servers.values():
        each.process.kill()
    cost.env_of = env_of
    return {"rows": rows, "memory": memory}


resident.serve, resident.stage_stages, resident.stage_memory, resident.NG = serve, stage_stages, stage_memory, NG
resident.stage_together, resident.stage_turns = stage_together, stage_turns
if __name__ == "__main__":
    resident.main()
