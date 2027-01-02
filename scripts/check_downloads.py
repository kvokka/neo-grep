"""Exercise fetch-models in the fresh clone or a separate copy of its download task."""

from contextlib import chdir
import ctypes
import hashlib
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time


RETRY_SECONDS = 600
FETCH = ["mise", "run", "fetch-models"]
MODELS = Path("models")
FIRST = MODELS / "shimmer/model.safetensors"


def finished(task):
    if task.poll() is None:
        return False
    # mise can exit before its shell. As the Linux subreaper we inherit
    # the remaining workers. Reap only children in this job's group.
    try:
        while os.waitpid(-task.pid, os.WNOHANG)[0]:
            pass
    except ChildProcessError:
        return True
    return False


def stop(task):
    for sig in (signal.SIGTERM, signal.SIGKILL):
        if finished(task):
            return
        try:
            os.killpg(task.pid, sig)
        except ProcessLookupError:
            pass
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            if finished(task):
                return
            time.sleep(0.01)
    sys.exit("Download workers did not exit. Inspect the disposable profile before cleanup.")


def download(root, *, slow=False, conflict=None):
    env = dict(os.environ, CURL_HOME=str(root / "slow")) if slow else os.environ
    task = subprocess.Popen(FETCH, env=env, start_new_session=True, stdout=sys.stderr,
                            stderr=subprocess.PIPE if conflict else None)
    try:
        if conflict:
            _, error = task.communicate(timeout=RETRY_SECONDS)
            sys.stderr.buffer.write(error)
            if (task.returncode != 1 or f"Cannot install {conflict}.".encode() not in error
                    or b"aside and retry mise run fetch-models" not in error):
                sys.exit(f"Expected refusal at {conflict} with retry advice, got exit {task.returncode}.")
            return task.returncode
        if slow:
            deadline = time.monotonic() + 120
            while not any(p.stat().st_size for p in FIRST.parent.glob(FIRST.name + ".*")):
                if task.poll() is not None or time.monotonic() >= deadline:
                    sys.exit("Did not observe the first transfer. Check curl and the connection.")
                time.sleep(0.02)
            os.killpg(task.pid, signal.SIGINT)
        status = task.wait(timeout=10 if slow else RETRY_SECONDS)
        if not slow:
            if status:
                sys.exit(f"Model retry failed with exit {status}.")
            return
        if status not in (-signal.SIGINT, 130):
            sys.exit(f"Expected an interrupt, got exit {status}.")
    finally:
        # A second interrupt must not abandon the shell during cleanup.
        mask = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGHUP, signal.SIGINT, signal.SIGTERM})
        try:
            stop(task)
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, mask)
    if any(not path.is_dir() or path.is_symlink() for path in MODELS.rglob("*")):
        sys.exit("Unexpected partial download or replacement. Inspect models/ before cleanup.")
    print(f"Interrupted {FIRST} after data arrived, exit {status}. No partial files or replacements.")


def digest(path):
    if path.is_symlink() or not path.is_file():
        sys.exit(f"Expected a regular file at {path}.")
    with path.open("rb") as data:
        return hashlib.file_digest(data, "sha256").hexdigest()


def payloads():
    return {MODELS / model / name: digest(MODELS / model / name)
            for model in ("shimmer", "blink-code-16M-int8")
            for name in ("model.safetensors", "tokenizer.json")}


def tokenizer(root):
    expected = payloads()
    copy = Path(tempfile.mkdtemp(prefix="tokenizer-", dir=root / "tmp"))
    (copy / "scripts").mkdir()
    for name in ("mise.toml", "mise.lock", "tasks.toml", "scripts/fetch-models.sh"):
        shutil.copyfile(name, copy / name)
    print(f"Testing mise run fetch-models in STAND/tmp/{copy.name}")
    with chdir(copy):
        subprocess.run(["mise", "trust"], check=True, timeout=30, stdout=sys.stderr)
        dest = FIRST.with_name("tokenizer.json")
        dest.parent.mkdir(parents=True)
        target = copy / "target"
        for kind, folder, backup in (("directory", dest, "saved-directory"), ("symlink", target, "saved-link")):
            folder.mkdir()
            keep = folder / "keep"
            keep.write_bytes(b"unrelated")
            if kind == "symlink":
                dest.symlink_to(target)
            before = dest.lstat()
            allowed = set(MODELS.rglob("*")) | {FIRST}
            status = download(root, conflict=dest)
            if (not os.path.samestat(before, dest.lstat()) or (kind == "symlink" and dest.readlink() != target)
                    or list(folder.iterdir()) != [keep] or keep.is_symlink()
                    or keep.read_bytes() != b"unrelated" or digest(FIRST) != expected[FIRST]
                    or set(MODELS.rglob("*")) != allowed):
                sys.exit(f"Unexpected change after refusal at {dest}. Inspect the copy before cleanup.")
            dest.rename(backup)
            print(f"{kind} at {dest} refused, exit {status}. Contents preserved. Moved to {backup}.")
        download(root)
        if payloads() != expected:
            sys.exit("Retry differs from the locked build inputs.")
        for path, checksum in expected.items():
            print(checksum, path)
        print("Tokenizer retry passed.")


def main(*args):
    signal.signal(signal.SIGHUP, signal.default_int_handler)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    # PR_SET_CHILD_SUBREAPER applies to this controller alone.
    if ctypes.CDLL(None, use_errno=True).prctl(36, 1, 0, 0, 0):
        raise OSError(ctypes.get_errno(), "cannot supervise downloads")
    root = Path.cwd().parent
    if args == ("tokenizer",):
        return tokenizer(root)
    if args:
        sys.exit("Expected no arguments or tokenizer.")
    if MODELS.exists() or MODELS.is_symlink():
        sys.exit("Expected a fresh clone without models/.")
    refused = subprocess.run(FETCH, env=dict(os.environ, PATH=str(root / "no-curl")),
                             capture_output=True, timeout=30)
    sys.stderr.buffer.write(refused.stderr)
    if not refused.returncode or b"Missing curl." not in refused.stderr or MODELS.exists():
        sys.exit("Expected a missing curl error before any download.")
    print(f"Missing curl. Exit {refused.returncode}, no downloads.")
    download(root, slow=True)
    # The task verifies the pins before each rename. Record the four resulting files.
    download(root)
    for path, checksum in payloads().items():
        print(checksum, path)


if __name__ == "__main__":
    main(*sys.argv[1:])
