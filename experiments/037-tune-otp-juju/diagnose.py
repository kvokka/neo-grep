"""Where `ng` is behind the best other tool on otp and juju, from the stored runs of 034. From experiments/bench:
    mise x -- uv run --with numpy python ../037-tune-otp-juju/diagnose.py [CLASS] [file|span]     no CLASS: the counts
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))
import t3  # noqa: E402

RUNS = t3.EXP / "034-blind-judging/results"
OTHERS = ("semble", "semble-all", "zvec-grep", "zvec-grep-short")
SETS = ("juju", "otp")


def load():
    """(query, level -> tool -> NDCG, tool -> hits)"""
    for scope in SETS:
        runs = {t: {r["id"]: r["hits"] for r in json.loads((RUNS / f"{t}-{scope}.json").read_text())["queries"]} for t in ("neo-grep", *OTHERS)}
        for q in t3.load_queries(t3.scope_of(scope)[2]):
            s = {t: t3.score(r[q["id"]], q["relevant"]) for t, r in runs.items()}
            yield scope, q, {lv: {t: s[t][lv]["ndcg10"] for t in s} for lv in ("file", "span")}, {t: r[q["id"]] for t, r in runs.items()}


def show(scope, q, s, hits):
    print(f"\n## {q['id']}: {q['query']}")
    for lv in s:
        print(f"  {lv}: " + " ".join(f"{t}={v:.3f}" for t, v in s[lv].items()))
    for x in q["relevant"]:
        print(f"  LABEL g{x['grade']} {x['path']}:{x['start_line']}-{x['end_line']}")
    best = max(OTHERS, key=lambda t: s["span"][t])
    for t in ("neo-grep", best):
        for n, h in enumerate(hits[t], 1):
            marks = [x for x in q["relevant"] if x["path"] == h["path"]]
            on = "*" if any(t3._overlap(h, x) for x in marks) else "f" if marks else " "
            print(f"  {t:10} {n:2}{on} {h['path']}:{h['start_line']}-{h['end_line']}")


if __name__ == "__main__":
    data = list(load())
    if len(sys.argv) > 1:
        lv = sys.argv[2] if len(sys.argv) > 2 else "span"
        bad = [d for d in data if d[1]["class"] == sys.argv[1] and max(d[2][lv][t] for t in OTHERS) > d[2][lv]["neo-grep"] + 1e-9]
        for d in sorted(bad, key=lambda d: d[2][lv]["neo-grep"] - max(d[2][lv][t] for t in OTHERS)):
            show(*d)
    else:
        print("| set | class | behind the best other, file / span | ahead, file / span | sum of what is lost, file / span |\n| --- | --- | --- | --- | --- |")
        for scope in SETS:
            for c in sorted({d[1]["class"] for d in data}):
                x = [[d[2][lv]["neo-grep"] - max(d[2][lv][t] for t in OTHERS) for lv in ("file", "span")] for d in data if d[0] == scope and d[1]["class"] == c]
                f = lambda g: " / ".join(g([r[i] for r in x]) for i in (0, 1))  # noqa: B023, E731
                print(f"| {scope} | {c} | {f(lambda v: str(sum(a < -1e-9 for a in v)))} | {f(lambda v: str(sum(a > 1e-9 for a in v)))} | {f(lambda v: f'{sum(a for a in v if a < 0):.2f}')} |")
