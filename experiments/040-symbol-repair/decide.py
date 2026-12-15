"""Recipe 040 against 031, 037 and the other tools, from stored runs. No tool runs. From experiments/bench:
    $P/decide.py > ../040-symbol-repair/results/decision.txt
Paired bootstrap, 200,000 draws; on semble's benchmark repositories are drawn first. Writes unjudged.jsonl, with no query text.
"""
import json
from collections import defaultdict

import numpy as np
from lab040 import EXP, l31, t3

SPLIT, T3SPLIT = l31.SPLIT, l31.T3SPLIT
OTHERS, DRAWS = ("semble", "semble-all", "zvec-grep", "zvec-grep-short"), 200_000
OWN, NEW = EXP / "040-symbol-repair/results", ("gravitino", "velox")
LEVELS = (("file", "ndcg10"), ("span", "ndcg10"), ("span", "r100L"), ("span", "cov5"))


def interval(d, groups=None):
    """(text, won / tie / lost)"""
    d, rng, means = np.asarray(d, float), np.random.default_rng(0), []
    parts = [d] if groups is None else [d[np.asarray(groups) == g] for g in dict.fromkeys(groups)]
    for _ in range(DRAWS // 10_000):
        m = np.array([rng.choice(p, (10_000, len(p))).mean(1) for p in parts])
        n = len(parts)
        means.append(m[0] if n == 1 else m[rng.integers(0, n, (10_000, n)), rng.integers(0, 10_000, (10_000, n))].mean(1))
    low, high = np.percentile(np.concatenate(means), (2.5, 97.5))
    return f"{np.mean([p.mean() for p in parts]):+.3f} [{low:+.4f}, {high:+.4f}]", "won" if low > 0 else "lost" if high < 0 else "tie"


def path_of(tool, scope):
    if tool == "040":
        return OWN / f"040-{scope}.json"
    if scope in NEW:
        return EXP / f"036-heldout-sets-2/results/{'neo-grep' if tool == '031' else tool}-{scope}.json"
    if tool == "037":
        return EXP / f"037-tune-otp-juju/results/037-{scope}.json"
    if scope == "fair":
        return EXP / "031-accuracy-ties/results/031-fair.json" if tool == "031" else EXP / f"bench/results/t3-{tool}-fair.json"
    return EXP / f"034-blind-judging/results/{'neo-grep' if tool == '031' else tool}-{scope}.json"


def rows(scope, tool):
    asked, out = {q["id"]: q for q in t3.load_queries(t3.scope_of(scope)[2])}, {}
    for r in json.loads(path_of(tool, scope).read_text())["queries"]:
        assert "error" not in r, (scope, tool)
        s = t3.score(r["hits"], asked[r["id"]]["relevant"])
        out[scope, r["id"]] = ([s[a][b] for a, b in LEVELS] + [s["lines5"]], r["class"], r["hits"])
    assert len(out) == len(asked)
    return out


def table(title, scopes, keep=lambda k: True, classes=True):
    tools = ["040", *(["037"] if not set(scopes) & set(NEW) else []), "031", *OTHERS]
    data = {t: {k: v for s in scopes for k, v in rows(s, t).items() if keep(k)} for t in tools}
    keys = list(data["040"])
    x = {t: np.array([data[t][k][0] for k in keys]) for t in tools}
    cls = np.array([data["040"][k][1] for k in keys])
    print(f"\n## {title}, {len(keys)} queries\n\n| | file | span | r100L | cov5 | lines top 5 |\n" + "| --- " * 6 + "|")
    for t in tools:
        print(f"| {t} | " + " | ".join(f"{m:.3f}" for m in x[t].mean(0)[:-1]) + f" | {x[t].mean(0)[-1]:.0f} |")
    for b in tools[1 : tools.index("semble")]:
        print(f"| 040 - {b} | " + " | ".join(interval(d)[0] for d in (x["040"] - x[b]).T[:-1]) + " | |")
    print("\n| class | level | 031 | 037 | 040 | 040 - 031 | 040 - 037 | better / worse than 031 | best other | 040 - the best other | |\n" + "| --- " * 11 + "|")
    for c in ("all", *(sorted(set(cls)) if classes else ())):
        for i in (0, 1):
            y = {t: v[(cls == c) | (c == "all")][:, i] for t, v in x.items()}
            best = max(OTHERS, key=lambda t: y[t].mean())  # noqa: B023
            d, (text, word) = y["040"] - y["031"], interval(y["040"] - y[best])
            was = (f"{y['037'].mean():.3f}", interval(y["040"] - y["037"])[0]) if "037" in y else ("", "no run")
            print(f"| {c} | {LEVELS[i][0]} | {y['031'].mean():.3f} | {was[0]} | {y['040'].mean():.3f} | {interval(d)[0]} | {was[1]} | {(d > 1e-9).sum()} / {(d < -1e-9).sum()} | {best} {y[best].mean():.3f} | {text} | {word} |")


def semble_set():
    paths = {"040": OWN / "040-semble-bench.json", "037": EXP / "037-tune-otp-juju/results/037-semble-bench.json", "031": EXP / "031-accuracy-ties/results/031-semble-bench.json",
             "semble": EXP / "bench/results/semble-full.json", "zvec-grep": EXP / "029-search-cost/results/bench-zvec-grep.json"}
    data = {}
    for t, path in paths.items():
        n, data[t] = defaultdict(int), {}
        for q in json.loads(path.read_text())["queries"]:
            data[t][q["repo"], n[q["repo"]]] = (q["ndcg10"], q["category"])
            n[q["repo"]] += 1
    print("## semble's benchmark, NDCG@10\n\n| queries | 031 | 037 | 040 | semble | zvec-grep | 040 - 031 | 040 - 037 | 040 - semble | | 040 - zvec-grep | |\n" + "| --- " * 12 + "|")
    for cat in (None, "symbol", "semantic", "architecture"):
        for half in ("test", "dev", "all"):
            keys = [k for k in data["040"] if (half == "all" or k[0] in SPLIT[half]) and cat in (None, data["040"][k][1])]
            x = {t: np.array([v[k][0] for k in keys]) for t, v in data.items()}
            groups = None if cat else np.array([k[0] for k in keys])
            mean = lambda v: v.mean() if cat else np.mean([v[groups == r].mean() for r in dict.fromkeys(groups)])  # noqa: B023, E731
            of = {t: interval(x["040"] - x[t], groups) for t in ("031", "037", "semble", "zvec-grep")}
            print(f"| {cat or 'all classes'}, {half}, {len(keys)} | " + " | ".join(f"{mean(x[t]):.4f}" for t in ("031", "037", "040", "semble", "zvec-grep"))
                  + f" | {of['031'][0]} | {of['037'][0]} | {' | '.join(of['semble'])} | {' | '.join(of['zvec-grep'])} |")


def unjudged():
    touch = lambda h, s: h["path"] == s["path"] and h["start_line"] <= s["end_line"] and s["start_line"] <= h["end_line"]  # noqa: E731
    known, out = defaultdict(list), []
    pools = [EXP / "034-blind-judging/pooled.jsonl", *(EXP / f"025-fair-labels/pooled_{s}.jsonl" for s in ("iggy", "galaxy", "juju", "otp")), *(EXP / f"036-heldout-sets-2/pooled_{s}.jsonl" for s in NEW)]
    for pool in pools:
        for x in map(json.loads, pool.read_text().splitlines() if pool.exists() else ()):
            known[x["id"]].append(x)
    print("\n## Results in the top 5 that nobody has judged, of 750 per set\n\n| set | 031 | 037 | 040 |\n| --- | --- | --- | --- |")
    for scope in ("iggy", "galaxy", *NEW):
        for q in t3.load_queries(t3.scope_of(scope)[2]):
            known[q["id"]] += q["relevant"]
        count = {}
        for tool in ("031", "037", "040"):
            if path_of(tool, scope).exists():
                new = [{"set": s, "id": i, "rank": n, **{f: h[f] for f in ("path", "start_line", "end_line")}} for (s, i), r in rows(scope, tool).items()
                       for n, h in enumerate(r[2][:5], 1) if not any(touch(h, x) for x in known[i])]
                count[tool] = len(new)
                out += new if tool == "040" else []
        print(f"| {scope} | " + " | ".join(str(count.get(t, "no run")) for t in ("031", "037", "040")) + " |")
    (OWN.parent / "unjudged.jsonl").write_text("".join(json.dumps(x) + "\n" for x in out))


if __name__ == "__main__":
    semble_set()
    table("t3code, test half (held out)", ["fair"], lambda k: k[1] in T3SPLIT["test"])
    table("gravitino and velox (held out, first run after 031)", NEW)
    table("iggy and galaxy (held out, 037 was run there)", ["iggy", "galaxy"])
    for s in (*NEW, "iggy", "galaxy"):
        table(f"{s} (held out)", [s])
    for s in ("juju", "otp"):
        table(f"{s} (tuning)", [s])
    table("t3code, dev half (tuning)", ["fair"], lambda k: k[1] in T3SPLIT["dev"])
    unjudged()
