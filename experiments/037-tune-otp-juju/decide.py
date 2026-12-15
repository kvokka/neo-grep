"""Recipe 037 against 031 (`main`) and the other tools, from stored runs. No tool runs. From experiments/bench:
    $P/decide.py > ../037-tune-otp-juju/results/decision.txt
Paired bootstrap, 10,000 draws; on semble's benchmark repositories are drawn first. Writes unjudged.jsonl, with no query text.
"""
import json
from collections import defaultdict

import numpy as np
from lab import EXP, interval, l31, t3

SPLIT, T3SPLIT = l31.SPLIT, l31.T3SPLIT
OTHERS = ("semble", "semble-all", "zvec-grep", "zvec-grep-short")
HELD = ("iggy", "galaxy")
OWN = EXP / "037-tune-otp-juju/results"
METRICS = [("file", "ndcg10"), ("span", "ndcg10"), ("file", "s1"), ("span", "s1"), ("span", "r100L"), ("span", "cov5")]


def path_of(tool, scope):
    if tool == "037":
        return OWN / f"037-{scope}.json"
    if scope == "fair":
        return EXP / "031-accuracy-ties/results/031-fair.json" if tool == "031" else EXP / f"bench/results/t3-{tool}-fair.json"
    return EXP / f"034-blind-judging/results/{'neo-grep' if tool == '031' else tool}-{scope}.json"


def rows(scope, tool):
    asked, out = {q["id"]: q for q in t3.load_queries(t3.scope_of(scope)[2])}, {}
    for r in json.loads(path_of(tool, scope).read_text())["queries"]:
        s = t3.score(r["hits"], asked[r["id"]]["relevant"])
        out[scope, r["id"]] = ([s[a][b] for a, b in METRICS] + [s["lines5"]], r["class"], r["hits"])
    assert len(out) == len(asked)
    return out


def verdict(s):
    low, high = (float(x) for x in s.split("[")[1].rstrip("]").split(","))
    return "won" if low > 0 else "lost" if high < 0 else "tie"


def table(title, data, keep=lambda k: True, classes=True):
    keys = [k for k in data["037"] if keep(k)]
    x = {t: np.array([data[t][k][0] for k in keys]) for t in data}
    print(f"\n## {title}, {len(keys)} queries\n\n| | " + " | ".join(" ".join(m) for m in METRICS) + " | lines top 5 |\n" + "| --- " * 8 + "|")
    for t, v in x.items():
        print(f"| {t} | " + " | ".join(f"{m:.3f}" for m in v.mean(0)[:-1]) + f" | {v.mean(0)[-1]:.0f} |")
    print("| 037 - 031 | " + " | ".join(interval(d) for d in (x["037"] - x["031"]).T) + " |")
    print("\n| class | level | 031 | 037 | 037 - 031 | better / worse | 037 - the best other | | 031 - the best other |\n" + "| --- " * 9 + "|")
    cls = np.array([data["037"][k][1] for k in keys])
    for c in ("all", *(sorted(set(cls)) if classes else ())):
        for i in (0, 1):
            y = {t: v[(cls == c) | (c == "all")][:, i] for t, v in x.items()}
            t = max(OTHERS, key=lambda t: y[t].mean())  # noqa: B023
            d, e = y["037"] - y["031"], interval(y["037"] - y[t])
            print(f"| {c} | {METRICS[i][0]} | {y['031'].mean():.3f} | {y['037'].mean():.3f} | {interval(d)} | {(d > 1e-9).sum()} / {(d < -1e-9).sum()} | {e} {t} {y[t].mean():.3f} | {verdict(e)} | {interval(y['031'] - y[t])} |")


