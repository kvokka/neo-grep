"""The one run of the frozen recipe on `iggy`, `galaxy`, `orchard` and `flow`. From experiments/bench:
    mise x -- uv run python ../051-agent-names/names.py iggy galaxy orchard flow && gzip -n9 ../051-agent-names/names/names-opus-{iggy,galaxy,orchard,flow}.jsonl
    NG_FROZEN=... mise x -- uv run --with numpy python ../051-agent-names/closed.py > ../051-agent-names/results/closed.txt
Prints means and intervals per class and set, never a query, a name or a path. With `rivals`: their tables and `ng` against the best of them.
"""
import os
import sys

from lab import CLOSED, EXP, compare, np, rows_of, show, table

FROZEN = os.environ.get("NG_FROZEN", str(EXP / "_cache/ng-frozen"))


def against(base, new, sets):
    from rivals import TOOLS, scores
    r = rows_of(sets)
    big = r["set"] != "semble"
    for v, mine in (("base", base), ("line", new)):
        others = {t: scores(t, v, sets) for t in TOOLS}
        print(f"\n### `ng` against the best rival, all {'with the question only' if v == 'base' else 'with the names'}\n\n| queries | n | level | ng | semble | semble-all | zvec-grep | zvec-grep-short | ng minus the best |\n" + "| --- " * 9 + "|")
        groups = [("all of the large sets", big)] + [(c, big & (r["class"] == c)) for c in dict.fromkeys(r["class"][big])]
        groups += [("semble dev", ~big)] if not big.all() else []
        for name, m in groups:
            for i, level in enumerate(("file", "span")[: 1 if name == "semble dev" else 2]):
                best = max(TOOLS, key=lambda t: others[t][m, i].mean())
                cells = " | ".join(f"{others[t][m, i].mean():.3f}" for t in TOOLS)
                own = list(r["repo"][m]) if name == "semble dev" else None
                print(f"| {name} | {m.sum()} | {level} | {mine[m, i].mean():.3f} | {cells} | {show((mine - others[best])[m, i], own)} ({best}) |")


if __name__ == "__main__":
    sets = sys.argv[2:] or CLOSED
    base, new = table("base", sets, exe=FROZEN), table("list", sets, exe=FROZEN)
    if sys.argv[1:2] == ["rivals"]:
        against(base, new, sets)
    else:
        compare("The frozen recipe with names against the question", base, new, sets)
