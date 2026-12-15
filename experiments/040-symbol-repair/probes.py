"""Probes for a symbol that is written a little differently, and the probes of 031 and 037, on binaries. From experiments/bench:
    $P/probes.py BEFORE AFTER   writes _cache/040/near.json on the first run
Kinds: `typo` one edit in the name, `style` camel against snake, `number` one s more or less at the end. The answer is the one definition of the name.
"""
import os
import random
from concurrent.futures import ThreadPoolExecutor

from lab040 import *  # noqa: F403

BIG = ("t3code", *NEW)
os.environ["NG_INDEX_DIR"] = str(OWN / "idx")


def typo(name, rng):
    at = rng.randrange(1, len(name) - 1)
    return rng.choice([name[:at] + name[at + 1 :], name[:at] + name[at] + name[at:], name[:at] + name[at + 1] + name[at] + name[at + 2 :]])


def style(name, rng):
    if "_" in name.strip("_"):
        head, *rest = name.lower().split("_")
        return head + "".join(x.capitalize() for x in rest)
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name).lower()


def number(name, rng):
    return name[:-1] if name.endswith("s") else name + "s"


def draw(repo):
    r, rng, where = Repo(repo), random.Random(repo), defaultdict(list)
    for f, (*_, defs) in enumerate(r.files):
        for d, line, _ in defs:
            where[d].append((r.paths[f], line))
    names = [d for d, at in where.items() if len(at) == 1 and len(d) > 7 and re.fullmatch(r"[a-z]+([A-Z][a-z]+)+|[A-Z][a-z]+([A-Z][a-z]+)+|[a-z]+(_[a-z]+)+", d)]
    out = []
    for kind in (typo, style, number):
        for d in rng.sample(names, min(len(names), 100 if repo in BIG else 10)):
            q = kind(d, rng)
            if q != d and q not in where and l31.is_symbol(q):
                path, line = where[d][0]
                out.append((repo, r.root, "near", kind.__name__, q, [{"path": path, "start_line": line, "end_line": line, "grade": 2}]))
    return out


def stored_probes(cache):
    for f in sorted((EXP / f"_cache/{cache}/probeask").glob("*.json")):
        d = json.loads(f.read_text())
        rng = random.Random(f.stem)
        for t in rng.sample(d["tasks"], min(len(d["tasks"]), 700 if f.stem in BIG else 60)):
            yield f.stem, d["root"], cache, t["category"], t["query"], t["targets"]


def ask(exe, probe):
    out = bench._run([exe, "search", "--json", "-k", "10", "--", probe[4]], probe[1])
    return [json.loads(x) for x in out.splitlines() if x.strip()]


if __name__ == "__main__":
    file = OWN / "near.json"
    if not file.exists():
        file.write_text(json.dumps([p for d in sorted((CACHE / "dump").iterdir()) for p in draw(d.name)]))
    probes = [*json.loads(file.read_text()), *stored_probes("037"), *stored_probes("031")]
    got = []
    with ThreadPoolExecutor(4) as pool:
        for exe in sys.argv[1:]:
            hits = pool.map(lambda p: ask(exe, p), probes)  # noqa: B023
            got.append(np.array([[(s := t3.score(h, p[5]))["file"]["ndcg10"], s["span"]["ndcg10"]] for h, p in zip(hits, probes)]))
    group = np.array([[p[2], p[3], p[0] if p[0] in BIG else "semble"] for p in probes])
    print("| probes | repositories | n | span | change, file | change, span | better / worse |\n" + "| --- " * 7 + "|")
    for k in dict.fromkeys(map(tuple, group[:, :2])):
        for s in ("semble", *BIG):
            m = (group == (*k, s)).all(1)
            if not m.any():
                continue
            d = got[1][m] - got[0][m]
            print(f"| {k[0]} {k[1]} | {s} | {m.sum()} | {got[0][m][:, 1].mean():.3f} -> {got[1][m][:, 1].mean():.3f} | {interval(d[:, 0])} | {interval(d[:, 1])} | {(d[:, 1] > 1e-9).sum()} / {(d[:, 1] < -1e-9).sum()} |")
