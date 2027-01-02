#!/usr/bin/env python3
"""Compares `ng grep` with `rg -n` on files that the user names, with NUL bytes and with very long lines.

Usage: fuzz_named.py NG SEED ROUNDS [nul] [long]      (ripgrep 16 on PATH; without a mode, each round has one of them)
Each round writes one file of 5 bytes to 6 MB and a small one, and makes 24 comparisons: output byte for byte, and exit code.
  nul   NUL bytes at the start, around 64 KB, in the middle, at the end, in the line that matches and outside of it
  long  lines from 1 KB to the whole file, with matches at the edges of the pieces and at both ends of a line
At the end: how many comparisons were answered in pieces, as a stream that looks like a mapped file, and from a file read whole.
Stops at the first difference."""
import signal
import tempfile
import os, random, re, shutil, subprocess, sys

from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "015-exact-path-fixes"))
from oracle import Oracle

oracle = Oracle()
N, seed0, rounds, modes = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4:] or ["nul", "long"]


# Reuse only a child of our private directory, even when a PID is reused.
def interrupted(signum, _frame):
    sys.exit(128 + signum)


for sig in (signal.SIGHUP, signal.SIGTERM):
    signal.signal(sig, interrupted)
scratch = tempfile.TemporaryDirectory(prefix="ng-fuzz-")
base = scratch.name + "/case"
E = {k: v for k, v in os.environ.items() if not k.startswith("NG_")} | {"HOME": base, "NG_AUTO_INDEX": "0", "NG_TRACE": "1"}
PIECE, FIRST, TAIL = 60 << 10, 64 << 10, 4 << 10
words = [b"needle", b"Needle", b"need", b"foo(bar)", b" needle ", b"caf\xc3\xa9", b"\xc3\xa9needle", b"\xff\xfe", b"\xef\xbb\xbf", b"9needle9", b"ne\xe2\x84\xaadle", b"\r"]
# Of a bounded length, with and without a look around, and of an unbounded one.
patterns = ["needle", "needle", "(need)le", "^needle", "needle$", r"\bneedle\b", r"\Bneedle", "^(needle|foo)", "caf.", r"\d\w{6}\d", "n.{0,40}e", "x{30,60}needle",
            "^$", "^", "$", "^.", ".$", "absent", "a.sent", r"needle.*x", r"^.*needle$", r"\w+needle", r"foo\(\w+\)", "[^a-z0-9 ]e", r"(?i)NEEDLE", r"\Aneedle", r"needle\z", r"needle\s", "ba?sent", "n{3000}", ".{0,900}needle.{900}"]
flags = ["-a", "-c", "--count-matches", "-o", "-v", "-U", "-l", "--files-without-match", "-q", "--json", "-b", "-A 1", "-B 1", "-C 2", "-C 1", "--binary", "-m 1", "-m 3",
         "-i", "-S", "-w", "-x", "-N", "-H", "-M 100", "-M 300000", "-F", "-0", "--trim", "--column", "--vimgrep", "--crlf", "--passthru", "-r <$0>", "--heading",
         "--color always", "-j 1", "-j 2", "-uuu", "--max-columns-preview -M 20", "--multiline-dotall -U", "--no-messages"]
MARKS = (b"\xef\xbb\xbf", b"\xff\xfe")
USED = re.compile(rb"search in pieces|search as mapped")


