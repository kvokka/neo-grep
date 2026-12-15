"""Recipe 037 from the dump, with the vectors as the index keeps them.
    $P/final.py same            the top 10 of the binary in NG_BIN, on all 1,224 tuning queries and the probes
    $P/final.py golden DIR      writes tests/recipe/reference-037.json and results-037.json; DIR: the dump of tests/recipe/repo
"""
import scipy.sparse as sp

from last import *  # noqa: F403

RECIPE = dict(member=True, kind=True)


def stored(r):
    """One vector per file: a token counts with the root of how often the file has it, at most 127."""
    g = sp.csr_matrix((np.ones(r.n, np.float32), (r.file_of, np.arange(r.n))), (len(r.files), r.n))
    V = np.asarray((g @ r.text).tocsr().power(0.5) @ l35.blink(), np.float32)
    return l35.unit(np.rint(V * (127 / np.maximum(np.abs(V).max(1, keepdims=True), 1e-9))))


def prepare037(r, i, V):
    o = prepare(r, i)
    o["x"][:, F["file_vec"]] = l35.scaled(V[o["ids"]] @ r.direction(i))
    query = bare(o["query"])
    if query != o["query"]:
        o["wanted"] = [*o["wanted"], re.split(r"[.:>\\]", query)[-1]]
        o["x"][:, F["ex_func"]] = [float(any(fn and n in o["wanted"] for n, _, fn in d)) for d in o["defs"]]
    return o


def same():
    ng = bench._neo_grep()
    for dump in ("dump", "probe"):
        equal, total, odd = 0, 0, []
        for d in sorted((CACHE / dump).iterdir()):
            r = Repo(d.name, dump)
            V = stored(r)
            for i, q in enumerate(r.queries):
                mine = [(h["path"], h["start_line"], h["end_line"]) for h in results(prepare037(r, i, V), **RECIPE)]
                ours = [(h["path"], h["start_line"], h["end_line"]) for h in ng(r.root, q["query"], 10)]
                total, equal = total + 1, equal + (mine == ours)
                odd += [] if mine == ours else [(d.name, i, q["query"][:60], next(n for n, (a, b) in enumerate(zip([*mine, 0], [*ours, 0])) if a != b))]
        print(f"{dump}: {equal} of {total} queries have the top 10 of the binary; the others (first rank that differs):", *odd, sep="\n   ")


def golden(dump):
    d = json.loads((EXP.parent / "tests/recipe/reference-024.json").read_text())
    r = Repo("fixture", dump)
    V, at, found = stored(r), {q["query"]: i for i, q in enumerate(r.queries)}, {}
    for q in d["queries"]:
        o = prepare037(r, at[q["query"]], V)
        for p, x in zip(o["paths"], o["x"]):
            q["files"][p][F["file_vec"]] = float(x[F["file_vec"]])
        del q["hits"]
    for q, i in at.items():
        found[q] = [[h["path"], h["start_line"], h["end_line"]] for h in results(prepare037(r, i, V), **RECIPE)]
    (EXP.parent / "tests/recipe/reference-037.json").write_text(json.dumps(d, ensure_ascii=False) + "\n")
    (EXP.parent / "tests/recipe/results-037.json").write_text("{\n" + ",\n".join(f"{json.dumps(k, ensure_ascii=False)}: {json.dumps(v)}" for k, v in found.items()) + "\n}\n")


if __name__ == "__main__":
    {"same": same, "golden": golden}[sys.argv[1]](*sys.argv[2:])
