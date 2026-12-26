"""The settings of variant 4 on the open sets. From experiments/bench:
    mise x -- uv run --with numpy python ../051-agent-names/tune.py [quick]
A setting is `list` with weights (environment of names.patch), or `fuse:W`: the results for the question and those for the names, fused by rank.
Prints every setting, the choice of the plan, and the choice with one large set left out.
"""
import itertools
import sys

from lab import BIG, compare, hits, interval, measure, np, rows_of, show, table, tasks

SETS = (*BIG, "semble")
CLASSES = ("nl-ident", "config-error", "docs", "cross-lang-misc", "symbol")


def setting(bm=0.5, shimmer=0.5, define=0.5, func=0.5, fix=0, vec=0, total=0, guard=0):
    return {"NG_N_BM": str(bm), "NG_N_SHIMMER": str(shimmer), "NG_N_DEF": str(define), "NG_N_FUNC": str(func), "NG_N_FIX": str(fix),
            "NG_N_VEC": str(vec), "NG_N_SUM": str(total), "NG_N_GUARD": str(guard)}


def fused(weight, sets):
    """Reciprocal rank fusion with 60, a result with the same first line in both lists counts twice."""
    out = []
    for s in sets:
        for t, (a, seen), (b, more) in zip(tasks(s), hits("base", s), hits("only", s)):
            score, by = {}, {}
            for w, found in ((1, a), (weight, b)):
                for rank, h in enumerate(found, 1):
                    key = h["path"], h["start_line"]
                    score[key], by[key] = score.get(key, 0) + w / (60 + rank), h
            best = sorted(score, key=lambda k: -score[k])[:10]
            out.append(measure(t, ([by[k] for k in best], [*(seen or []), *(more or [])])))
    return np.array(out)


def verdict(base, new, r, keep=None):
    """(file on nl-code, span on nl-code, losses): intervals of the plan."""
    keep = np.ones(len(base), bool) if keep is None else keep
    d, big = new - base, r["set"] != "semble"
    nl, lost = keep & big & (r["class"] == "nl-code"), []
    for c in CLASSES:
        m = keep & big & (r["class"] == c)
        lost += [f"{c} {level}" for i, level in enumerate(("file", "span")) if interval(d[m, i], draws=20_000)[2] < 0]
    for c in ("semantic", "architecture", "symbol"):
        m = keep & ~big & (r["class"] == c)
        if m.any() and interval(d[m, 0], list(r["repo"][m]), draws=20_000)[2] < 0:
            lost.append(f"semble {c}")
    return d[nl, 0].mean(), d[nl, 1].mean(), lost


def main():
    base, r = table("base", SETS), rows_of(SETS)
    tried = {f"fuse {w}": fused(w, SETS) for w in (0.3, 0.5, 1)}
    for values in GRID:
        tried[" ".join(f"{k}={v}" for k, v in values.items()) or "default"] = table("list", SETS, knobs=setting(**values))
    print("| setting | nl-code file | span | other large file | span | semble | lost |\n" + "| --- " * 7 + "|")
    other, small = (r["set"] != "semble") & (r["class"] != "nl-code"), r["set"] == "semble"
    for name, new in tried.items():
        f, s, lost = verdict(base, new, r)
        d = new - base
        print(f"| {name} | {f:+.3f} | {s:+.3f} | {d[other, 0].mean():+.3f} | {d[other, 1].mean():+.3f} | {d[small, 0].mean():+.3f} | {', '.join(lost)} |", flush=True)

    def choice(keep=None):
        fine = {n: v for n, t in tried.items() if not (v := verdict(base, t, r, keep))[2]}
        return max(fine, key=lambda n: fine[n][0]) if fine else None
    print("\nchoice:", best := choice())
    nl, held = r["class"] == "nl-code", np.zeros((len(base), 2))
    for s in BIG:
        name = choice(r["set"] != s)
        m = (r["set"] == s) & nl
        held[m] = (tried[name] - base)[m, :2] if name else 0
        print(f"without {s}: {name}, on {s} {held[m, 0].mean():+.3f} / {held[m, 1].mean():+.3f}")
    print("nl-code with the setting chosen without its set: file", show(held[nl, 0]), "span", show(held[nl, 1]))
    if best:
        compare(f"4 `list`, {best}", base, tried[best], SETS)


GRID = [{}, *({"bm": b} for b in (0.1, 0.25, 1)), {"shimmer": 0}, {"shimmer": 1}, {"define": 0}, {"define": 1}, {"func": 0}, {"func": 1}, {"fix": 1}, {"vec": 1}, {"total": 1}]
SIMPLE = {"define": 0, "func": 0, "total": 1}  # nothing but terms: the names of definitions and functions gave nothing above
GRID += [{**SIMPLE, "guard": g, "bm": b} for g in (0, 1) for b in (0.25, 0.5, 0.75, 1)]
GRID += [{**SIMPLE, "guard": 1, "bm": 0.5, **more} for more in ({"shimmer": 0}, {"shimmer": 1}, {"vec": 1}, {"fix": 1})]
if __name__ == "__main__":
    main()
