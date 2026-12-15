"""NDCG@10 of the stored runs before and after the labels of this round, and neo-grep (040) minus the others: the paired bootstrap of 036 and 040, 200,000 draws.

    mise x -- uv run --project ../bench --with numpy python scores.py > results/scores.txt     # after pool.py join
"""

import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "bench"), str(HERE.parent / "021-heldout-sets")]
import t3  # noqa: E402
from repos import set_dir  # noqa: E402

RUNS = {"iggy": "034-blind-judging", "galaxy": "034-blind-judging", "gravitino": "036-heldout-sets-2", "velox": "036-heldout-sets-2"}
MINE, OTHERS = "neo-grep", ("semble", "semble-all", "zvec-grep", "zvec-grep-short")
TOOLS, LEVELS = (MINE, *OTHERS), ("file", "span")
POOLED = [json.loads(t) for t in (HERE / "pooled.jsonl").read_text().splitlines()]
DOUBTFUL = [(c["id"], c["added"]) for c in POOLED if c.get("added") and c["doubtful"]]
BESIDE = [(c["id"], c["added"]) for c in POOLED if c.get("added") and not c["shown"]]
number = lambda v: f"{v:.3f}".replace("0.", ".", 1)  # noqa: E731


def labels(q, which):
    """Which labels count: 'after' all, 'before' without those of this round, the others drop a part of this round or add what the judge says of the earlier results."""
    mine = [r for r in q["relevant"] if r.get("by") == "pool-041"]
    out = [r for r in q["relevant"] if r.get("by") != "pool-041"]
    if which == "firm":
        mine = [r for r in mine if (q["id"], r) not in DOUBTFUL]
    elif which == "strict":
        mine = [r for r in mine if r["grade"] == 2]
    elif which == "shown":
        mine = [r for r in mine if (q["id"], r) not in BESIDE]
    elif which == "judge":  # what an earlier round refused and this judge accepts
        mine += [{"path": c["path"], "start_line": c["label"][0], "end_line": c["label"][1], "grade": c["grade"]} for c in POOLED if c["id"] == q["id"] and c.get("grade") and not c["new"] and not c["earlier"]]
    return out + (mine if which != "before" else [])


def load():
    """The queries of all sets with their set, and per tool the hits of each."""
    asked, hits = [], {t: [] for t in TOOLS}
    for repo, where in RUNS.items():
        qs = t3.load_queries(set_dir(repo) / "queries-fair.jsonl")
        asked += [q | {"set": repo} for q in qs]
        for t in TOOLS:
            path = HERE.parent / (f"040-symbol-repair/results/040-{repo}.json" if t == MINE else f"{where}/results/{t}-{repo}.json")
            run = json.loads(path.read_text())["queries"]
            assert [r["id"] for r in run] == [q["id"] for q in qs] and not any("error" in r for r in run), path
            hits[t] += [r["hits"] for r in run]
    return asked, hits


ASKED, HITS = load()
SET, CLASS = (np.array([q[k] for q in ASKED]) for k in ("set", "class"))


def data(which, drop=None):
    """{(tool, level): NDCG@10 per query}; `drop` is one (query, label) left out."""
    out = {(t, level): np.empty(len(ASKED)) for t in TOOLS for level in LEVELS}
    for i, q in enumerate(ASKED):
        spans = [r for r in labels(q, which) if (q["id"], r) != drop]
        for t in TOOLS:
            s = t3.score(HITS[t][i], spans)
            for level in LEVELS:
                out[t, level][i] = s[level]["ndcg10"]
    return out


def against(x, keep, level, other=None):
    """(mean, low, high, the other tool, won / tie / lost) of neo-grep minus the best other."""
    other = other or max(OTHERS, key=lambda t: x[t, level][keep].mean())
    d, rng = (x[MINE, level] - x[other, level])[keep], np.random.default_rng(0)
    lo, hi = np.percentile(np.concatenate([rng.choice(d, (10_000, len(d))).mean(1) for _ in range(20)]), (2.5, 97.5))
    return d.mean(), lo, hi, other, "won" if lo > 0 else "lost" if hi < 0 else "tie"


