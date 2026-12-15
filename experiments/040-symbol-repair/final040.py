"""Recipe 040 from the dump of 037, and the tables of the tuning data.
    $P/final040.py same       the top 10 of the binary in NG_BIN, on all tuning queries and the probes of 037
    $P/final040.py golden DIR writes tests/recipe/reference-040.json and results-040.json; DIR: the dump of tests/recipe/repo (dump_wide of 037's dump.patch)
    $P/final040.py tuning     against 031 and 037, every set and class, and each part alone
"""
from lab040 import *  # noqa: F403

_spec = importlib.util.spec_from_file_location("r17", EXP / "017-consolidation/recipe.py")  # noqa: F405
r17 = importlib.util.module_from_spec(_spec)  # noqa: F405
_spec.loader.exec_module(r17)


def definers(o, names):
    return sum(any(n in names for n, *_ in d) for d in o["defs"])


def near(o):
    """If nobody defines the symbol as it is written: the first definition of every file with the same stems, after the correction of typos."""
    if not l31.is_symbol(bare(o["query"])) or definers(o, o["wanted"]):
        return o
    names = []
    for d, x in zip(o["defs"], o["x"]):
        if x[F["def_name"]] > 1 - 1e-6:
            # The stems of the best name are those of the query. A corrected stem is not in the dump, so the closest one counts.
            want = set(r17.stems(bare(o["query"])))
            gap = lambda n: len(want ^ set(r17.stems(n)))  # noqa: B023, E731
            same = [n for n, *_ in d if len(set(r17.stems(n))) <= len(want)]
            names.append(min(same, key=lambda n: (gap(n), edits(n.lower(), bare(o["query"]).lower()))))
    wanted = [*o["wanted"], *names]
    x = o["x"].copy()
    x[:, F["ex_func"]] = [float(any(fn and n in wanted for n, _, fn in d)) for d in o["defs"]]
    return o | {"wanted": wanted, "x": x}


def edits(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (x != y))
    return row[-1]


def count(o):
    """A name that a candidate defines: how much of it every file has, instead of the vector."""
    q = bare(o["query"])
    if not definers(o, o["wanted"] if l31.is_symbol(q) else [o["query"]]):
        return o
    total = np.array([s.astype(float).sum() for s in o["s"]])
    return with_fv(o, np.sqrt(total / total.max()))


def recipe(o):
    return count(near(o))


def same():
    ng = bench._neo_grep()
    for dump in ("dump", "probe"):
        equal, odd, P = 0, [], candidates(dump)
        roots = {d.name: json.loads((d / "files.json").read_text())["root"] for d in (CACHE / dump).iterdir()}
        for (name, i), o in P.items():
            place = lambda found: [(h["path"], h["start_line"], h["end_line"]) for h in found]  # noqa: E731
            mine, ours = place(results(recipe(o), **RECIPE)), place(ng(roots[name], o["query"], 10))
            equal += mine == ours
            odd += [] if mine == ours else [(name, i, o["query"][:60], next(n for n, (a, b) in enumerate(zip([*mine, 0], [*ours, 0])) if a != b))]
        print(f"{dump}: {equal} of {len(P)} queries have the top 10 of the binary; the others (first rank that differs):", *odd, sep="\n   ")


def golden(dump):
    d = json.loads(bench.subprocess.check_output(["git", "show", "57acd97:tests/recipe/reference-037.json"], cwd=EXP.parent))
    r = Repo("fixture", Path(dump).resolve())
    V, at, found = stored(r), {q["query"]: i for i, q in enumerate(r.queries)}, {}
    for q in d["queries"]:
        o = recipe(prepare037(r, at[q["query"]], V))
        for p, x in zip(o["paths"], o["x"]):
            q["files"][p][F["file_vec"]], q["files"][p][F["ex_func"]] = float(x[F["file_vec"]]), float(x[F["ex_func"]])
    for q, i in at.items():
        found[q] = [[h["path"], h["start_line"], h["end_line"]] for h in results(recipe(prepare037(r, i, V)), **RECIPE)]
    (EXP.parent / "tests/recipe/reference-040.json").write_text(json.dumps(d, ensure_ascii=False) + "\n")
    (EXP.parent / "tests/recipe/results-040.json").write_text("{\n" + ",\n".join(f"{json.dumps(k, ensure_ascii=False)}: {json.dumps(v)}" for k, v in found.items()) + "\n}\n")


def tuning():
    P = candidates()
    # 031 has neither the vector nor the rules of 037
    old = {k: with_fv(o, o["fv1"]) for k, o in prepared().items() for o in [o | {"fv1": P[k]["fv1"]}]}
    x = {"031": run(old), "037": run(P, **RECIPE), "040": run({k: recipe(o) for k, o in P.items()}, **RECIPE)}
    sets, cls, repo = (np.array([t[n] for t in TASKS]) for n in (2, 3, 0))
    print("| set | class | n | file 031 | 037 | 040 | 040 - 031 | 040 - 037 | span 031 | 037 | 040 | 040 - 031 | 040 - 037 | r100L | lines top 5 |\n" + "| --- " * 15 + "|")
    for s in ("semble", "t3code", *NEW):
        for c in ("all", *sorted(set(cls[sets == s]))):
            m = (sets == s) & ((cls == c) | (c == "all"))
            group = list(repo[m]) if s == "semble" and c == "all" else None
            cells = [" | ".join([*(f"{x[r][m][:, j].mean():.3f}" for r in x), *(interval((x["040"] - x[r])[m][:, j], group) for r in ("031", "037"))]) for j in (0, 1)]
            print(f"| {s} | {c} | {m.sum()} | {cells[0]} | {cells[1]} | {x['037'][m][:, 2].mean():.3f} -> {x['040'][m][:, 2].mean():.3f} | {x['037'][m][:, 3].mean():.0f} -> {x['040'][m][:, 3].mean():.0f} |")
    print("\nparts alone, change against 037; semble: repositories first")
    big = sets != "semble"
    for name, part in (("count", count), ("near", near), ("both", recipe)):
        d = run({k: part(o) for k, o in P.items()}, **RECIPE) - x["037"]
        moved = [f"{TASKS[n][5]} {d[n, 0]:+.2f}/{d[n, 1]:+.2f}" for n in np.flatnonzero(np.abs(d[:, :2]).max(1) > 1e-6)]
        print(f"{name}: three sets {interval(d[big][:, 0])} / {interval(d[big][:, 1])}, semble {interval(d[~big][:, 0], list(repo[~big]))}: {', '.join(moved)}")


if __name__ == "__main__":
    {"same": same, "golden": golden, "tuning": tuning}[sys.argv[1]](*sys.argv[2:])
