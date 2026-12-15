"""Recipe 043 on `orchard` and `flow`: its one run against recipe 040 and the other tools, as stored by 042.

    mise x -- uv run --project ../bench --with numpy python compare.py > results/scores.txt

Reads scores per query only, never the text of a query.
"""

import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "042-heldout-sets-3/results"
SETS = ("orchard", "flow")
OTHERS = ("semble", "semble-all", "zvec-grep", "zvec-grep-short")


def rows(path):
    return {q["id"]: q for q in json.loads(path.read_text())["queries"]}


def bounds(d, draws=200_000):
    rng = np.random.default_rng(0)
    return np.percentile(np.concatenate([rng.choice(d, (10_000, len(d))).mean(1) for _ in range(draws // 10_000)]), (2.5, 97.5))


def line(name, mine, other, ids, level):
    d = np.array([mine[i][level]["ndcg10"] - other[i][level]["ndcg10"] for i in ids])
    lo, hi = bounds(d)
    outcome = "won" if lo > 0 else "lost" if hi < 0 else "tie"
    return f"{name:16} {d.mean():+.3f} [{lo:+.3f}, {hi:+.3f}] {outcome}"


def main():
    new, old, others = {}, {}, {tool: {} for tool in OTHERS}
    for name in SETS:
        new |= rows(HERE / f"results/neo-grep-{name}.json")
        old |= rows(OLD / f"neo-grep-{name}.json")
        for tool in OTHERS:
            others[tool] |= rows(OLD / f"{tool}-{name}.json")
    assert new.keys() == old.keys()
    classes = sorted({q["class"] for q in new.values()})
    groups = [(name, [i for i in new if i.startswith(name)]) for name in SETS] + [("both", list(new))]
    groups += [(f"both, {c}", [i for i in new if new[i]["class"] == c]) for c in classes]
    groups += [(f"{name}, {c}", [i for i in new if i.startswith(name) and new[i]["class"] == c]) for name in SETS for c in classes]
    for level in ("file", "span"):
        for name, ids in groups:
            mean = lambda run: np.mean([run[i][level]["ndcg10"] for i in ids])
            print(f"\n{level}, {name}, {len(ids)} queries: 043 {mean(new):.3f}, 040 {mean(old):.3f}, " + ", ".join(f"{t} {mean(others[t]):.3f}" for t in OTHERS))
            print("  " + line("043 - 040", new, old, ids, level))
            # The printed lines of zvec-grep are the same tool as its entities: one rival, its better form.
            best = max(OTHERS, key=lambda tool: mean(others[tool]))
            print("  " + line(f"043 - {best}", new, others[best], ids, level))
    lines = lambda run: np.mean([run[i]["lines5"] for i in run])
    print(f"\nlines in the top 5: 043 {lines(new):.1f}, 040 {lines(old):.1f}")


if __name__ == "__main__":
    main()
