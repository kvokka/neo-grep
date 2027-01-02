"""Build once per working directory. Admit only queries answered from that build."""

import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys


def run(binary, args):
    build = args[0] == "index"
    tree = Path(args[1] if build else ".").resolve(strict=True)
    cache = Path(os.environ["NG_INDEX_DIR"]) / hashlib.sha256(bytes(tree)).hexdigest()
    if build:
        cache.mkdir()
    env = dict(os.environ, NG_INDEX_DIR=str(cache), NG_AUTO_INDEX="0", NG_TRACE="1")
    env.pop("NG_NO_INDEX", None)
    if not build:
        parts(cache)
    process = subprocess.run([binary, *args], env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=600)
    log = process.stderr.decode(errors="replace")
    if process.returncode:
        sys.exit(f"ng {args[0]} failed ({process.returncode}) for {tree}: {log}")
    if build:
        text, semantic = parts(cache)
        if (f"ng: index written to {text}" not in log.splitlines()
                or f"ng: semantic index written to {semantic}" not in log.splitlines()):
            sys.exit(f"Missing index build evidence for {tree}")
        return

    events = re.findall(r"^ng trace: (.*): [0-9]+[.][0-9]+ ms$", log, re.M)
    required = ["open the semantic index", "read the semantic index", "wait for the list of files"]
    if ([e for e in events if e in required] != required or "open the text index" not in events
            or any(e.startswith(("walk", "encode files", "chunk ")) for e in events)
            or len(events) != len(log.splitlines())):
        sys.exit(f"Unverified semantic index read for {tree}: {log}")
    sys.stdout.buffer.write(process.stdout)


def parts(cache):
    paths = []
    for extension in ("idx", "sem"):
        files = list(cache.glob(f"*.{extension}"))
        if len(files) != 1 or not files[0].is_file() or files[0].is_symlink() or not files[0].stat().st_size:
            sys.exit(f"Missing or ambiguous .{extension} index in {cache}")
        paths.append(files[0])
    return paths


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2:])
