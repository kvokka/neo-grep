#!/usr/bin/env python3
"""aslr.py BIN...: how random the load address of each binary is, over 3,000 starts of `BIN mcp`, which waits for input."""
import os, subprocess, sys

for binary in sys.argv[1:]:
    seen = set()
    for _ in range(3000):
        child = subprocess.Popen([binary, "mcp"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        name = os.path.realpath(binary)
        while not (rows := [row for row in open(f"/proc/{child.pid}/maps") if row.rstrip().endswith(name)]):
            if child.poll() is not None:
                sys.exit(f"{binary} exited before sampling ({child.returncode})")
        seen.add(int(rows[0].split("-")[0], 16))
        child.kill()
        child.communicate()
    fixed = min((address & -address) for address in seen)
    spread = (max(seen) - min(seen)) // fixed + 1
    print(f"{binary}: {len(seen)} addresses in 3,000 starts, a multiple of {fixed >> 10} KB, {spread.bit_length() - 1} bits or more")
