"""Question 1, first half: recall of the target files (and of the t3code spans) by each candidate generator, tuning halves only."""
from fit import Data, np
from lab import load

N = (32, 128, 500)


def pools(t, sl, n):
    f = lambda js: set(map(int, sl.file[np.asarray(js[:n], int)]))  # noqa: E731
    bm, sh, de, df, lit = f(t["order"]), f(t["sh"]), f(t["de"]), t["pools"]["def"], t["pools"].get("lit", set())
    prose = set() if t["want"] else sh
    return {"BM25F": bm, "Shimmer": sh, "dense": de, "BM25F + definitions": bm | df, "BM25F + literal files": bm | lit, "BM25F + definitions + literal": bm | df | lit,
            "BM25F + Shimmer": bm | sh, "BM25F + Shimmer if no identifier": bm | prose, "BM25F + dense": bm | de, "BM25F + defs + Shimmer + dense": bm | df | sh | de}


def table(d, qs):
    res, size = {}, {}
    for r, q, w in qs:
        tabs, sl = d.r[r]
        want = [set(f for f, hs in d.j[r].lab[q].items() if any(i == k for i, *_ in hs)) for k in range(len(sl.c.tasks[q]["targets"]))]
        for n in N:
            for name, p in pools(tabs[q], sl, n).items():
                res.setdefault((r == "t3code", name, n), {}).setdefault(r, []).append(np.mean([bool(x & p) for x in want]))
                size.setdefault((r == "t3code", name, n), []).append(len(p))
    print("| candidates | " + " | ".join(f"{s} @{n}" for s in ("semble dev", "t3-dev") for n in N) + " | files @128, semble / t3 |\n| --- |" + " ---: |" * 7)
    for name in dict.fromkeys(k[1] for k in res):
        print(f"| {name} | " + " | ".join(f"{np.mean([np.mean(v) for v in res[s, name, n].values()]):.3f}" for s in (False, True) for n in N if (s, name, n) in res)
              + f" | {np.median(size[False, name, 128]):.0f} / {np.median(size.get((True, name, 128), [0])):.0f} |")


if __name__ == "__main__":
    for scope in ("code", "semble-all", "all"):
        d = Data(load(f"se-{scope}-semble", scope=scope, extra=("lit",)), load(f"t3-{scope}-semble", scope=scope, extra=("lit",), repos=["t3code"]))
        print(f"\nscope: {scope}")
        table(d, d.queries("dev"))
        if scope == "all":  # t3code by class
            t, sl = d.r["t3code"]
            for c in sorted({x["category"] for x in sl.c.tasks}):
                row = []
                for n in N:
                    for g in ("BM25F", "Shimmer", "BM25F + defs + Shimmer + dense"):
                        v = [np.mean([bool({f for f, hs in d.j["t3code"].lab[q].items() if any(i == k for i, *_ in hs)} & pools(t[q], sl, n)[g]) for k in range(len(sl.c.tasks[q]["targets"]))])
                             for r, q, _ in d.queries("dev") if r == "t3code" and sl.c.tasks[q]["category"] == c]
                        row.append(f"{np.mean(v):.2f}")
                print(c, "BM25F / Shimmer / everything @32, 128, 500:", " ".join(row))
