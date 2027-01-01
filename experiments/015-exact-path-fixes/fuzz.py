#!/usr/bin/env python3
"""Compares `ng grep` with `rg -n` on random trees, ignore files, flags and edits.

Usage: fuzz.py NG SEED ROUNDS [hidden] [absolute] [ignored] [ends]. Stops at the first difference and prints the seed. Each round is 60 comparisons:
30 argument lists, each as it is and with NG_NO_INDEX. With `hidden` three of four lists have --hidden, the index covers
hidden directories, and edits and rules reach into `.git`. With `absolute` half of the paths are absolute, some searches
start outside of the repository, and some patterns need a byte outside of ASCII. With `ignored` three of four lists have
-u, -uu, -uuu or --no-ignore, and the index covers ignored directories; some starts are in a hidden directory. With
`ends` most patterns tell the start or the end of a file from those of a line, files that are searched in pieces are
common, and half of the repositories have a `.git` file with a relative path.
"""

import signal
import tempfile
import os, random, shutil, subprocess, sys, re, time

N = sys.argv[1]
seed0 = int(sys.argv[2])
rounds = int(sys.argv[3])
hidden, absolute, ignored, ends = (mode in sys.argv[4:] for mode in ("hidden", "absolute", "ignored", "ends"))


# Reuse only a child of our private directory, even when a PID is reused.
def interrupted(signum, _frame):
    sys.exit(128 + signum)


for sig in (signal.SIGHUP, signal.SIGTERM):
    signal.signal(sig, interrupted)
scratch = tempfile.TemporaryDirectory(prefix="ng-fuzz-")
base = scratch.name + "/case"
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
rules += [".git", ".*", "!.git", "!.*", "/.git/*", ".h/x.rs"] if hidden else []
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
globs += ["!.git", "!.git", ".git", ".git/**", "!.h", ".h/**", ".*", "!.*"] if hidden else []
types = ["rust", "ts", "txt", "log", "md"]
# The flags of experiment 026.
flags = """-n|-N|-H|-I|--heading|--no-heading|--color always|--color never|--color ansi|--colors match:fg:blue|-s|-v|-x|-w|-M 8|
-M 30|-M 0|--max-columns-preview|-q|--files-without-match|--trim|--no-messages|-d 1|-d 2|-d 0|--iglob *.RS|--iglob !*.Rs|
--iglob SRC/**|--iglob !X.RS|--sort path|--sort path|--sort none|--sortr path|-L|-r X$0|-r $1~|--vimgrep|-0|--passthru|
--no-ignore-vcs|--no-ignore-parent|--max-filesize 10|--max-filesize 1K|--crlf|-b|--line-buffered|-c|-l|-o|-i|-S|-U|-a|--column|
--count-matches|--json|-m 1|-m 2|-A 1|-B 1|-C 1|-C 2|--multiline-dotall|--hidden|--no-ignore|-u|-uu|-uuu|-j 1"""
flags = flags.replace("\n", "").split("|")
WIDER = ("-d", "-L", "--no-ignore", "--max-filesize", "--hidden", "-u")
flags += [f"{way} {key}" for way in ("--sort", "--sortr") for key in ("modified", "created")] if hidden else []
of_index = [flag for flag in flags if not flag.startswith(WIDER)]
BIG = "".join(f"needle {i} end\n" if i % 997 == 0 else f"hay {i}\n" for i in range(120_000))
contents = [
    "needle\n",
    "hay\n",
    "Needle x\nneedle\n",
    "",
    "one\r\nneedle\r\ntwo\r\n",
    "  \tneedle and a second needle\nhay\nhay\n\nhay\nneedle",
    "a needle\n\0\nneedle after nul\n",
    "\0needle\n",
    "needle " + "long " * 50 + "\nhay\nneedle\n",
    "\ufeffneedle\n",
]
contents += ["\u00e9 needle\n", "needle\n\u0416\n"] if absolute else []
rules += ["src/x.rs", "**/root/a", "**/src/a", "a/b"] if absolute else []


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


def run(p, a, cwd, **more):
    r = subprocess.run(p + a, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, env=E | more)
    # The run time, and the summary record, which `ng` does not print.
    out = re.sub(rb'"elapsed":{[^}]*}', b"", re.sub(rb'{[^\n]*"elapsed_total":[^\n]*\n', b"", r.stdout))
    lines = re.split(rb"(?<=[\n\0])", out)
    sort = [x for x, y in zip(a[1:], a) if y in ("--sort", "--sortr")]
    # One printer for all files puts no separator in front of a line about binary data. How many there are then depends on
    # which file comes first, and only --sort path defines that.
    if sum(x.count("u") for x in a if x.startswith("-u")) > 2 and sort[-1:] != ["path"]:
        lines = [x for x in lines if x.strip() not in (b"", b"--")]
    return lines if sort[-1:] == ["path"] else sorted(lines), r.returncode, r.stderr


def put(p, t, old=None):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w") as f:
        f.write(t)
    if old:
        os.utime(p, (OLD, OLD))


