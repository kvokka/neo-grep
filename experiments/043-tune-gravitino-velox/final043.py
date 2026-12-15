"""Recipe 043 from the dump: 040 with the grammar of C++ for `.h`, the member in a sentence, quoted messages, and two sections of every documentation file among the candidates.
    $P/final043.py same       the top 10 of the binary in NG_BIN on all tuning queries
    $P/final043.py golden DIR writes tests/recipe/reference-043.json and results-043.json; DIR: the dump of tests/recipe/repo (dump.patch)
"""
import os

from wide043 import *  # noqa: F403


def same():
    from compare import hits, tasks
    asked = list(tasks())
    found = hits(os.environ["NG_BIN"], ("semble", *LARGE))
    found = [h for s in dict.fromkeys(t[0] for t in asked) for h in found[s]]
    place = lambda found: [(h["path"], h["start_line"], h["end_line"]) for h in found]  # noqa: E731
    W, by_id, odd = wide(), {t[5]: (t[0], t[1]) for t in TASKS}, []
    for t, h in zip(asked, found):
        o = W[by_id[t[5]]]
        assert o["query"] == t[3].strip()
        mine, ours = place(step(deeper(o), **KEPT)), place(h)
        if mine != ours:
            odd.append((t[5], next(n for n, (a, b) in enumerate(zip([*mine, 0], [*ours, 0])) if a != b)))
    print(f"{len(asked) - len(odd)} of {len(asked)} queries have the top 10 of the binary; the others (first rank that differs):", *odd)


def golden(dump):
    """Features and results of the fixture. The terms, the gate and the best chunks are as before."""
    tests = EXP.parent / "tests/recipe"
    d = json.loads(bench.subprocess.check_output(["git", "show", "a3d3a15:tests/recipe/reference-040.json"], cwd=EXP.parent))
    r = Repo("fixture", Path(dump).resolve())
    made = {r.queries[i]["query"]: deeper(o) for i, o in widen(r)}
    for q in d["queries"]:
        o, quoted = made[q["query"]], defaultdict(float)
        for f, _, v in o["quotes"]:
            quoted[f] = max(quoted[f], v)
        symbol = l31.is_symbol(bare(o["query"].strip()))
        for n, (p, x) in enumerate(zip(o["paths"], o["x"])):
            q["files"][p][F["shimmer"]] = float(x[F["shimmer"]])
            q["files"][p].append(0.0 if symbol else max(quoted[n] - 0.3, 0) / 0.7)
    (tests / "reference-043.json").write_text(json.dumps(d, ensure_ascii=False) + "\n")
    found = {q: [[h["path"], h["start_line"], h["end_line"]] for h in step(o, **KEPT)] for q, o in made.items()}
    (tests / "results-043.json").write_text("{\n" + ",\n".join(f"{json.dumps(k, ensure_ascii=False)}: {json.dumps(v)}" for k, v in found.items()) + "\n}\n")


if __name__ == "__main__":
    {"same": same, "golden": golden}[sys.argv[1]](*sys.argv[2:])
