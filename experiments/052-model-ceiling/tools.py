"""`ng` and the competitors on all open queries, by class: results/tools.txt, from the runs of competitors.py."""
import json

import numpy as np
from lab import CACHE, TREES, cell

TOOLS = ("ng", "semble", "semble-all", "zvec-grep", "zvec-grep-short")


def main():
    runs = {n: [(tree, json.loads((CACHE / f"competitors/{n}-{tree}.json").read_text())) for tree in TREES] for n in TOOLS}
    rows = {n: np.array([(q["file"]["ndcg10"], q["span"]["ndcg10"]) for _, r in v for q in r["queries"]]) for n, v in runs.items()}
    ids = {n: [q["id"] for _, r in v for q in r["queries"]] for n, v in runs.items()}
    assert all(x == ids["ng"] for x in ids.values())
    classes = np.array([q["class"] for _, r in runs["ng"] for q in r["queries"]])
    print(f"{len(classes)} queries, file / span NDCG@10. The last two columns: `ng` minus the best other mean\n")
    print("| class | n | " + " | ".join(TOOLS) + " | file | span |\n|" + " --- |" * (len(TOOLS) + 4))
    for name in ("all", *sorted(set(classes))):
        m = (classes == name) | (name == "all")
        best = [max(TOOLS[1:], key=lambda n: rows[n][m, j].mean()) for j in (0, 1)]
        print(f"| {name} | {m.sum()} | " + " | ".join(f"{rows[n][m, 0].mean():.3f} / {rows[n][m, 1].mean():.3f}" for n in TOOLS) + " | " + " | ".join(f"{cell(rows['ng'][m, j] - rows[b][m, j])} {b}" for j, b in enumerate(best)) + " |")
    print("\nnl-code by tree, file / span")
    for n in TOOLS:
        print(f"  {n}: " + ", ".join(f"{tree} " + " / ".join(f"{np.mean([q[k]['ndcg10'] for q in r['queries'] if q['class'] == 'nl-code']):.3f}" for k in ("file", "span")) for tree, r in runs[n]))
    print("\nfirst call with the build, s (shared machine): " + "; ".join(f"{n} " + " ".join(f"{r['build_s']:.0f}" for _, r in v) for n, v in runs.items()))
    print("peak RSS, MB (semble: this process; the others: the largest child): " + "; ".join(f"{n} " + " ".join(str(r["rss_mb"]) for _, r in v) for n, v in runs.items()))
    print("median query, ms (ng and zvec-grep: a process each; semble: in process): " + "; ".join(f"{n} " + " ".join(f"{np.median([q['ms'] for q in r['queries']]):.0f}" for _, r in v) for n, v in runs.items()))
    print("errors: " + ", ".join(f"{n} {sum('error' in q for _, r in v for q in r['queries'])}" for n, v in runs.items()))


if __name__ == "__main__":
    main()
