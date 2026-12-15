"""Question 2: greedy choice of ranker features on both tuning sets, cheap families first. select_features.py SCOPE CHUNKER [pool,...]"""
import sys
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context

from fit import CHUNK, Data, J, baseline, cv, show, summary
from lab import load

FREE = ("bm_doc bm_dens bm_dens8 d_cov bm_max bm_sum3 bm_rrf bm_top bm_decay bm_abs bm_abs3 bm_file bm_path cov_chunk cov_top cov_file extra_parts name_cov name_frac d_best lit lang phrase ex_func ex_type ex_any ex_value ex_nocase "
        "depth n_lines is_test is_reexport is_example is_compat is_dts is_gen is_docs is_config is_data bm_sum3*sym bm_sum3*prose extra_parts*prose is_docs*prose ex_any*sym bm_max*prose").split()
FAMILIES = {"file vectors": ["de_file", "de_path"], "MaxSim": ["ms_max"], "Shimmer": ["sh_max", "sh_sum3", "sh_rrf"], "dense chunks": ["de_rrf"]}
D = QS = None
GAP = 3.0


def one(feats):
    return feats, J(summary(cv(D, QS, feats, gap=GAP, cw=CHUNK)))


def greedy(ex, have, pool, stop=0.001):
    best = one(have)[1] if have else 0.0
    while True:
        res = sorted(ex.map(one, [[*have, f] for f in pool if f not in have]), key=lambda x: -x[1])
        if not res or res[0][1] < best + stop:
            break
        have, best = res[0]
        print(f"  + {have[-1]:<16} J={best:.4f}   next: " + " ".join(f"{f[-1]} {j:.4f}" for f, j in res[1:5]), flush=True)
        for f in list(have[:-1]):  # drop what the new one made useless
            less = [x for x in have if x != f]
            j = one(less)[1]
            if j >= best - 0.0002:
                have, best = less, j
                print(f"  - {f:<16} J={best:.4f}", flush=True)
    return have, best


if __name__ == "__main__":
    scope, chunker, pool = sys.argv[1], sys.argv[2], tuple((sys.argv[3] if len(sys.argv) > 3 else "bm,def").split(","))
    D = Data(load(f"se-{scope}-{chunker}"), load(f"t3-{scope}-{chunker}"), pool=pool)
    QS, B = D.queries("dev"), baseline("all")
    with ProcessPoolExecutor(7, get_context("fork")) as ex:
        print("free features")
        have, _ = greedy(ex, ["bm_max"], FREE)
        show("free", cv(D, QS, have, gap=GAP), B)
        print(" ".join(have))
        for name, fam in FAMILIES.items():
            print("with", name)
            h, _ = greedy(ex, have, fam)
            show(f"free + {name}", cv(D, QS, h, gap=GAP), B)
        print("with all families")
        h, _ = greedy(ex, have, sum(FAMILIES.values(), []) + FREE)
        show("everything", cv(D, QS, h, gap=GAP), B)
        print(" ".join(h))
