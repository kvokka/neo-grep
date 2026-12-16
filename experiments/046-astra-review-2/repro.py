"""Independent Linux reproductions for the review of 5967817."""

import json
import os
import resource
import select
import shutil
import signal
import stat
import struct
import subprocess as sp
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NG = ROOT / "target/release/ng"
PARTS = {"idx": [], "hidden": ["--hidden"], "ignored": ["-u"]}
SONG = "def xylophone(): pass\n"


def put(path, text="needle\n"):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def run(*args, **kw):
    # With a pipe for stdin, rg can decide that it should read the pipe.
    return sp.run(
        args, check=False, stdin=sp.DEVNULL, capture_output=True, timeout=8, **kw
    )


def build(*args):
    # Let the query use the index even on filesystems with a coarse clock.
    for path in [home, *home.rglob("*")]:
        os.utime(path, (1, 1), follow_symlinks=False)
    time.sleep(0.1)
    run(NG, "index", *args).check_returncode()


def grep(*args):
    actual = run(NG, "grep", *args, env=dict(os.environ, NG_TRACE="1"))
    expected = run("rg", "-n", *args)
    print(args, "index" if b"candidates:" in actual.stderr else "walk")
    for name, result in [("ng", actual), ("rg", expected)]:
        print(
            name,
            result.returncode,
            result.stdout,
            "" if name == "ng" else result.stderr,
        )


def search():
    for mode in [{}, {"NG_NO_INDEX": "1"}]:
        result = run(NG, "search", "xylophone", env=dict(os.environ, **mode))
        print(mode or "indexed", result.returncode, result.stdout)


def send(p, method, request=None, **params):
    message = {"jsonrpc": "2.0", "method": method, "params": params}
    if request is not None:
        message["id"] = request
    p.stdin.write(json.dumps(message).encode() + b"\n")
    p.stdin.flush()


def call(p, request, name="grep", **arguments):
    send(
        p,
        "tools/call",
        request,
        name=name,
        arguments=arguments or {"pattern": "needle", "path": "pipe"},
    )


def receive(p):
    if not select.select([p.stdout], [], [], 5)[0]:
        raise TimeoutError("no reply")
    return json.loads(p.stdout.readline())


def answer(p):
    return receive(p)["result"]["content"][0]["text"]


def counts(p):
    tasks = list(Path(f"/proc/{p.pid}/task").iterdir())
    return len(tasks), sum(
        len((task / "children").read_text().split()) for task in tasks
    )


@contextmanager
def server(blocked=0):
    os.mkfifo("pipe")
    p = sp.Popen(
        [NG, "mcp"],
        stdin=sp.PIPE,
        stdout=sp.PIPE,
        stderr=sp.PIPE,
        start_new_session=True,
    )
    try:
        if blocked:
            for i in range(blocked):
                call(p, i)
            deadline = time.monotonic() + 5
            while counts(p) != (1 + 2 * blocked, blocked):
                if time.monotonic() > deadline:
                    raise TimeoutError("waiting for grep children")
                time.sleep(0.01)
        yield p
    finally:
        p.stdin.close()
        try:
            p.wait(timeout=5)
        except sp.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
            raise
        print("server exit", p.returncode, p.stderr.read().decode().strip())
        p.stdout.close()
        p.stderr.close()


