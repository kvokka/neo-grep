"""Does text elsewhere in the repository say what the target does? Rank of the file of its tests, and of the best chunk that uses a name which only the
target file defines. `links.py`"""
import re
from collections import defaultdict

from prose import *  # noqa: F403
from where import rank_in

TEST = re.compile(r"(^|[/_.-])(tests?|testing|specs?|__tests__)([/_.-]|$)|[a-z0-9](Tests?|Specs?|TestCase)\.\w+$", re.I)


def subject(path):
    """The name of a file without what marks it as a test: foo.test.ts, test_foo.py, foo_test.go, FooTests.java -> foo"""
    stem = path.rsplit("/", 1)[-1]
    stem = re.sub(r"\.[^.]+$", "", stem)
    return re.sub(r"^(test|spec)[_-]|[._-](tests?|specs?|integration|unit|browser|e2e)$|(?<=[a-z0-9])(Tests?|Specs?|TestCase)$", "", re.sub(r"[._-](tests?|specs?)$", "", stem)).lower()


def tests_of(r):
    """file -> its tests: the same name, and the nearest directory."""
    subjects, out = defaultdict(list), defaultdict(list)
    for f, p in enumerate(r.paths):
        if not TEST.search(p) and r.files[f][4]:
            subjects[subject(p)].append(f)
    for f, p in enumerate(r.paths):
        if TEST.search(p) and (found := subjects.get(subject(p))):
            near = lambda g: len(__import__("os").path.commonprefix([p.split("/"), r.paths[g].split("/")]))  # noqa: B023, E731
            best = max(map(near, found))
            if sum(near(g) == best for g in found) == 1:
                out[max(found, key=near)].append(f)
    return out


def uses_of(r):
    """file -> chunks of other files with a name that only this file defines."""
    where = defaultdict(set)
    for f, (*_, defs) in enumerate(r.files):
        for d, *_ in defs:
            where[d].add(f)
    only = {d: next(iter(fs)) for d, fs in where.items() if len(fs) == 1 and len(d) > 4 and re.search(r"[A-Z_]", d[1:])}
    out = defaultdict(set)
    for f, p in enumerate(r.paths):
        if not r.count[f]:
            continue
        data = (Path(r.root) / p).read_bytes()
        for c in range(r.first[f], r.first[f + 1]):
            for w in set(re.findall(r"\w{5,}", data[r.places[c][0] : r.places[c][1]].decode(errors="replace"))):
                if w in only and only[w] != f:
                    out[only[w]].add(c)
    return out


if __name__ == "__main__":
    for dump in ("dump", "probe"):
        r = Repo("t3code", dump)
        tests, uses = tests_of(r), uses_of(r)
        print(dump, "files with tests", len(tests), "with uses", len(uses), flush=True)
        rows = []
        for o in load(dump):
            if o["repo"] != "t3code" or (dump == "dump" and o["class"] != "nl-code"):
                continue
            s, files = r.scores[o["i"]], o["targets"][0]
            b = r.best(s)
            t, u = [x for f in files for x in tests.get(f, [])], [c for f in files for c in uses.get(f, [])]
            row = (rank_in(b, files), rank_in(b, t), rank_in(s, u), rank_in(r.best(s), list({r.file_of[c] for c in u})))
            rows.append([x or 10**9 for x in row] + [bool(t), bool(u), o["task"].get("overlap", 0)])
            if dump == "dump":
                print(o["task"]["id"], "file", row[0], "its tests", row[1], "best chunk that uses it", row[2], o["q"]["query"][:60])
        x = np.array(rows, float)
        for name, m in (("all", x[:, 6] >= 0), ("low", x[:, 6] <= 0.25)):
            y = x[m]
            print(f"{name}: {len(y)}, have tests {y[:, 4].mean():.2f}, have uses {y[:, 5].mean():.2f}; not in the 64 best files {np.mean(y[:, 0] > 64):.3f}; of these the tests are @64 {np.mean(y[y[:, 0] > 64, 1] <= 64):.2f}, "
                  f"a using chunk @64 {np.mean(y[y[:, 0] > 64, 2] <= 64):.2f}, @16 {np.mean(y[y[:, 0] > 64, 2] <= 16):.2f}")
