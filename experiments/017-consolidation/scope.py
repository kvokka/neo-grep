"""Question 4: the chosen ranker on each set of files and each chunker, refitted each time: scope.py SCOPE-TAG..."""
import sys

from fit import Data, baseline, cv, show
from lab import load
from refine import TEN

if __name__ == "__main__":
    B, ref = baseline("all"), None
    for tag in sys.argv[1:]:
        d = Data(load(f"se-{tag}"), load(f"t3-{tag}"), pool=("bm",), k=500)
        r = cv(d, d.queries("dev"), TEN, gap=3)
        show(tag, r, ref or B)
        ref = ref or r
        t = [c for c in {x["category"] for x in d.r["t3code"][1].c.tasks}]
        print("     " + " | ".join(f"{c} " + "/".join(f"{sum(v) / len(v):.3f}" for i in (0, 1) for v in [[m[i] for (a, q), m in r.items() if a == "t3code" and d.r[a][1].c.tasks[q]["category"] == c]]) for c in sorted(t)))