def limit():
    # A sparse file tests the allocation request without committing the memory.
    resource.setrlimit(resource.RLIMIT_AS, (512 << 20, 512 << 20))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def reproduce(case):
    if case == 1:
        Path(".git").rmdir()
        put(".git", "gitdir: .admin\n")
        put(".admin/commondir", ".\n")
        put(home / ".admin/commondir", ".\n")
        put("foo")
        build("--only", "text")
        os.chdir(home)
        grep("needle", repo)
        put(".admin/info/exclude", "foo\n")
        grep("needle", repo)
        grep("--files", repo)
    elif case == 2:
        put("gone/file")
        put("keep/file")
        build("--only", "text", "--no-ignore")
        shutil.rmtree("gone")
        grep("--files", "gone")
        grep("-u", "needle", "gone", "keep")
    elif case == 3:
        put("a", "one\ntwo\n" + "x" * 1_100_000 + "\nthree\nfour\n")
        build("--only", "text")
        for flag in ["-o", "--count-matches"]:
            args = [flag, r"\At|e", "."]
            grep(*args)
            print(
                "whole",
                run(NG, "grep", *args, env=dict(os.environ, NG_NO_SPLIT="1")).stdout,
            )
    elif case == 4:
        put(".github/old.py", "def zebra(): pass\n")
        put(home / "other/song.py", SONG)
        build()
        Path(".github").rename(home / "old")
        Path(".github").symlink_to(home / "other")
        search()
        with server() as p:
            call(p, 1, "search", query="xylophone")
            print("MCP", repr(answer(p)))
    elif case == 5:
        put(".gitignore", "!.claude/\n")
        put(".claude/worktrees/b/file.py", SONG)
        build()
        search()
    elif case == 6:
        put("song.py", SONG)
        build()
        with server() as p:
            call(p, 1, "search", query="xylophone")
            print("warm", repr(answer(p)))
            Path("song.py").unlink()
            os.mkfifo("song.py")
            fresh = run(
                NG, "search", "xylophone", env=dict(os.environ, NG_NO_INDEX="1")
            )
            print("walk", fresh.returncode, fresh.stdout)
            call(p, 2, "search", query="xylophone")
            time.sleep(0.1)
            send(p, "notifications/cancelled", requestId=2)
            send(p, "ping", 3)
            print("reply within 1 s", bool(select.select([p.stdout], [], [], 1)[0]))
            p.stdin.close()
            try:
                p.wait(timeout=0.5)
            except sp.TimeoutExpired:
                print("still running after EOF")
            # The old candidate can still be waiting for a writer.
            fd = os.open("song.py", os.O_RDWR | os.O_NONBLOCK)
            try:
                p.wait(timeout=3)
                print("reply IDs", [json.loads(line)["id"] for line in p.stdout])
            finally:
                os.close(fd)
    elif case == 7:
        with server(4) as p:
            print("threads, children", counts(p))
            for i in range(4, 24):
                call(p, i)
                send(p, "notifications/cancelled", requestId=i)
            send(p, "ping", 24)
            print("barrier", receive(p)["id"])
            time.sleep(0.2)
            print("after cancellation", counts(p))
    elif case == 8:
        with server(1) as p:
            p.stdout.close()
            send(p, "ping", 2)
            p.stdin.close()
            try:
                p.wait(timeout=1)
            except sp.TimeoutExpired:
                print("still running after EOF, threads and children", counts(p))
                fd = os.open("pipe", os.O_RDWR | os.O_NONBLOCK)
                os.close(fd)
    elif case == 9:
        for name in ["a.txt", "b.txt"]:
            put(name, "xylophone " + " " * 600_000 + " end\n")
        cli = run(NG, "search", "xylophone").stdout
        print("CLI bytes", len(cli))
        with server() as p:
            for i in [1, 2]:
                if i == 2:
                    build()
                call(p, i, "search", query="xylophone")
                text = answer(p).encode()
                print("MCP bytes", len(text), "equals CLI", text == cli, text[-56:])
    elif case == 10:
        put("a.cpp", "void run() { foo(abc); }\n")
        build("--only", "text")
        rule = 'id: hello\nlanguage: cpp\nrule: {pattern: "foo($X)"}\nmessage: hi $X\nfix: bar($X)'
        for tool in [[NG, "ast"], ["ast-grep"]]:
            args = [*tool, "scan", "--json=stream", "--inline-rules", rule]
            result = run(*args)
            assert result.stdout == run(*args).stdout
            print(tool[-1], result.returncode, result.stdout.decode().strip())
    elif case in (11, 12, 13):
        put("file")
        put(".hid/f")
        put(".gitignore", "gen/\n")
        put("gen/f")
        build("--hidden", "--no-ignore")
        if case == 11:
            files = [f for f in cache.iterdir() if f.suffix != ".lock"]
            for f in files:
                tmp = Path(str(f) + ".tmp")
                tmp.touch()
                tmp.chmod(0o644)
            build("--hidden", "--no-ignore")
            for f in sorted(files):
                print(f.suffix, oct(stat.S_IMODE(f.stat().st_mode)))
            return
        for ext, flags in PARTS.items():
            f = next(cache.glob("*." + ext))
            original = f.read_bytes()
            args = [NG, "grep", *flags, "needle", "."]
            if case == 12:
                f.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
                print(ext, "first", run(*args).stderr)
                # Same explicit directory as the background rebuild, with a wait for completion.
                run(NG, "index", repo, "--only", "text").check_returncode()
                print(ext, "again", run(*args).stderr)
            else:
                run(*args, preexec_fn=limit).check_returncode()
                with f.open("r+b") as out:
                    out.seek(32)
                    size = struct.unpack_from("<Q", original, 32)[0]
                    out.write(struct.pack("<Q", size + (1 << 30)))
                    out.truncate(len(original) + (1 << 30))
                result = run(*args, preexec_fn=limit)
                print(ext, result.returncode, result.stderr.splitlines()[:1])
            f.write_bytes(original)
    elif case == 14:
        put(".gitignore", "gen/\n")
        put("gen/giant")
        os.truncate("gen/giant", (1 << 30) + 1)
        # Refused since the fix, with exit code 2.
        print(run(NG, "index", "--only", "text", "--no-ignore").stderr)
        print("ignored index bytes", next(cache.glob("*.ignored")).stat().st_size)
        grep("-u", "--files", ".")
    elif case == 16:
        with server(1) as p:
            run("sh", "-c", "echo needle > pipe").check_returncode()
            print("MCP", receive(p)["result"])
            for cmd in [[NG, "grep"], ["rg", "-n"]]:
                with sp.Popen(
                    [*cmd, "needle", "pipe"], stdout=sp.PIPE, stderr=sp.PIPE
                ) as reader:
                    run("sh", "-c", "echo needle > pipe").check_returncode()
                    print(cmd[-1], reader.communicate(timeout=3), reader.returncode)
    else:
        raise ValueError(case)


if __name__ == "__main__":
    os.sched_setaffinity(0, sorted(os.sched_getaffinity(0))[:2])
    for key in ["NG_NO_INDEX", "NG_NO_SPLIT", "NG_TRACE", "RIPGREP_CONFIG_PATH"]:
        os.environ.pop(key, None)
    for case in map(int, sys.argv[1:] or [*range(1, 15), 16]):
        print("Finding", case, flush=True)
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            repo, cache = home / "repo", home / "cache"
            (repo / ".git").mkdir(parents=True)
            os.environ.update(
                HOME=tmp,
                XDG_CONFIG_HOME=tmp + "/.config",
                NG_INDEX_DIR=str(cache),
                NG_AUTO_INDEX="0",
            )
            os.chdir(repo)
            try:
                reproduce(case)
            finally:
                os.chdir(ROOT)
