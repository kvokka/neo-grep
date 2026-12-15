"""Where a stored run of `ng` is behind the best other tool on gravitino and velox. From experiments/bench:
    mise x -- uv run --with numpy python ../043-tune-gravitino-velox/behind.py [CLASS] [file|span] [SET]     no CLASS: the counts
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench"))
import t3  # noqa: E402

OTHERS = ("semble", "semble-all", "zvec-grep", "zvec-grep-short")
SETS = ("gravitino", "velox")


def load(sets=SETS, mine=None):
    """(set, query, level -> tool -> NDCG, tool -> hits). mine: set -> the file of the run, recipe 040 if None."""
    for scope in sets:
        path = lambda t: t3.EXP / f"036-heldout-sets-2/results/{t}-{scope}.json"  # noqa: B023, E731
        files = {"neo-grep": (mine or (lambda s: t3.EXP / f"040-symbol-repair/results/040-{s}.json"))(scope), **{t: path(t) for t in OTHERS}}
        runs = {t: {r["id"]: r["hits"] for r in json.loads(Path(f).read_text())["queries"]} for t, f in files.items()}
        for q in t3.load_queries(t3.scope_of(scope)[2]):
            s = {t: t3.score(r[q["id"]], q["relevant"]) for t, r in runs.items()}
            yield scope, q, {lv: {t: s[t][lv]["ndcg10"] for t in s} for lv in ("file", "span")}, {t: r[q["id"]] for t, r in runs.items()}


def show(scope, q, s, hits, level):
    print(f"\n## {q['id']}: {q['query']}")
    for lv in s:
        print(f"  {lv}: " + " ".join(f"{t}={v:.3f}" for t, v in s[lv].items()))
    for x in q["relevant"]:
        print(f"  LABEL g{x['grade']} {x['path']}:{x['start_line']}-{x['end_line']}")
    best = max(OTHERS, key=lambda t: s[level][t])
    for t in ("neo-grep", best):
        for n, h in enumerate(hits[t], 1):
            marks = [x for x in q["relevant"] if x["path"] == h["path"]]
            on = "*" if any(t3._overlap(h, x) for x in marks) else "f" if marks else " "
            print(f"  {t:10} {n:2}{on} {h['path']}:{h['start_line']}-{h['end_line']}")


if __name__ == "__main__":
    data = list(load())
    if len(sys.argv) > 1:
        lv = sys.argv[2] if len(sys.argv) > 2 else "span"
        gap = lambda d: d[2][lv]["neo-grep"] - max(d[2][lv][t] for t in OTHERS)  # noqa: E731
        for d in sorted((d for d in data if d[1]["class"] == sys.argv[1] and gap(d) < -1e-9 and d[0] in sys.argv[3:4] + [x for x in SETS if len(sys.argv) < 4]), key=gap):
            show(*d, lv)
    else:
        print("| set | class | behind the best other, file / span | ahead, file / span | sum of what is lost, file / span |\n| --- | --- | --- | --- | --- |")
        for scope in SETS:
            for c in sorted({d[1]["class"] for d in data}):
                x = [[d[2][lv]["neo-grep"] - max(d[2][lv][t] for t in OTHERS) for lv in ("file", "span")] for d in data if d[0] == scope and d[1]["class"] == c]
                f = lambda g: " / ".join(g([r[i] for r in x]) for i in (0, 1))  # noqa: B023, E731
                print(f"| {scope} | {c} | {f(lambda v: str(sum(a < -1e-9 for a in v)))} | {f(lambda v: str(sum(a > 1e-9 for a in v)))} | {f(lambda v: f'{sum(a for a in v if a < 0):.2f}')} |")
