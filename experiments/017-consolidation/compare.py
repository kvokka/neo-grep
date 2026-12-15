"""The same two rankers (without a model, with the two file vectors), refitted on each table: compare.py SCOPE-TAG..."""
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context

from fit import Data, baseline, cv, evaluate, show
from lab import load

FREE = "bm_max*raw bm_sum3 is_test ex_any extra_parts d_best depth".split()
K, GAP = int(os.environ.get("K", 500)), float(os.environ.get("GAP", 3))


def one(tag):
    d = Data(load(f"se-{tag}"), load(f"t3-{tag}"), k=K)
    qs = d.queries("dev")
    raw = {(r, q): d.j[r].score(q, d.r[r][0][q]["order"][:10]) for r, q, _ in qs}
    return tag, raw, cv(d, qs, FREE, gap=GAP), cv(d, qs, [*FREE, "de_file"], gap=GAP)


if __name__ == "__main__":
    B = baseline("all")
    with ProcessPoolExecutor(4, get_context("fork")) as ex:
        for tag, *res in ex.map(one, sys.argv[1:]):
            for n, r in zip(("raw", "no model", "file vector"), res):
                show(f"{tag} {n}", r, B)
