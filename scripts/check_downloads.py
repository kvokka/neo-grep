"""Exercise fetch-models in the fresh clone before the locked build."""

import hashlib
import os
from pathlib import Path
import signal
import subprocess
import sys
import time


FETCH = ["mise", "run", "fetch-models"]
MODELS = Path("models")
FIRST = MODELS / "shimmer/model.safetensors"


def interrupt(root):
    # Send the terminal's interrupt to the whole job once curl has written data.
    with subprocess.Popen(FETCH, env=dict(os.environ, CURL_HOME=str(root / "slow")),
                          start_new_session=True, stdout=sys.stderr) as task:
        try:
            deadline = time.monotonic() + 120
            while not any(p.stat().st_size for p in FIRST.parent.glob(FIRST.name + ".*")):
                if task.poll() is not None or time.monotonic() >= deadline:
                    sys.exit("Did not observe the first transfer. Check curl and the connection.")
                time.sleep(0.02)
            os.killpg(task.pid, signal.SIGINT)
            status = task.wait(timeout=10)
            if status not in (-signal.SIGINT, 130):
                sys.exit(f"Expected an interrupt, got exit {status}.")
        finally:
            if task.poll() is None:
                os.killpg(task.pid, signal.SIGTERM)
                try:
                    task.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    os.killpg(task.pid, signal.SIGKILL)
    if any(not path.is_dir() or path.is_symlink() for path in MODELS.rglob("*")):
        sys.exit("Unexpected partial download or replacement. Inspect models/ before cleanup.")
    print(f"Interrupted {FIRST} after data arrived, exit {status}. No partial files or replacements.")


def main():
    signal.signal(signal.SIGHUP, signal.default_int_handler)
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    root = Path.cwd().parent
    if MODELS.exists() or MODELS.is_symlink():
        sys.exit("Expected a fresh clone without models/.")
    refused = subprocess.run(FETCH, env=dict(os.environ, PATH=str(root / "no-curl")),
                             capture_output=True, timeout=30)
    sys.stderr.buffer.write(refused.stderr)
    if not refused.returncode or b"Missing curl." not in refused.stderr or MODELS.exists():
        sys.exit("Expected a missing curl error before any download.")
    print(f"Missing curl. Exit {refused.returncode}, no downloads.")
    interrupt(root)
    # The task verifies the pins before each rename. Record the four resulting files.
    subprocess.run(FETCH, check=True, stdout=sys.stderr, timeout=600)
    for model in ("shimmer", "blink-code-16M-int8"):
        for name in ("model.safetensors", "tokenizer.json"):
            path = MODELS / model / name
            with path.open("rb") as data:
                print(hashlib.file_digest(data, "sha256").hexdigest(), path)


if __name__ == "__main__":
    main()
