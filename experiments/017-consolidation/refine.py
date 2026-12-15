"""Add and drop single features around the eight of candidates.py: refine.py SCOPE-TAG. A feature stays if neither set loses."""
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context

import select_features as S
from fit import Data, J, baseline, cv, show, summary
from lab import load

BASE = "bm_max*raw bm_sum3 is_test ex_any extra_parts d_best depth de_file".split()
TEN = [*BASE, "lang*prose", "phrase"]
MORE = [f for f in S.FREE if f not in ("bm_max", "bm_sum3")] + ["lang*prose", "lit*prose", "lit*ident", "bm_max", "bm_sum3*raw", "bm_file*ideal", "bm_path*ideal", "cov_file*idf", "cov_chunk*idf", "de_file*prose", "de_path", "de_path*prose"]


def one(f):
    return f, summary(cv(S.D, S.QS, f, gap=3))


if __name__ == "__main__":
    tag = sys.argv[1]
    S.D = Data(load(f"se-{tag}"), load(f"t3-{tag}"), pool=("bm",), k=500)
    S.QS, B = S.D.queries("dev"), baseline("all")
    with ProcessPoolExecutor(8, get_context("fork")) as ex:
        have = BASE
        while True:
            _, m0 = one(have)
            t0 = (m0["t3_file"] + m0["t3_span"]) / 2
            print(f"\n{' '.join(have)}\n  J={J(m0):.4f} se={m0['se']:.4f} t3={t0:.4f}")
            res = []
            for f, m in ex.map(one, [[*have, x] for x in MORE if x not in have]):
                res.append((J(m) - J(m0), f[-1], m["se"] - m0["se"], (m["t3_file"] + m["t3_span"]) / 2 - t0))
            res.sort(reverse=True)
            print("  add:  " + "  ".join(f"{n} {g:+.4f} ({a:+.4f} {b:+.4f})" for g, n, a, b in res[:14]))
            ok = [r for r in res if r[0] > 0.001 and r[2] > -0.0005 and r[3] > -0.0005]
            if not ok:
                break
            have = [*have, ok[0][1]]
        for f, m in ex.map(one, [[x for x in have if x != y] for y in have]):
            gone = next(x for x in have if x not in f)
            print(f"  - {gone:<14} J {J(m) - J(m0):+.4f} se {m['se'] - m0['se']:+.4f} t3 {(m['t3_file'] + m['t3_span']) / 2 - t0:+.4f}")
        show("final", cv(S.D, S.QS, have, gap=3), B)
