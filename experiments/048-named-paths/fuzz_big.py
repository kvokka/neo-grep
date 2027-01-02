#!/usr/bin/env python3
"""Compares `ng grep` with `rg -n` on files that are searched in pieces: 1 to 3 MB with NUL bytes, byte order marks and long
lines at random places and at the edges of the pieces. A file is named, or found from the index with -uuu or without.

Usage: fuzz_big.py NG SEED ROUNDS. Each round writes four files and makes 40 comparisons. Stops at the first difference.
What ripgrep prints of a file that it leaves at a NUL byte depends on the files that the same thread has read before: a buffer
that a long line made larger stays so, and more or fewer lines come out. So a difference counts only when a search of one file
alone shows it too."""
import signal
import tempfile
import os, random, re, shutil, subprocess, sys, time

from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "015-exact-path-fixes"))
from oracle import Oracle

oracle = Oracle()
N, seed0, rounds = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])


# Reuse only a child of our private directory, even when a PID is reused.
def interrupted(signum, _frame):
    sys.exit(128 + signum)


for sig in (signal.SIGHUP, signal.SIGTERM):
    signal.signal(sig, interrupted)
scratch = tempfile.TemporaryDirectory(prefix="ng-fuzz-")
base = scratch.name + "/case"
E = {k: v for k, v in os.environ.items() if not k.startswith("NG_")}
E |= {"HOME": base, "NG_INDEX_DIR": base + "/cache", "NG_AUTO_INDEX": "0", "NG_TRACE": "1"}
OLD = 1000000000
PIECES = [60 << 10, 64 << 10, 16 * (60 << 10)]
words = [b"needle", b"Needle", b"foo(bar)", b"a1 b22", b"caf\xc3\xa9", b"\xff\xfe", b"\xef\xbb\xbf", b"\r"]
patterns = ["needle", "(need)le", "^(needle|foo)", r"(\w+)\((bar)\)", r"(a(\d))( b)?", "(?P<x>n)eedle$", "(caf.)", r"\b(foo)\b", "^$", "absent",
            r"needle\x20?(x)?", "[^a-z0-9 ]e", r"(?i)(NEEDLE)", r"e\s", r"(a|b|c)\d+$"]
flags = ["-c", "-l", "-o", "-i", "-w", "-x", "-v", "-a", "-N", "-H", "-I", "-q", "-S", "-M 20", "-F", "--count-matches", "-C 1", "-U", "--crlf", "-m 2",
         "-j 1", "-b", "--column", "-r <$1>", "--sort path", "--json", "-0", "--trim"]


def content(R):
    kind = R.choice(["lines", "lines", "binary", "long"])
    size = R.randrange(1 << 20, 3 << 20)
    unit = b"".join(b"".join(R.choice([b"hay ", b"x", b" ", b"y1 "]) for _ in range(R.randrange(30))) + b"\n" for _ in range(50))
    if kind == "binary":
        unit = unit.replace(b" ", b"\0", R.randrange(1, 400))
    if kind == "long":
        unit = unit.replace(b"\n", b" ", R.choice([49, 50]))
    data = bytearray((unit * (size // len(unit) + 1))[:size])
    for _ in range(R.choice([0, 1, 2, 5, 30])):
        at = R.choice([R.randrange(size), R.randrange(70_000), R.choice(PIECES) * R.randrange(1, 12) + R.randrange(-9, 9), size - 8])
        put = R.choice([*words, b"\0", b"\0", b"\0needle", b"needle\0", b"\nneedle\n", b"\n\0needle\n"])
        at = min(at, size - len(put))
        data[at : at + len(put)] = put
    return R.choice([b""] * 8 + [b"\xef\xbb\xbf", b"\0", b"needle\n"]) + bytes(data)


def run(p, a, **more):
    r = oracle.search(s, p, a, base + "/r", E | more)
    if r is None:
        return None
    out = re.sub(rb'"elapsed":{[^}]*}', b"", re.sub(rb'{[^\n]*"elapsed_total":[^\n]*\n', b"", r.stdout))
    return out if "--sort" in a else sorted(re.split(rb"(?<=[\n\0])", out)), r.returncode, r.stderr


total = indexed = with_output = 0
for s in range(seed0, seed0 + rounds):
    R = random.Random(s)
    if os.path.exists(base):
        shutil.rmtree(base)
    os.makedirs(base + "/r/.git")
    for name in "abcd":
        with open(f"{base}/r/{name}", "wb") as f:
            f.write(content(R) if name != "d" or R.random() < 0.5 else b"a needle\n")
    for name in "abcd", "", ".git":
        for path in name if name == "abcd" else [name]:
            os.utime(f"{base}/r/{path}", (OLD, OLD))
    time.sleep(0.03)  # a file that changes while the index is built stays dirty
    subprocess.run([N, "index", "--only", "text", "--hidden", "--no-ignore"], cwd=base + "/r", env=E, capture_output=True, check=True)
    for _ in range(20):
        a = [x for f in R.sample(flags, R.choice([0, 0, 1, 1, 2, 3])) for x in f.split(" ")]
        paths = R.choice([["a"], ["b"], ["c"], ["./a"], R.sample("abcd", 2), list("abcd"), [], [], ["."]])
        if R.random() < 0.5 and "-a" not in a:
            a.append("-uuu")
        a += ["-e", R.choice(patterns), *paths]
        r = run(["rg", "-n"], a)
        if r is None:
            continue
        for more in {}, {"NG_NO_INDEX": "1"}:
            g = run([N, "grep"], a, **more)
            alone = [[*a, "-g", name] for name in "abcd"] if paths in ([], ["."]) else []
            same = g[:2] == r[:2]
            if not same and alone:
                for b in alone:
                    single = run(["rg", "-n"], b)
                    if single is None or single[:2] != run([N, "grep"], b, **more)[:2]:
                        break
                else:
                    same = True
                if single is None:
                    continue
            if not same:
                print("DIFF seed", s, a, more, "exit", g[1], r[1])
                if isinstance(g[0], list):
                    print("  ng only", [x[:200] for x in g[0] if x not in r[0]][:5], "\n  rg only", [x[:200] for x in r[0] if x not in g[0]][:5])
                print("  rg says", r[2][:300])
                sys.exit(1)
            total, indexed, with_output = total + 1, indexed + (b"trace: candidates" in g[2]), with_output + (len(r[0]) > 1)
scratch.cleanup()
oracle.finish(total, "indexed", indexed, "with output", with_output)