def rdir(R, root):
    ds = [d for d, _, _ in os.walk(root) if "/.git" not in d or hidden and R.random() < 0.3]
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
    if k > (0.5 if ends else 0.82):
        if os.path.isfile(root + "/.git"):
            return R.choice([root, root + "/src", base, base + "/up"]) + "/.admin/info/exclude"
        return root + "/.git/info/exclude"
    return os.path.join(d, n)


def edit(R, root):
    k = R.randrange(12)
    try:
        if k <= 2:
            put(rfile(R, rdir(R, root)), R.choice(contents) if R.random() < 0.97 else BIG, R.random() < 0.5)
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
    a = ["--hidden"] if hidden and R.random() < (0.3 if ignored else 0.75) else []
    if ignored and R.random() < 0.75:
        a += [R.choice(["-u", "-u", "-uu", "-uuu", "--no-ignore"])]
    for _ in range(R.choice([0, 0, 1, 1, 2, 3])):
        a += ["-g", R.choice(globs)]
    for _ in range(R.choice([0, 0, 0, 1, 2])):
        a += [R.choice(["-t", "-T"]), R.choice(types)]
    pool = R.choice([flags, of_index, of_index])
    for _ in range(R.choice([0, 1, 1, 2, 2, 3, 4])):
        a += R.choice(pool).split(" ")
    if R.random() < 0.3:
        a += ["--files"]
    else:
        more = [r"[^\x00-\x7F]", r"\p{Cyrillic}", r"\p{L}+ needle"] if absolute else []
        more += [r"\An|e", r"e\z|n", r"(?-m)^n", r"(?-m)(e|d)$", r"\Ahay|9", r"(?-m:^)n|\d\z"] * 2 if ends else []
        a += [R.choice(["needle", "needle", "Needle", "hay", "n.*e", "(ne+)dle$", "absent"] + more)]
    for _ in range(R.choice([0, 0, 0, 1, 1, 2])):
        p = R.choice([rdir(R, root)] * 4 + [rfile(R, rdir(R, root))])
        if absolute and R.random() < 0.5:
            a += [p + R.choice(["", "/", ""])]
            continue
        p = os.path.relpath(p, cwd)
        a += [R.choice(["", "./", "", ""]) + p + R.choice(["", "/", ""])]
    # The known difference: in ripgrep the later one of -a and the third -u wins.
    return [x for x in a if x != "-a"] if sum(x.count("u") for x in a if x.startswith("-u")) > 2 else a


idx = idx_hidden = idx_ignored = tot = with_output = 0
codes = [0, 0, 0]
used_after = 0
for s in range(seed0, seed0 + rounds):
    R = random.Random(s)
    if os.path.exists(base):
        shutil.rmtree(base)
    root = base + "/up/root"
    if ends and R.random() < 0.5:
        put(root + "/.git", "gitdir: .admin\n")
        for d in root, root + "/src", base, base + "/up":
            if R.random() < 0.8:
                put(d + "/.admin/commondir", R.choice([".\n", ".\n", base + "/up/.admin\n"]))
    else:
        os.makedirs(root + ("/.git/info" if R.random() < 0.8 else ""))
    os.makedirs(base + "/home/.config/git")
    if ends:
        put(root + "/z.txt", BIG)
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
            subprocess.run([N, "index"] + (["--only", "text"] if hidden or ignored else []) + ["--hidden"] * hidden + ["--no-ignore"] * ignored, cwd=root, env=E, check=True)
        else:
            for _ in range(R.randrange(1, 4)):
                edit(R, root)
        for _ in range(6):
            cwd = root if R.random() < 0.7 else rdir(R, root)
            if absolute and R.random() < 0.3:
                cwd = R.choice([base, base + "/up", base + "/home"])
            a = args(R, root, cwd)
            r = run(["rg", "-n"], a, cwd)
            if r[1] < 0:
                continue  # ripgrep 16 panics on `-m 1 -C 2 -v` in a file larger than its buffer, and `ng` too
            for more in {}, {"NG_NO_INDEX": "1"}:
                g = run([N, "grep"], a, cwd, **more)
                tot += 1
                with_output += len(r[0]) > 1
                codes[r[1]] += 1
                ix = b"trace: candidates" in g[2]
                idx += ix
                idx_hidden += ix and "--hidden" in a
                idx_ignored += ix and any(x.startswith("-u") or x == "--no-ignore" for x in a)
                used_after += ix and phase in (1, 2, 4)
                if g[:2] != r[:2]:
                    print("DIFF seed", s, "phase", phase, "cwd", cwd, a, "index" if ix else "walk", g[1], r[1])
                    print("  ng only", [x for x in g[0] if x not in r[0]][:5])
                    print("  rg only", [x for x in r[0] if x not in g[0]][:5])
                    print("  rg says", r[2].split(b"\n")[:3])
                    print("  ng says", [l for l in g[2].split(b"\n") if b"trace" not in l][:3])
                    sys.exit(1)
scratch.cleanup()
print("ok", tot, "indexed", idx, "with --hidden", idx_hidden, "with -u", idx_ignored, "indexed after edits", used_after, "with output", with_output, "exit codes", codes)