def semble_set():
    paths = {"037": OWN / "037-semble-bench.json", "031": EXP / "031-accuracy-ties/results/031-semble-bench.json",
             "semble": EXP / "bench/results/semble-full.json", "zvec-grep": EXP / "029-search-cost/results/bench-zvec-grep.json"}
    data = {}
    for t, path in paths.items():
        n, data[t] = defaultdict(int), {}
        for q in json.loads(path.read_text())["queries"]:
            data[t][q["repo"], n[q["repo"]]] = (q["ndcg10"], float(q["mrr10"] == 1), q["category"])
            n[q["repo"]] += 1
    print("## semble's benchmark\n\n| queries | 031 | 037 | semble | zvec-grep | 037 - 031 | 037 - semble | 037 - zvec-grep |\n" + "| --- " * 8 + "|")
    sets = {h: [k for k in data["037"] if h == "all" or k[0] in SPLIT[h]] for h in ("test", "dev", "all")}
    for what, cat in (("NDCG@10", None), ("success@1", None), ("symbol", "symbol"), ("semantic", "semantic"), ("architecture", "architecture")):
        i = int(what == "success@1")
        for h, keys in sets.items():
            keys = [k for k in keys if not cat or data["037"][k][2] == cat]
            x = {t: np.array([v[k][i] for k in keys]) for t, v in data.items()}
            groups = None if cat else [k[0] for k in keys]
            mean = lambda v: v.mean() if cat else np.mean([v[[k[0] == r for k in keys]].mean() for r in dict.fromkeys(groups)])  # noqa: B023, E731
            print(f"| {what}, {h}, {len(keys)} | " + " | ".join(f"{mean(x[t]):.4f}" for t in ("031", "037", "semble", "zvec-grep")) + " | "
                  + " | ".join(interval(x["037"] - x[t], groups) for t in ("031", "semble", "zvec-grep")) + " |")


def unjudged(data):
    touch = lambda h, s: h["path"] == s["path"] and h["start_line"] <= s["end_line"] and s["start_line"] <= h["end_line"]  # noqa: E731
    known, out = defaultdict(list), []
    for scope in HELD:
        for line in (EXP / f"025-fair-labels/pooled_{scope}.jsonl").read_text().splitlines():
            known[json.loads(line)["id"]].append(json.loads(line))
        for q in t3.load_queries(t3.scope_of(scope)[2]):
            known[q["id"]] += q["relevant"]
    for line in (EXP / "034-blind-judging/pooled.jsonl").read_text().splitlines():
        known[json.loads(line)["id"]].append(json.loads(line))
    print("\n## Results in the held-out top 5 that nobody has judged\n")
    for scope in HELD:
        for tool in ("031", "037"):
            new = [{"set": s, "id": i, "rank": n, **{f: h[f] for f in ("path", "start_line", "end_line")}} for (s, i), r in data[tool].items() if s == scope
                   for n, h in enumerate(r[2][:5], 1) if not any(touch(h, x) for x in known[i])]
            print(f"{scope} {tool}: {len(new)} of 750")
            out += new if tool == "037" else []
    (OWN.parent / "unjudged.jsonl").write_text("".join(json.dumps(x) + "\n" for x in out))


if __name__ == "__main__":
    semble_set()
    tools = ("037", "031", *OTHERS)
    fair = {t: rows("fair", t) for t in tools}
    for half in ("test", "dev"):
        table(f"t3code, {half}" + (" (held out)" if half == "test" else " (tuning)"), fair, lambda k: k[1] in T3SPLIT[half])  # noqa: B023
    data = {t: {k: v for s in (*HELD, "juju", "otp") for k, v in rows(s, t).items()} for t in tools}
    table("iggy and galaxy (held out)", data, lambda k: k[0] in HELD)
    for scope in HELD:
        table(f"{scope} (held out)", data, lambda k: k[0] == scope, classes=False)  # noqa: B023
    for scope in ("juju", "otp"):
        table(f"{scope} (tuning)", data, lambda k: k[0] == scope)  # noqa: B023
    table("all four, two of them tuning sets", data)
    unjudged(data)
