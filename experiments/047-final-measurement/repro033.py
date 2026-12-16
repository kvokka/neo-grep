"""repro.py of 033 for a server that starts its children on other threads (since 032): it looks at the children of every thread,
and case 7 does not write to the pipe.
Run from the repository root on Linux, as an ordinary user."""

import json
import os
from pathlib import Path
import select
import signal
import subprocess as sp
import sys
import tempfile
import time

NG = Path("target/release/ng").resolve()
VERSION = "io.modelcontextprotocol/protocolVersion"
META = {VERSION: "2026-07-28", "io.modelcontextprotocol/clientCapabilities": {}}


def cli(*args, cwd=None):
    return sp.run([NG, *args], cwd=cwd or root, capture_output=True, check=True, text=True).stdout


def index():
    # A racy file is always re-encoded and can conceal a stale lookup.
    for path in [root, *root.rglob("*")]:
        os.utime(path, (1, 1))
    time.sleep(0.1)
    cli("index")


def send(**fields):
    print(json.dumps({"jsonrpc": "2.0", **fields}), file=server.stdin, flush=True)


def receive():
    return json.loads(server.stdout.readline())


def call(tool, **args):
    send(id=next(ids), method="tools/call", params={"name": tool, "arguments": args, "_meta": META})
    return receive()["result"]["content"][0]["text"]


def run(case):
    if case == 1:
        print(call("search", query="walrus", path=".."))
        a.rename(b)
        a.mkdir()
        (a / "file.py").write_text("def xylophone(): pass\n")
        print("MCP", call("search", query="xylophone", path=".."))
        print("CLI", cli("search", "xylophone", "..", cwd=b))
    elif case == 2:
        (root / "a.txt").write_text("x\n" * 1500)
        first = call("search", query="x")
        expected = cli("search", "x")
        index()
        print(first.splitlines()[-1])
        print("CLI lines", len(expected.splitlines()), "indexed MCP equals CLI", call("search", query="x") == expected)
    elif case == 3:
        probe = root.parent / "stem"
        sp.run(["rustc", "--edition=2024", "-Adead_code", Path("experiments/033-astra-review-mcp/stem.rs"), "-o", probe], check=True)
        sp.run([probe], check=True)
        for name in ["KK", "KK"]:
            (root / "a.py").write_text(f"def {name}(): pass\n")
            print(name, name.lower(), json.loads(cli("search", "--json", "kk"))["score"])
    elif case in (4, 7):
        os.mkfifo(root / "pipe")
        args = {"pattern": "x", "path": "pipe"}
        send(id=1, method="tools/call", params={"name": "grep", "arguments": args, "_meta": META})
        for _ in range(200):
            children = [c for task in Path(f"/proc/{server.pid}/task").iterdir() for c in (task / "children").read_text().split()]
            if children:
                break
            time.sleep(0.01)
        child, = children
        if case == 4:
            os.kill(int(child), signal.SIGKILL)
            print(receive())
        else:
            send(method="notifications/cancelled", params={"requestId": 1})
            send(id=2, method="server/discover", params={"_meta": META})
            print("response within 1 s", bool(select.select([server.stdout], [], [], 1)[0]))
            # A cancelled child is ended, so nobody reads the pipe and an ordinary open for writing would wait for ever.
            print("reply ID", receive()["id"], "another reply", bool(select.select([server.stdout], [], [], 1)[0]))
    elif case == 5:
        for fields in [dict(id=1, jsonrpc="1.0"), dict(id={}), dict(id=None)]:
            send(method="ping", **fields)
            print(receive())
        send(id=2, method="initialize", params=1)
        print(receive())
    elif case == 6:
        send(id=1, method="server/discover", params={"_meta": {VERSION: "2026-07-28"}})
        print(receive())
        for method in ["ping", "initialize"]:
            send(id=next(ids), method=method, params={"_meta": META})
            print(receive())
    elif case == 8:
        (root / "blob").write_bytes(b"x" + b"\xff" * 1_300_000 + b"\n")
        print("decoded UTF-8 bytes", len(call("grep", pattern="x", path="blob").encode()))
        (root / "blob").unlink()
        denied = root / "unreadable"
        denied.touch(mode=0)
        for i in range(4500):
            os.link(denied, root / ("a" * 208 + str(i)))
        (root / "good.txt").write_text("x\n" * 100)
        response = call("grep", pattern="x")
        print("lines", len(response.splitlines()), "bytes", len(response.encode()))
    elif case == 9:
        (root / "file.txt").write_text("hello\n")
        index()
        def rss():
            return int(Path(f"/proc/{server.pid}/status").read_text().split("VmRSS:")[1].split()[0])
        for distinct in [False, True]:
            for i in range(400):
                suffix = chr(97 + i % 26) + chr(97 + i // 26) if distinct else "zz"
                call("search", query="z" * 100_000 + suffix)
            print("distinct", distinct, "RSS KiB", rss())
        for _ in range(100):
            call("search", query="hello")
        print("after 100 short queries", rss())


for case in map(int, sys.argv[1:] or range(1, 10)):
    print("Finding", case, flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "root"
        root.mkdir()
        os.environ.update(HOME=tmp, NG_AUTO_INDEX="0", NG_INDEX_DIR=tmp + "/cache")
        for key in ("NG_TRACE", "NG_NO_INDEX", "XDG_CONFIG_HOME"):
            os.environ.pop(key, None)
        if case == 1:
            (root / ".git").mkdir()
            a, b = root / "a", root / "b"
            a.mkdir()
            (a / "file.py").write_text("def walrus(): pass\n")
            index()
        ids = iter(range(2, 10_000))
        with sp.Popen([NG, "mcp"], cwd=a if case == 1 else root, stdin=sp.PIPE, stdout=sp.PIPE, text=True) as server:
            run(case)