def content(R, mode):
    size = int(5 * (6 << 20) ** R.random()) if R.random() < 0.4 else R.randrange(1 << 20, 6 << 20)
    size = min(size, 6 << 20)
    unit = b"".join(b"".join(R.choice([b"hay ", b"x", b" ", b"y1 ", b"\xc3\xa9"]) for _ in range(R.randrange(40))) + b"\n" for _ in range(60))
    if mode == "long" or R.random() < 0.2:
        unit = unit.replace(b"\n", b" ")
    data = bytearray((unit * (size // len(unit) + 1))[:size])
    if mode == "long":
        for _ in range(R.choice([0, 0, 1, 2, 5, 20, 60])):  # line breaks, many of them near the edges that the pieces see
            near = R.choice([0, TAIL, -TAIL, PIECE // 2])
            data[max(0, min(size - 1, R.choice([R.randrange(size), PIECE * R.randrange(0, size // PIECE + 1) + near + R.randrange(-7, 8)])))] = 10
    places = [0, size - 1, size // 2, FIRST - 1, FIRST, FIRST + 1, R.randrange(min(size, FIRST)), *(R.randrange(size) for _ in range(4))]
    places += [PIECE * R.randrange(0, size // PIECE + 1) + R.choice([0, TAIL]) + R.randrange(-12, 12) for _ in range(6)]
    puts = [*words, b"needle", b"\nneedle", b"needle\n", b"\nneedle\n", b"x" * 45 + b"needle", b"n" * 3000, b"\n"]
    if mode == "nul":
        puts += [b"\0"] * 8 + [b"\0needle", b"needle\0", b"\n\0\n", b"\0\n", b"nee\0dle", b"\n\0needle\n", b"\0" * 5000]
    for _ in range(R.choice([0, 1, 2, 3, 6, 30])):
        put = R.choice(puts)
        at = max(0, min(R.choice(places), size - len(put)))
        data[at : at + len(put)] = put
    if mode == "nul" and R.random() < 0.15:
        data = data.replace(b" ", b"\0")
    if R.random() < 0.3:
        data += R.choice([b"\n", b"needle", b"\0", b"\n\n", b"needle\n"] if mode == "nul" else [b"\n", b"needle", b"\n\n", b"needle\n"])
    return R.choice([b""] * 12 + [b"\xef\xbb\xbf", b"\xff\xfe", b"needle\n"]) + bytes(data)


def run(p, a):
    r = oracle.search(seed, p, a, base, E)
    if r is None:
        return None
    return re.sub(rb'"elapsed":{[^}]*}', b"", re.sub(rb'{[^\n]*"elapsed_total":[^\n]*\n', b"", r.stdout)), r.returncode, r.stderr


count = {"pieces": 0, "pieces, a NUL byte": 0, "pieces, a long line": 0, "as mapped": 0, "whole": 0, "with output": 0, "ripgrep unlike itself": 0}
total = 0
for seed in range(seed0, seed0 + rounds):
    R = random.Random(seed)
    if os.path.exists(base):
        shutil.rmtree(base)
    os.mkdir(base)
    mode = R.choice(modes)
    data = content(R, mode)
    open(base + "/f", "wb").write(data)
    open(base + "/small", "wb").write(R.choice([b"a needle\n", b"\0\nneedle\n", b"hay"]))
    has_long = max(map(len, data.split(b"\n"))) > FIRST
    for _ in range(24):
        pool = flags[:18] if R.random() < 0.6 else flags
        a = [x for f in R.sample(pool, R.choice([0, 0, 1, 1, 1, 2, 3])) for x in f.split(" ")]
        # In ripgrep the later one of -a and the third -u or --binary wins.
        a = [x for x in a if x != "-a"] if "-uuu" in a or "--binary" in a else a
        a += ["-e", R.choice(patterns), *R.choice([["f"]] * 6 + [["./f"], ["f", "small"], ["small", "f"], ["f", "f"]])]
        names = [x for x in a if x in ("f", "./f", "small")]
        if len(names) > 1:
            a = ["--sort", "path", *a]
        r = run(["rg", "-n"], a)
        if r is None:
            continue
        g = run([N, "grep"], [x for x in a if x != "--binary"])  # `ng` has no such flag, and for a named file it changes nothing
        used = set(USED.findall(g[2]))
        same = g[:2] == r[:2]
        if not same and len(names) > 1 and data.startswith(MARKS):
            # ripgrep reads a file with a mark through the buffer of the thread, which a long line in the file before has made
            # larger, and then finds the NUL byte earlier. So each file alone must show the difference.
            rest, unlike = [x for x in a if x not in names], 0
            for name in names:
                x = run(["rg", "-n", "-H"], [*rest, name])
                if x is None:
                    break
                y = run([N, "grep", "-H"], [x for x in rest if x != "--binary"] + [name])
                unlike += x[:2] != y[:2]
            if x is None:
                continue
            count["ripgrep unlike itself"] += 1
            same = not unlike
        if not same:
            at = next((i for i, (x, y) in enumerate(zip(g[0], r[0])) if x != y), min(len(g[0]), len(r[0])))
            print("DIFF seed", seed, mode, a, "size", len(data), "exit", g[1], r[1], "bytes", len(g[0]), len(r[0]), "from", at, used)
            print("  ng", g[0][max(0, at - 60) : at + 100], "\n  rg", r[0][max(0, at - 60) : at + 100], "\n  rg says", r[2][:300], "\n  ng says", g[2][-300:])
            sys.exit(1)
        total += 1
        pieces = b"search in pieces" in used
        count["pieces"] += pieces
        count["pieces, a NUL byte"] += pieces and b"\0" in data
        count["pieces, a long line"] += pieces and has_long
        count["as mapped"] += b"search as mapped" in used
        count["whole"] += not used
        count["with output"] += len(r[0]) > 0
scratch.cleanup()
oracle.finish(total, count)
