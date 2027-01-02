"""Check collisions, competing writers and recovery in independent disposable repositories."""

import errno
import json
import os
from pathlib import Path
import re
import resource
import signal
import stat
import subprocess
import sys
import tempfile
import time


def snapshot(paths):
    def entry(path):
        info = path.lstat()
        data = path.readlink() if stat.S_ISLNK(info.st_mode) else path.read_bytes()
        return info.st_ino, info.st_ctime_ns, info.st_mode, data

    return {path: entry(path) for path in paths}


def build(repo, *flags):
    subprocess.run(["ng", "index", *flags], cwd=repo, check=True, timeout=30, stdout=sys.stderr)


def outputs(repo):
    text, = repo.glob("*.idx")
    semantic, = repo.glob("*.sem")
    return text, semantic


def private_files(paths):
    current = snapshot(paths)
    for path, (_, _, mode, data) in current.items():
        if not stat.S_ISREG(mode) or stat.S_IMODE(mode) != 0o600 or not data:
            sys.exit(f"Expected a nonempty regular file with mode 0600 at {path.name}.")
    return current


def published(paths, before):
    current = private_files(paths)
    for path, (inode, _, mode, _) in current.items():
        if inode == before[path][0]:
            sys.exit(f"Build did not replace {path.name}.")
        print(f"{path.name} mode {stat.S_IMODE(mode):04o} inode {before[path][0]} -> {inode}")
    return current


def compare(repo, protected, semantic=False):
    query = ["ng", "search", "charge", "."] if semantic else ["ng", "grep", "-t", "rust", "charge", "."]
    expected = "read the semantic index" if semantic else "candidates"
    indexed = subprocess.run(query, cwd=repo, env=dict(os.environ, NG_TRACE="1"),
                             capture_output=True, check=True, timeout=30)
    sys.stderr.buffer.write(indexed.stderr)
    assert snapshot(protected) == protected
    trace = indexed.stderr.decode().splitlines()
    if any(line.startswith("ng trace: walk") for line in trace):
        sys.exit("Fallback walk. Let the tree settle before rebuilding.")
    # A late read error can discard the entire answer without tracing a walk.
    if any(not line.startswith("ng trace: ") for line in trace):
        sys.exit("Fallback or unexpected diagnostic. Inspect the index before retrying.")
    if sum(bool(re.fullmatch(rf"ng trace: {expected}: [0-9]+[.][0-9]+ ms", line)) for line in trace) != 1:
        sys.exit(f"Missing or ambiguous index evidence for {query[1]}.")
    walked = subprocess.run(query, cwd=repo, env=dict(os.environ, NG_NO_INDEX="1"),
                            stdout=subprocess.PIPE, check=True, timeout=30)
    prefix = b"shop.rs:1-1\n1: " if semantic else b"./shop.rs:1:"
    if indexed.stdout != walked.stdout or walked.stdout != prefix + b"fn checkout() { charge(order); }\n":
        sys.exit("The indexed answer or the independent walk differs from the fixture.")
    assert snapshot(protected) == protected
    print("Query", *query)
    print(f"Index evidence: {expected}. Checked all diagnostics, no fallback. Answer matches NG_NO_INDEX=1.")
    print("Indexed", json.dumps(indexed.stdout.decode()))
    print("Walked", json.dumps(walked.stdout.decode()))


def collisions(repo, source):
    unrelated = repo / "keep"
    unrelated.write_bytes(b"unrelated")
    protected = snapshot([source, unrelated])
    build(repo)
    paths = outputs(repo)
    pending = [path.with_name(path.name + ".tmp") for path in paths]
    assert snapshot(protected) == protected
    prior = snapshot(paths)
    for kind in ("files", "links"):
        for path in pending:
            if kind == "files":
                with path.open("xb") as file:
                    file.write(path.name.encode())
            else:
                # Only remove our own intact fixture, even in this private tree.
                assert snapshot([path])[path] == protected[path]
                target = repo.parent / path.name
                with target.open("xb") as file:
                    file.write(target.name.encode())
                path.unlink()
                path.symlink_to(target)
                protected.update(snapshot([target]))
            protected.update(snapshot([path]))
        for attempt in (1, 2):
            # Both publication renames change the root's mtime on every build.
            time.sleep(3)
            build(repo)
            assert snapshot(protected) == protected
            print(kind, attempt, "unchanged", *(p.name for p in pending), "and protected data")
            prior = published(paths, prior)
            compare(repo, protected | prior)
            compare(repo, protected | prior, semantic=True)


def contend(left, right, before):
    # Hold the winner's Git settings read open outside the tree until the other writer exits.
    pipe = left.parent.parent / ".gitconfig"
    os.mkfifo(pipe)
    with subprocess.Popen(["ng", "index"], cwd=left, stdout=sys.stderr) as first:
        try:
            deadline = time.monotonic() + 5
            while True:
                try:
                    writer = os.open(pipe, os.O_WRONLY | os.O_NONBLOCK)
                    break
                except OSError as error:
                    if error.errno != errno.ENXIO or first.poll() is not None or time.monotonic() >= deadline:
                        raise
                    time.sleep(0.01)
            with os.fdopen(writer, "w"):
                pipe.unlink()
                second = subprocess.run(["ng", "index"], cwd=right, capture_output=True, timeout=5)
                sys.stderr.buffer.write(second.stderr)
                second.check_returncode()
                assert not second.stdout and second.stderr == b"ng: another process is building the index\n"
                assert first.poll() is None and snapshot(before) == before
                print("right exited", second.returncode, "while left was running. Both indexes unchanged.")
            first.wait(timeout=30)
            assert first.returncode == 0
            print("left exited", first.returncode)
        finally:
            if first.poll() is None:
                first.terminate()
                try:
                    first.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    first.kill()


