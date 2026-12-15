"""Compact candidates compared on dev (8-fold held-out). mise x -- uv run ../007-ranking/compact.py > ../007-ranking/compact-dev.txt"""
from fit import DEV, NAMES, baseline, cols_of, cv, show, train

base = baseline(DEV)
A = "sp_sum3 sp_rrf extra_parts d_best de_file de_path cov_chunk depth ex_func".split()
PRI = "is_test is_compat is_example is_gen is_reexport is_dts".split()
SETS = {
    "A (selection without neigh)": A,
    "A + ex_type": [*A, "ex_type"],
    "A + ex_type + priors": [*A, "ex_type", *PRI],
    "B = A, p_miss for extra_parts": [x if x != "extra_parts" else "p_miss" for x in A] + ["ex_type", *PRI],
    "B2 = A + p_miss": [*A, "p_miss", "ex_type", *PRI],
    "B2 + p_full": [*A, "p_miss", "p_full", "ex_type", *PRI],
    "B2 + coher": [*A, "p_miss", "coher", "ex_type", *PRI],
    "B2 + coher bm_com": [*A, "p_miss", "coher", "bm_com", "ex_type", *PRI],
    "B2 + coher pair_chunk": [*A, "p_miss", "coher", "pair_chunk", "ex_type", *PRI],
    "B2 + coher name_seq": [*A, "p_miss", "coher", "name_seq", "ex_type", *PRI],
    "B2 + coher d_cov def_mass": [*A, "p_miss", "coher", "d_cov", "def_mass", "ex_type", *PRI],
    "B2 + coher neigh": [*A, "p_miss", "coher", "neigh", "ex_type", *PRI],
    "B2 + coher ident_use ex_size": [*A, "p_miss", "coher", "ident_use", "ex_size", "ex_type", *PRI],
    "B2 + coher - de_path": [x for x in [*A, "p_miss", "coher", "ex_type", *PRI] if x != "de_path"],
    "B2 + coher - de_file": [x for x in [*A, "p_miss", "coher", "ex_type", *PRI] if x != "de_file"],
    "B2 + coher - de_*": [x for x in [*A, "p_miss", "coher", "ex_type", *PRI] if not x.startswith("de_")],
    "B2 + coher + de_max": [*A, "p_miss", "coher", "de_max", "ex_type", *PRI],
    "B2 + coher - depth": [x for x in [*A, "p_miss", "coher", "ex_type", *PRI] if x != "depth"],
}
for n, f in SETS.items():
    show(f"{n} ({len(f)})", cv(cols_of(f)), base)
f = SETS["B2 + coher"]
print({n: round(float(x), 2) for n, x in zip(f, train(DEV, cols_of(f)))})
every = [NAMES.index(n) for n in NAMES]
print("all", {NAMES[c]: round(float(x), 2) for c, x in zip(every, train(DEV, every, l2=3))})
