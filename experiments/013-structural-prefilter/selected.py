#!/usr/bin/env python3
"""Share of the bytes of the language that the literals of each `sg` query select: the files that `ng ast` parses.

Usage: selected.py CORPUS. The conditions are the ones that the tests in src/astquery.rs show for these queries, plus the
longest text of the pattern for `run`. `i:` marks a text that is compared without case, `|` separates alternatives.
"""
import os
import subprocess
import sys

CONDITIONS = {
    "ts": {
        "sg01": ["Effect", "runPromiseExit"], "sg04": ["yield"], "sg05": ["pipe"], "sg06": ["Error", "throw"],
        "sg07": ["Effect", "fail"], "sg08": ["import", "i:from", '"effect"'], "sg09": ["async", "=>"],
        "sg10": ["unknown", "i:as"], "sg12": ["==="], "sg13": ["i:interface"], "sg14": ["i:catch"],
        "sg15": ["i:function", "i:await"], "sg17": ["i:class", "i:console.log|console.debug"],
    },
    "tsx": {"sg03": ["useEffect"], "sg11": ["Button"], "sg16": ["useEffect", "setTimeout", "=>"]},
}
SUFFIXES = {"ts": (".ts", ".mts", ".cts"), "tsx": (".tsx",)}

os.chdir(sys.argv[1])
files = subprocess.run(["rg", "--files"], capture_output=True, text=True, stdin=subprocess.DEVNULL).stdout.splitlines()
for lang, queries in CONDITIONS.items():
    total, shares = 0, {name: [0, 0] for name in queries}
    for path in (f for f in files if f.endswith(SUFFIXES[lang])):
        content = open(path, "rb").read()
        lower = content.lower()
        total += len(content)
        for name, texts in queries.items():
            if all(any(part.encode() in (lower if t.startswith("i:") else content) for part in t.removeprefix("i:").split("|"))
                   for t in texts):
                shares[name][0] += 1
                shares[name][1] += len(content)
    for name, (count, size) in shares.items():
        print(f"{name}\t{count} files\t{100 * size / total:.1f} %")
