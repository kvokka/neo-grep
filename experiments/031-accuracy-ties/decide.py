"""Recipe 031 against 024 and the other tools, from stored runs. No tool runs. From experiments/bench:
    mise x -- uv run --with numpy python ../031-accuracy-ties/decide.py > ../031-accuracy-ties/results/decision.txt
Paired bootstrap, 10,000 draws; on semble's benchmark repositories are drawn first. Writes unjudged.jsonl.
"""
import json
from collections import defaultdict
from pathlib import Path

import numpy as np
from lab import EXP, SPLIT, T3SPLIT, interval, t3

HELD = ("juju", "otp", "iggy", "galaxy")
OTHERS = ("semble", "semble-all", "zvec-grep", "zvec-grep-short")
RUNS = {"031": EXP / "031-accuracy-ties/results", "024": EXP / "028-recipe-024-port/results"}
METRICS = [("file", "ndcg10"), ("span", "ndcg10"), ("file", "s1"), ("span", "s1"), ("span", "r100L"), ("span", "cov5")]
queries = lambda path: json.loads(path.read_text())["queries"]  # noqa: E731


def rows(scope, tool):
    path = RUNS[tool] / f"{tool}-{scope}.json" if tool in RUNS else EXP / f"bench/results/t3-{tool}-{scope}.json"
    asked, out = {q["id"]: q for q in t3.load_queries(t3.scope_of(scope)[2])}, {}
    for r in queries(path):
        s = t3.score(r["hits"], asked[r["id"]]["relevant"])
        out[scope, r["id"]] = ([s[a][b] for a, b in METRICS] + [s["lines5"]], r["class"], r["hits"])
    assert len(out) == len(asked)
    return out


def table(title, data, keep=lambda k: True):
    keys = [k for k in data["031"] if keep(k)]
    x = {t: np.array([data[t][k][0] for k in keys]) for t in data}
    print(f"\n## {title}, {len(keys)} queries\n\n| | " + " | ".join(" ".join(m) for m in METRICS) + " | lines top 5 |")
    for t, v in x.items():
        print(f"| {t} | " + " | ".join(f"{m:.3f}" for m in v.mean(0)[:-1]) + f" | {v.mean(0)[-1]:.0f} |")
    print("| 031 - 024 | " + " | ".join(interval(d) for d in (x["031"] - x["024"]).T) + " |")
    best = [max(OTHERS, key=lambda t: x[t][:, i].mean()) for i in range(len(METRICS))]
    print("| 031 - the best other | " + " | ".join(f"{interval(x['031'][:, i] - x[t][:, i])} {t}" for i, t in enumerate(best)) + " |")
    print("| 024 - the best other | " + " | ".join(f"{interval(x['024'][:, i] - x[t][:, i])} {t}" for i, t in enumerate(best)) + " |")
    print("\n| class | level | 024 | 031 | 031 - 024 | 031 - the best other |")
    classes = np.array([data["031"][k][1] for k in keys])
    for c in sorted(set(classes)):
        for i in (0, 1):
            y = {t: v[classes == c][:, i] for t, v in x.items()}
            t = max(OTHERS, key=lambda t: y[t].mean())  # noqa: B023
            print(f"| {c} | {METRICS[i][0]} | {y['024'].mean():.3f} | {y['031'].mean():.3f} | {interval(y['031'] - y['024'])} | {interval(y['031'] - y[t])} {t} {y[t].mean():.3f} |")


def semble_set():
    paths = {t: p / f"{t}-semble-bench.json" for t, p in RUNS.items()}
    paths |= {"semble": EXP / "bench/results/semble-full.json", "zvec-grep": EXP / "029-search-cost/results/bench-zvec-grep.json"}
    data = {}
    for t, path in paths.items():
        n, data[t] = defaultdict(int), {}
        for q in queries(path):
            data[t][q["repo"], n[q["repo"]]] = (q["ndcg10"], float(q["mrr10"] == 1), q["category"])
            n[q["repo"]] += 1
    print("## semble's benchmark\n\n| queries | 024 | 031 | semble | zvec-grep | 031 - 024 | 031 - semble | 031 - zvec-grep |")
    sets = {h: [k for k in data["031"] if h == "all" or k[0] in SPLIT[h]] for h in ("all", "dev", "test")}
    for what, cat in (("NDCG@10", None), ("success@1", None), ("symbol", "symbol"), ("semantic", "semantic"), ("architecture", "architecture")):
        i = int(what == "success@1")
        for h, keys in sets.items():
            keys = [k for k in keys if not cat or data["031"][k][2] == cat]
            x = {t: np.array([v[k][i] for k in keys]) for t, v in data.items()}
            groups = None if cat else [k[0] for k in keys]  # a class: queries are drawn one by one
            mean = lambda v: v.mean() if cat else np.mean([v[[k[0] == r for k in keys]].mean() for r in dict.fromkeys(groups)])  # noqa: B023, E731
            print(f"| {what}, {h}, {len(keys)} | " + " | ".join(f"{mean(x[t]):.4f}" for t in ("024", "031", "semble", "zvec-grep")) + " | "
                  + " | ".join(interval(x["031"] - x[t], groups) for t in ("024", "semble", "zvec-grep")) + " |")


def unjudged(data):
    touch = lambda h, s: h["path"] == s["path"] and h["start_line"] <= s["end_line"] and s["start_line"] <= h["end_line"]  # noqa: E731
    out = []
    print("\n## Results in the top 5 that nobody has judged\n")
    for scope in HELD:
        known = defaultdict(list)
        for line in (EXP / f"025-fair-labels/pooled_{scope}.jsonl").read_text().splitlines():
            known[json.loads(line)["id"]].append(json.loads(line))
        for q in t3.load_queries(t3.scope_of(scope)[2]):
            known[q["id"]] += q["relevant"]
        for tool in ("024", "031"):
            new = [{"set": s, "id": i, "rank": n, **{f: h[f] for f in ("path", "start_line", "end_line")}} for (s, i), r in data[tool].items() if s == scope
                   for n, h in enumerate(r[2][:5], 1) if not any(touch(h, x) for x in known[i])]
            print(f"{scope} {tool}: {len(new)}")
            out += new if tool == "031" else []
    Path(__file__).with_name("unjudged.jsonl").write_text("".join(json.dumps(x) + "\n" for x in out))


if __name__ == "__main__":
    semble_set()
    fair = {t: rows("fair", t) for t in ("031", "024", *OTHERS)}
    table("t3code", fair)
    for half in ("dev", "test"):
        table(f"t3code, {half}", fair, lambda k: k[1] in T3SPLIT[half])  # noqa: B023
    held = {t: {k: v for s in HELD for k, v in rows(s, t).items()} for t in ("031", "024", *OTHERS)}
    for scope in HELD:
        table(scope, held, lambda k: k[0] == scope)  # noqa: B023
    table("the four held-out sets", held)
    unjudged(held)