def shared(repo, source):
    original = snapshot([source])
    left, right = repo / "left", repo / "right"
    for directory in (left, right):
        directory.mkdir()
        build(directory)
        assert snapshot(original) == original
    paths = outputs(repo)
    for directory in (left, right):
        assert (directory / paths[0].with_suffix(".lock").name).is_file()
    # Keep both launch locks. Recent locks and Git rules can force a walk.
    time.sleep(3)
    before = snapshot(paths)
    contend(left, right, original | before)
    replacement = published(paths, before)
    assert snapshot(original) == original
    compare(repo, original | replacement)
    compare(repo, original | replacement, semantic=True)


def failed_writes(repo, text):
    result = subprocess.run(
        ["/bin/sh", "-ec", 'trap "" XFSZ; ulimit -f 0; exec ng index'],
        cwd=repo, capture_output=True, timeout=30,
    )
    sys.stderr.buffer.write(result.stderr)
    error = "File too large (os error 27)"
    expected = (f"ng: cannot build text index {text.name}: {error}\n"
                f"ng: cannot build semantic index for {repo}: {error}\n")
    if result.returncode != 2 or result.stdout or result.stderr != os.fsencode(expected):
        sys.exit("Expected exit 2 and separate file size errors for the text and semantic indexes.")
    print("ng index with a zero file size limit and SIGXFSZ ignored exited 2.")
    print("Text index write failed. File too large.")
    print("Semantic index write failed. File too large.")


def interrupted_write(repo, names):
    # Linux delivers SIGXFSZ on the write following the short write.
    size = 128

    def limit():
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_FSIZE, (size, size))

    result = subprocess.run(
        ["ng", "index", "--only", "semantic"], cwd=repo, preexec_fn=limit,
        capture_output=True, timeout=30,
    )
    if result.returncode != -signal.SIGXFSZ or result.stdout or result.stderr:
        sys.exit("Expected SIGXFSZ during the semantic write.")
    partial, = set(repo.iterdir()) - names
    saved = private_files([partial])
    if not partial.name.startswith(".ng-") or len(saved[partial][3]) != size:
        sys.exit("Expected a partial index at the file size limit.")
    print(f"SIGXFSZ stopped ng index --only semantic. Partial file {size} bytes, mode 0600.")
    return saved


def recovery(repo, source, *, interrupt):
    protected = snapshot([source])
    for name in ("keep", "notes"):
        other = repo / name
        other.write_bytes(b"unrelated")
        protected.update(snapshot([other]))
    # Create the lock and let Git rules and directory timestamps settle before indexing.
    build(repo)
    time.sleep(3)
    build(repo)
    text, semantic = outputs(repo)
    prior = private_files([text, semantic])
    names = set(repo.iterdir())

    def check_answers(indexes):
        expected = protected | indexes
        if snapshot(expected) != expected or set(repo.iterdir()) != names:
            sys.exit("Unexpected change to the indexes, source, partial file or unrelated data.")
        if not interrupt:
            compare(repo, expected)
        compare(repo, expected, semantic=True)

    print("Before the interruption" if interrupt else "Before the failed writes")
    check_answers(prior)
    if interrupt:
        partial = interrupted_write(repo, names)
        protected.update(partial)
        names.update(partial)
    else:
        failed_writes(repo, text)
    check_answers(prior)
    print("Both indexes, source and unrelated files unchanged.")
    print("Retry ng index --only semantic" if interrupt else "Retry ng index")
    time.sleep(3)
    if interrupt:
        build(repo, "--only", "semantic")
        replacement = published([semantic], prior)
        check_answers(prior | replacement)
        print("Retry replaced the semantic index. Text index and partial file unchanged.")
    else:
        build(repo)
        check_answers(published([text, semantic], prior))
        print("Retry replaced both indexes.")


if __name__ == "__main__":
    signal.signal(signal.SIGHUP, signal.default_int_handler)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    home = Path(tempfile.mkdtemp(dir=os.environ["TMPDIR"]))
    repo = home / "repo"
    os.environ.pop("NG_NO_INDEX", None)
    os.environ.update(HOME=str(home), NG_INDEX_DIR="", NG_AUTO_INDEX="0")
    subprocess.run(["git", "init", "-q", repo], check=True, timeout=10, stdout=sys.stderr)
    source = repo / "shop.rs"
    source.write_bytes(b"fn checkout() { charge(order); }\n")
    case, = sys.argv[1:]
    if case in ("failed", "interrupted"):
        recovery(repo, source, interrupt=case == "interrupted")
        print("Semantic retry passed." if case == "interrupted" else "Combined retry passed.")
    else:
        {"collisions": collisions, "shared": shared}[case](repo, source)
        print(case, "passed. Source unchanged.")
