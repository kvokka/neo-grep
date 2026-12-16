"""The tables of README.md from results/; no tool runs. The cells look as in 047, whose script cannot be imported."""
import json
from collections import Counter
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
KINDS = ("wall", "cpu", "rss", "rss plain")


def verdict(r):
    return "won" if r[2] < 1 else "lost" if r[1] > 1 else "tie"


def cell(r):
    text = f"{r[0]:.2f} [{r[1]:.2f}, {r[2]:.2f}]"
    return text if verdict(r) == "won" else f"**{text} {verdict(r)}**"


def counts(rows, kind):
    c = Counter(verdict(r["ratios"][kind]) for r in rows)
    return f"{c['won']} / {c['tie']} / {c['lost']}"


R = HERE / "results"
load = lambda name: json.loads((R / f"{name}.json").read_text())["rows"]  # noqa: E731
for part in ("named", "flags"):
    before, after = {r["id"]: r for r in load(f"{part}-before")}, load(f"{part}-after")
    print(f"\n{part}: same output before {sum(r['same'] for r in before.values())}, after {sum(r['same'] for r in after)} of {len(after)}\n")
    print("| file | wall before | wall | CPU before | CPU | RSS before | RSS | RSS, no huge pages | wall ms: `rg`, `ng` | CPU ms | MiB |\n| --- " + "| --- " * 10 + "|")
    for r in after:
        of = lambda i, f: ", ".join(format(median(s[i] for s in r["samples"][n]), f) for n in ("base", "ng"))  # noqa: E731
        old = before[r["id"]]["ratios"]
        print(f"| {r['id']} | " + " | ".join([*(x for k in KINDS[:3] for x in (cell(old[k]), cell(r['ratios'][k]))), cell(r["ratios"]["rss plain"]), of(0, ".1f"), of(1, ".1f"), of(2, ".1f")]) + " |")
    print("| won / tie / lost | " + " | ".join(x for k in KINDS[:3] for x in (counts(before.values(), k), counts(after, k))) + " | " + counts(after, "rss plain") + " | | | |")
print("\n| group | checks | same output | wall | CPU | RSS | RSS, no huge pages | total wall ms | total CPU ms | 049: wall ms | CPU ms |\n| --- " + "| --- " * 10 + "|")
old = {(r["group"], r["id"]): r for f in (HERE.parent / "049-final-measurement-2/results").glob("*.json") if f.stem in ("suite", "moved") or f.stem.startswith("trees-") for r in json.loads(f.read_text())["rows"] if r["tool"] == "rg"}
rows = load("suite") + load("trees") + load("moved")
total = lambda rows, name, i: sum(median(s[i] for s in r["samples"][name]) for r in rows)  # noqa: E731
for group in dict.fromkeys(r["group"] for r in rows):
    some = [r for r in rows if r["group"] == group]
    ms = [f"{total(x, 'base', i):,.0f} to {total(x, 'ng', i):,.0f}" for x in (some, [old[group, r['id']] for r in some]) for i in (0, 1)]
    print(f"| {group} | {len(some)} | {sum(r['same'] and r['bytes_sorted_by_path'] is not False for r in some)} | " + " | ".join(counts(some, k) for k in KINDS) + " | " + " | ".join(ms) + " |")
for r in rows:
    if r["group"] == "walk" or max(r["ratios"][k][2] for k in KINDS) >= 0.97 or not r["same"]:
        print(f"| {r['group']} | {r['id']} | " + " | ".join(cell(r["ratios"][k]) for k in KINDS) + " |")
