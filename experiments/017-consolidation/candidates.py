"""Question 1, second half: the same ranker, refitted, on each candidate set. Tuning halves, held-out folds."""
import sys

from fit import Data, baseline, cv, show
from lab import load

FREE = "bm_max*raw bm_sum3 is_test ex_any extra_parts d_best depth".split()
if __name__ == "__main__":
    scope, ch = sys.argv[1:3]
    d, B = Data(load(f"se-{scope}-{ch}"), load(f"t3-{scope}-{ch}")), baseline("all")
    qs = d.queries("dev")
    for tag, feats in (("no model", FREE), ("file vectors", [*FREE, "de_file"])):
        print(f"\n{tag}: {' '.join(feats)}")
        for pool, k in ((("bm",), 128), (("bm", "def"), 32), (("bm", "def"), 128), (("bm", "def"), 250), (("bm", "def"), 500), (("bm", "def", "lit"), 128),
                        (("bm", "def", "sh"), 128), (("bm", "def", "sh-prose"), 128), (("bm", "def", "de"), 128), (("bm", "def", "sh", "de"), 128)):
            d.pool(pool, k)
            show(f"{'+'.join(pool)} @{k}", cv(d, qs, feats, gap=3), B)
        for pool, more in ((("bm", "def"), ["sh_max"]), (("bm", "def", "sh"), ["sh_max"]), (("bm", "def", "sh-prose"), ["sh_max*prose"]), (("bm", "def", "sh"), ["sh_max", "sh_rrf"]),
                           (("bm", "def", "de"), ["de_rrf"]), (("bm", "def", "sh", "de"), ["sh_max", "de_rrf"]), (("bm", "def"), ["ms_max"]), (("bm", "def", "sh"), ["sh_max", "ms_max"])):
            d.pool(pool, 128)
            show(f"{'+'.join(pool)} @128, score {' '.join(more)}", cv(d, qs, [*feats, *more], gap=3), B)
