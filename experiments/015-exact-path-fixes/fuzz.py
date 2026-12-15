#!/usr/bin/env python3
"""Compares `ng grep` with `rg -n` on random trees, ignore files, flags and edits.

Usage: fuzz.py NG SEED ROUNDS. Stops at the first difference and prints the seed. Each round is 30 comparisons.
"""

import os, random, shutil, subprocess, sys, re, time

N = sys.argv[1]
seed0 = int(sys.argv[2])
rounds = int(sys.argv[3])
base = f"/tmp/ngfuzz-{seed0}"
OLD = 1000000000
names = ["a", "b", "src", "skip", ".h", "x.rs", "y.ts", "z.txt", ".c.rs", "w.log", "deep"]
rules = [
    "skip",
    "skip/",
    "*.log",
    "*.rs",
    "!x.rs",
    "/a",
    "/src/",
    "src/skip",
    "src/*.ts",
    "!.h",
    "!.h/",
    "**/deep",
    "a/**",
    "!*.log",
    ".c.rs",
    "!.c.rs",
    "b/",
    "{bad",
    "#c",
    "deep/*",
    "!deep/x.rs",
    "x.rs",
]
globs = [
    "*.rs",
    "!*.rs",
    "src/**",
    "!src",
    "src",
    "/a",
    "skip",
    "*.log",
    "**/deep/**",
    ".h",
    "!x.rs",
    "a/*",
    "*",
    ".c.rs",
    "!deep/",
    "**/*.ts",
    "{a,b}/**",
    "*.{rs,ts}",
    "x.rs",
]
types = ["rust", "ts", "txt", "log", "md"]


def env():
    e = dict(os.environ)
    for k in list(e):
        if k.startswith("NG_") or "GIT_" in k:
            del e[k]
    e.update(
        HOME=base + "/home",
        XDG_CONFIG_HOME=base + "/home/.config",
        NG_INDEX_DIR=base + "/cache",
        NG_AUTO_INDEX="0",
        NG_TRACE="1",
    )
    return e


E = env()


def run(p, a, cwd):
    r = subprocess.run(p + a, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, env=E)
    return sorted(r.stdout.split(b"\n")), r.returncode, r.stderr


def put(p, t, old=None):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(t)
    if old:
        os.utime(p, (OLD, OLD))


def rdir(R, root):
    ds = [d for d, _, _ in os.walk(root) if "/.git" not in d]
    return R.choice(ds)


def rfile(R, d):
    return os.path.join(d, R.choice(names))


def rulefile(R, root):
    k = R.random()
    d = root if R.random() < 0.5 else rdir(R, root)
    n = R.choice([".gitignore", ".ignore", ".rgignore"])
    if k < 0.1:
        d = base + "/up"
    if k > 0.9:
        return base + "/home/.config/git/ignore"
    if k > 0.82:
        return root + "/.git/info/exclude"
    return os.path.join(d, n)


def edit(R, root):
    k = R.randrange(12)
    try:
        if k <= 2:
            put(rfile(R, rdir(R, root)), R.choice(["needle\n", "hay\n", "Needle x\nneedle\n"]), R.random() < 0.5)
        elif k == 3:
            p = rfile(R, rdir(R, root))
            if os.path.isdir(p) and not os.path.islink(p):
                shutil.rmtree(p)
            elif os.path.lexists(p):
                os.remove(p)
        elif k == 4:
            p = rfile(R, rdir(R, root))
            q = rfile(R, rdir(R, root))
            os.rename(p, q)
        elif k == 5:
            os.makedirs(os.path.join(rdir(R, root), R.choice(names)), exist_ok=True)
        elif k == 6:
            p = rfile(R, rdir(R, root))
            os.symlink(R.choice(["a", "src", "x.rs", "../a"]), p)
        elif k in (7, 8):
            put(rulefile(R, root), "\n".join(R.sample(rules, R.randrange(1, 4))) + "\n", R.random() < 0.5)
        elif k == 9:
            p = rulefile(R, root)
            os.path.exists(p) and os.remove(p)
        elif k == 10:
            p = os.path.join(rdir(R, root), R.choice([".git", ".jj"]))
            os.makedirs(p, exist_ok=True)
        elif k == 11:
            d = rdir(R, root)
            os.utime(d, (OLD, OLD))
    except OSError:
        pass


def args(R, root, cwd):
    a = []
    for _ in range(R.choice([0, 0, 1, 1, 2, 3])):
        a += ["-g", R.choice(globs)]
    for _ in range(R.choice([0, 0, 0, 1, 2])):
        a += [R.choice(["-t", "-T"]), R.choice(types)]
    a += R.choice([[], [], [], ["-c"], ["-l"], ["-o"], ["-S"], ["-i"], ["-j1"], ["-U"]])
    if R.random() < 0.3:
        a += ["--files"]
    else:
        a += [R.choice(["needle", "needle", "Needle", "hay", "n.*e"])]
    for _ in range(R.choice([0, 0, 0, 1, 1, 2])):
        p = os.path.relpath(R.choice([rdir(R, root)] * 4 + [rfile(R, rdir(R, root))]), cwd)
        a += [R.choice(["", "./", "", ""]) + p + R.choice(["", "/", ""])]
    return a


idx = tot = 0
used_after = 0
for s in range(seed0, seed0 + rounds):
    R = random.Random(s)
    shutil.rmtree(base, ignore_errors=True)
    root = base + "/up/root"
    os.makedirs(root + ("/.git/info" if R.random() < 0.8 else ""))
    os.makedirs(base + "/home/.config/git")
    for _ in range(R.randrange(8, 30)):
        edit(R, root)
    for _ in range(12):
        p = rfile(R, rdir(R, root))
        if not os.path.lexists(p):
            put(p, "needle\n")
    log = []
    for phase in range(5):
        if phase in (0, 3):
            for d, _, fs in os.walk(base):
                for f in fs:
                    os.utime(os.path.join(d, f), (OLD, OLD), follow_symlinks=False)
                os.utime(d, (OLD, OLD))
            time.sleep(0.03)
            b = subprocess.run([N, "index"], cwd=root, env=E, capture_output=True)
        else:
            for _ in range(R.randrange(1, 4)):
                edit(R, root)
        for _ in range(6):
            cwd = root if R.random() < 0.7 else rdir(R, root)
            a = args(R, root, cwd)
            g = run([N, "grep"], a, cwd)
            r = run(["rg", "-n"], a, cwd)
            tot += 1
            ix = b"trace: candidates" in g[2]
            idx += ix
            used_after += ix and phase in (1, 2, 4)
            if g[:2] != r[:2]:
                print(
                    "DIFF seed",
                    s,
                    "phase",
                    phase,
                    "cwd",
                    cwd[len(root) :],
                    a,
                    "index" if ix else "walk",
                    g[1],
                    r[1],
                    "\n  ng only",
                    [x for x in g[0] if x not in r[0]][:5],
                    "\n  rg only",
                    [x for x in r[0] if x not in g[0]][:5],
                    "\n ",
                    [l for l in r[2].split(b"\n")][:3],
                    [l for l in g[2].split(b"\n") if b"trace" not in l][:3],
                )
                sys.exit(1)
shutil.rmtree(base)
print("ok", tot, "indexed", idx, "indexed after edits", used_after)