def show(r):
    return f"{r[0]:+.3f} [{r[1]:+.3f}, {r[2]:+.3f}] {r[3]} | {r[4]}"


def cuts():
    sets = {**{s: SET == s for s in RUNS}, "iggy + galaxy": np.isin(SET, ("iggy", "galaxy")), "gravitino + velox": np.isin(SET, ("gravitino", "velox")), "all four": np.ones(len(SET), bool)}
    classes = sorted(set(CLASS))
    top = [("all four", "all four", None), ("iggy + galaxy", "iggy + galaxy", None), ("gravitino + velox", "gravitino + velox", None), *((s, s, None) for s in RUNS)]
    top += [(f"{s}, {c}", s, c) for s in ("all four", "iggy + galaxy", "gravitino + velox", *RUNS) for c in classes]
    return [(name, sets[s] & ((CLASS == c) | (c is None))) for name, s, c in top]


def main():
    x = {k: data(k) for k in ("before", "after", "firm", "strict", "shown", "judge")}
    changed = []
    for level in LEVELS:
        print(f"\n## {level} NDCG@10, before -> after\n\n| queries | n | {' | '.join(TOOLS)} |\n| --- | ---: |{' --- |' * 5}")
        for name, keep in cuts():
            print(f"| {name} | {keep.sum()} | " + " | ".join(f"{number(x['before'][t, level][keep].mean())} -> {number(x['after'][t, level][keep].mean())}" for t in TOOLS) + " |")
        print(f"\n## {level} NDCG@10, neo-grep minus the best other\n\n| queries | before | | after | | after, without the doubtful labels | |\n| --- |{' --- |' * 6}")
        for name, keep in cuts():
            b, a, f = (against(x[k], keep, level) for k in ("before", "after", "firm"))
            print(f"| {name} | {show(b)} | {show(a)} | {show(f)} |")
            if len({b[4], a[4], f[4]}) > 1 or b[3] != a[3]:
                changed.append((name, keep, level, b, a, f))
        print(f"\n## {level} NDCG@10, neo-grep minus every other, after\n\n| queries | {' | '.join(f'{t} | ' for t in OTHERS)} |\n| --- |{' --- |' * 8}")
        for name, keep in cuts()[:13]:
            print(f"| {name} | " + " | ".join(show(against(x["after"], keep, level, t)) for t in OTHERS) + " |")
        print(f"\n## {level} NDCG@10, neo-grep minus the best other, with other labels\n\n| queries | of this round only grade 2 | | only labels that the result shows | | and what this judge accepts of the earlier results | |\n| --- |{' --- |' * 6}")
        for name, keep in cuts()[:13]:
            print(f"| {name} | " + " | ".join(show(against(x[k], keep, level)) for k in ("strict", "shown", "judge")) + " |")
    print("\n## Comparisons whose outcome or best other tool changes, and the labels that carry them")
    for name, keep, level, b, a, f in changed:
        print(f"\n{name}, {level}: {show(b)} -> {show(a)}; without the doubtful {show(f)}")
        for i in np.flatnonzero(keep):
            q = ASKED[i]
            was, now = (x[k][MINE, level][i] - x[k][a[3], level][i] for k in ("before", "after"))
            if abs(was - now) > 1e-9:
                for r in (r for r in q["relevant"] if r.get("by") == "pool-041"):
                    print(f"  {q['id']}, difference {was:+.3f} -> {now:+.3f}; label grade {r['grade']}{', doubtful' * ((q['id'], r) in DOUBTFUL)}; without it: {show(against(data('after', (q['id'], r)), keep, level))}")


if __name__ == "__main__":
    main()
