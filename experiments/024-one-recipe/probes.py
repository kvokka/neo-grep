"""Probes: queries with a mechanical answer on the t3code tree and on the 41 tuning repositories of semble's benchmark.
The 107 t3code tuning queries show a loss of 020 on two queries only; these show where it comes from. No labels of a held-out set are read.

    flock ../_cache/heavy.lock ... probes.py      -> _cache/024/probe/<repo>.pkl, the format of 020/features.py

name     a function or type that is defined once in the repository            -> its definition
dup      the same, defined in 2 to 5 files                                   -> every definition
message  a text of 4 or more words in quotes, found in one file              -> its line
key      a flag, a setting or an environment variable, found in up to 3 files -> its lines
words    the name of `name`, split into words ("resolve markdown file icon")  -> its definition
doc      the first sentence of the comment above a definition                 -> the definition

The same answers, asked less exactly:

name+    the name with "function", "class", "definition" or the directory, or "where is ... defined"
typo     the message with a letter missing in its longest word
value    the message as a log shows it: "Error: " before it, a value after it
gap      the message without its middle word
doc/3    the sentence without every third word
doc/2    every second word of the sentence: the words without their order
"""
import pickle
import random
import re
import sys
from collections import defaultdict
from multiprocessing import get_context

from kit import CACHE
from build import Lab  # noqa: F401  the pickles name it
from common import DEV, r17, t3, t3dev
from features import CACHE as C20, kind, one
from r17 import TEST_FILE, TEST_PATH

TEXT = re.compile(r"""(["'`])([A-Z][^"'`\n\\${}<>]{14,90})\1""")
KEY = re.compile(r"""["'`](--[a-z][a-z0-9-]{3,}|[a-z][a-z0-9]*(?:[_-][a-z0-9]+){1,4}|[A-Z][A-Z0-9]+(?:_[A-Z0-9]+){1,5})["'`]""")
COMMENT = re.compile(r"^\s*(?:/\*\*|/\*|\*/|\*|///?!?|#+|--+|;+|%+)\s?")


def draw(ix, n, rng):
    """{kind of probe: [(query, targets)]}, at most one probe of a kind per file"""
    test = [bool(TEST_PATH.search(p.lower()) or TEST_FILE.search(p)) for p in ix.paths]
    files = [f for f, p in enumerate(ix.paths) if not test[f] and kind(p) == "code"]
    rng.shuffle(files)
    where = defaultdict(list)
    for f, ds in enumerate(ix.defs):
        for _, _, line, name in ds:
            where[name].append((f, line))
    out = defaultdict(list)
    at = lambda f, a, b=None: {"path": ix.paths[f], "start_line": a, "end_line": b or a, "grade": 2}  # noqa: E731

    def holders(s):
        return [f for f, x in enumerate(ix.texts) if s in x]

    for f in files:
        if all(len(out[k]) >= n for k in ("name", "dup", "message", "key", "words", "doc")):
            break
        names = [(nm, line) for _, _, line, nm in ix.defs[f] if len(nm) >= 4 and re.fullmatch(r"\w+", nm)]
        rng.shuffle(names)
        single = [(nm, line) for nm, line in names if len(where[nm]) == 1]
        many = [nm for nm, _ in names if 2 <= len({g for g, _ in where[nm]}) <= 5]
        if single and len(out["name"]) < n:
            nm, line = single[0]
            out["name"].append((nm, [at(f, line)]))
        if many and len(out["dup"]) < n:
            out["dup"].append((many[0], [at(*x) for x in where[many[0]]]))
        for nm, line in single:
            parts = [p.lower() for w in r17.WORD.findall(nm) for p in r17.PART.findall(w)]
            if len(parts) >= 2 and len(out["words"]) < n:
                out["words"].append((" ".join(parts), [at(f, line)]))
                break
        lines = ix.texts[f].split("\n")
        for nm, line in names:
            if len(out["doc"]) >= n:
                break
            above, i = [], line - 2
            while i >= 0 and COMMENT.match(lines[i]) and len(above) < 12:
                above.insert(0, COMMENT.sub("", lines[i]).strip())
                i -= 1
            text = re.split(r"(?<=[.!?])\s", " ".join(above).strip())[0].strip(" */.")
            if 5 <= len(text.split()) <= 20 and "@" not in text and nm not in text:
                out["doc"].append((text, [at(f, line)]))
                break
        for what, rx, g, most in (("message", TEXT, 2, 1), ("key", KEY, 1, 3)):
            if len(out[what]) >= n:
                continue
            found = [m[g] for m in rx.finditer(ix.texts[f])]
            found = [s for s in dict.fromkeys(found) if what == "key" or len(s.split()) >= 4]
            for s in rng.sample(found, min(3, len(found))):
                hold = holders(s)
                if len(hold) <= most and any(not test[h] for h in hold):
                    hold = [h for h in hold if not test[h]]
                    out[what].append((s, [at(h, i + 1) for h in hold for i, x in enumerate(ix.texts[h].split("\n")) if s in x][:20]))
                    break
    return out


def loosen(out, rng):
    """The less exact versions of some probes."""
    for nm, ts in out["name"]:
        near = ts[0]["path"].split("/")[-2:-1] or ["code"]
        out["name+"].append((rng.choice(["{} function", "{} class", "{} definition", "where is {} defined", "{} in " + near[0]]).format(nm), ts))
    for m, ts in out["message"]:
        w = m.split()
        i, at = max(range(len(w)), key=lambda i: len(w[i])), len(w) // 2
        out["typo"].append((" ".join([*w[:i], w[i][:len(w[i]) // 2] + w[i][len(w[i]) // 2 + 1:], *w[i + 1:]]), ts))
        out["value"].append((f"Error: {m} {rng.choice(['build-4711', '/srv/data/x7.bin', 'id=83a1'])}", ts))
        out["gap"].append((" ".join(w[:at] + w[at + 1:]), ts))
    for m, ts in out["doc"]:
        out["doc/3"].append((" ".join(x for i, x in enumerate(m.split()) if i % 3 != 1), ts))
        out["doc/2"].append((" ".join(m.split()[::2]), ts))


def job(a):
    name, n = a
    ix = pickle.load((C20 / "index" / f"{name}.pkl").open("rb"))
    out = draw(ix, n, random.Random(name))
    del ix
    if name == "t3code":  # a probe must not repeat a held-out query; the check prints nothing but a count
        held = " ".join(q["query"] for q in t3.load_queries() if not t3dev(q["id"])).lower()
        before = sum(map(len, out.values()))
        out = {k: [x for x in v if x[0].lower() not in held] for k, v in out.items()}
        print("dropped as equal to a held-out query:", before - sum(map(len, out.values())))
    out = defaultdict(list, out)
    loosen(out, random.Random(name))
    tasks = [{"repo": name, "id": f"{k}-{i}", "query": q, "category": k, "targets": ts} for k, v in out.items() for i, (q, ts) in enumerate(v)]
    one((name, tasks, CACHE / "probe", (64, 0)))
    return f"{name} " + " ".join(f"{k} {len(v)}" for k, v in out.items())


if __name__ == "__main__":
    (CACHE / "probe").mkdir(parents=True, exist_ok=True)
    print(job(("t3code", 250)))
    with get_context("fork").Pool(4, maxtasksperchild=1) as p:
        for s in p.imap_unordered(job, [(r, 12) for r in DEV]):
            print(s, flush=True)
    sys.exit()
