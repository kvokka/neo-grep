"""Stage 3b: linear ranker over files (listwise softmax loss, L2), then files -> chunks.

`mise x -- uv run ../007-ranking/fit.py` : group ablations, dev only, scored by repo-grouped cross-validation.
"""
import os
import pickle
import sys

os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")

from scipy.optimize import minimize

from lab import CACHE, SEMBLE, SPLITS, TASKS, bootstrap, fuse, hits, load, np, repo_mean, score_query

with open(CACHE / "features.pkl", "rb") as fh:
    _F = pickle.load(fh)
NAMES, FEATS = _F["names"], _F["repos"]
SKEL = "de_file de_path de_names de_head sp_skel sp_head".split()


def _add_skeleton(sk):
    """Append skeleton scores, scaled per query over the candidates: dense min-max, sparse by the maximum."""
    for r, qs in FEATS.items():
        for qi, q in enumerate(qs):
            new = []
            for n in SKEL:
                v = sk[r][n][qi][q["files"]].astype(np.float32)
                lo = v.min() if n.startswith("de") else 0.0
                new.append((v - lo) / max(v.max() - lo, 1e-6))
            q["X"] = np.hstack([q["X"], np.stack(new, 1)])


with open(CACHE / "skeleton.pkl", "rb") as fh:
    _add_skeleton(pickle.load(fh))
NAMES = NAMES + SKEL
DEV, TEST = SPLITS["dev"], SPLITS["test"]

GROUPS = {
    "retrieval": "sp_max de_max sp_rrf de_rrf sp_top de_top sp_sum3 de_sum3 coher",
    "name": "name_cov name_cov_pre name_frac name_full name_seq name_first extra_parts",
    "path2": "p_cov p_pre p_frac p_f1 p_best p_full p_miss",
    "dirs2": "pd1_cov pd_cov p_all",
    "defs2": "d_best d_cov cap_rare",
    "dirs": "dir1_cov dirs_cov",
    "defs": "def_type def_func def_cov def_mass sig_cov gram_def cap_def cap_name",
    "exact": "ex_type ex_func ex_value ex_nocase ex_size ex_name ident_use",
    "body": "bm_body bm_com cov_file cov_chunk pair_chunk",
    "priors": "is_test is_test_asked is_reexport is_compat is_example is_dts is_gen is_barrel",
    "shape": "depth log_lines n_parts",
    "graph": "indeg neigh",
    "skeleton": " ".join(SKEL),
}
GROUPS = {k: v.split() for k, v in GROUPS.items()}


def design(q, cols, inter=()):
    X = q["X"][:, cols]
    if len(inter):
        X = np.hstack([X, q["X"][:, inter] * q["symbol"]])
    return X


def train(repos, cols, inter=(), l2=1.0):
    Xs, sizes, ys, ws = [], [], [], []
    for r in repos:
        n = len(FEATS[r])
        for q in FEATS[r]:
            y = np.array([bool(x) for x in q["rel"]], float)
            if not y.any() or y.all():
                continue
            Xs.append(design(q, cols, inter)); sizes.append(len(y)); ys.append(y / y.sum()); ws.append(20 / n)
    X, y = np.vstack(Xs).astype(float), np.concatenate(ys)
    start = np.concatenate([[0], np.cumsum(sizes)[:-1]])
    qid, w = np.repeat(np.arange(len(sizes)), sizes), np.array(ws)

    def loss(b):
        s = X @ b
        m = np.maximum.reduceat(s, start)
        e = np.exp(s - m[qid])
        z = np.add.reduceat(e, start)
        ll = s - m[qid] - np.log(z)[qid]
        return -(w[qid] * y * ll).sum() + l2 * (b @ b) / 2, X.T @ (w[qid] * (e / z[qid] - y)) + l2 * b

    return minimize(loss, np.zeros(X.shape[1]), jac=True, method="L-BFGS-B", options={"maxiter": 500}).x


_cache = {}
DEF_CHUNK, NAME_CHUNK = 1.0, 0.0


def chunk_table(repo, qi):
    """Chunks of each candidate file, best first:
    fused RRF / best fused RRF + DEF_CHUNK if an exact definition starts in it + NAME_CHUNK * best d_best of its definitions."""
    if (repo, qi) not in _cache:
        d, q = load(repo), FEATS[repo][qi]
        f = fuse(d, qi, SEMBLE | {"pool": 128})
        top, paths, rows = max(f.values()), list(d["files"]), []
        for fi in q["files"]:
            exact = [x[0] for x in q["exact"].get(fi, ()) if x[3] and x[2] in ("func", "type")]
            val = {}
            for j in by_file(d)[paths[fi]]:
                c = d["chunks"][j]
                inside = lambda a: c.start_line <= a <= c.end_line  # noqa: B023, E731
                val[j] = f.get(j, 0) / top + DEF_CHUNK * any(map(inside, exact)) + NAME_CHUNK * max((v for v, a in q["dspans"][fi] if inside(a)), default=0)
            cs = sorted(val, key=lambda j: -val[j])[:10]
            rows.append((cs, [(val[j], hits(d, [j])[0]) for j in cs]))
        _cache[repo, qi] = rows
    return _cache[repo, qi]


def by_file(d):
    if "by_file" not in d:
        d["by_file"] = {}
        for j, c in enumerate(d["chunks"]):
            d["by_file"].setdefault(c.file_path, []).append(j)
    return d["by_file"]


DISC = 1 / np.log2(np.arange(2, 12))
_cover = {}


def cover(repo, qi):
    """[file, n-th chunk of it, target] -> covered; plus which (file, n) exist."""
    if (repo, qi) not in _cover:
        t, tab = TASKS[repo][qi]["targets"], chunk_table(repo, qi)
        c = np.zeros((len(tab), 10, len(t)), bool)
        ok = np.zeros((len(tab), 10), bool)
        for i, (_, rows) in enumerate(tab):
            for n, (_, h) in enumerate(rows):
                ok[i, n] = True
                c[i, n] = [score_query([h], [g], 1)[2] > 0 for g in t]
        _cover[repo, qi] = c, ok
    return _cover[repo, qi]


def measure(repo, qi, s, gap=10.0):
    """(ndcg, recall, mrr, top1) of the top 10 chunks. The n-th chunk of a file pays gap * n."""
    c, ok = cover(repo, qi)
    top = np.argsort(-s, kind="stable")[:10]
    val = np.where(ok[top], s[top][:, None] - gap * np.arange(10), -np.inf).ravel()
    order = np.argsort(-val, kind="stable")[:10]
    got = c[top].reshape(-1, c.shape[2])[order[np.isfinite(val[order])]]
    first = [int(np.argmax(got[:, j])) for j in range(got.shape[1]) if got[:, j].any()]
    n = c.shape[2]
    return (float(DISC[list(set(first))].sum() / DISC[: min(10, n)].sum()), len(first) / n, 1 / (1 + min(first)) if first else 0.0,
            float(bool(first) and min(first) == 0))


def evaluate(scorer, repos, gap=10.0):
    return [(r, qi, *measure(r, qi, scorer(q), gap)) for r in repos for qi, q in enumerate(FEATS[r])]


def baseline(repos):
    """semble's own top 10."""
    rows = []
    for r in repos:
        d = load(r)
        for qi, t in enumerate(TASKS[r]):
            h = [{"path": a, "start_line": b, "end_line": c} for a, b, c in d["semble"][qi]]
            rows.append((r, qi, *score_query(h, t["targets"]), float(score_query(h[:1], t["targets"], 1)[2] > 0)))
    return rows


def cols_of(groups):
    return [NAMES.index(n) for g in groups for n in GROUPS.get(g, [g])]


FOLDS = [DEV[i::8] for i in range(8)]


def cv(cols, inter=(), l2=1.0, gap=10.0):
    rows = []
    for f in FOLDS:
        b = train([r for r in DEV if r not in f], cols, inter, l2)
        rows += evaluate(lambda q, b=b: design(q, cols, inter) @ b, f, gap)
    order = {r: i for i, r in enumerate(DEV)}
    return sorted(rows, key=lambda x: (order[x[0]], x[1]))


def show(name, rows, base):
    d, lo, hi = bootstrap(rows, base, 2000)
    print(f"{name:<34} ndcg={repo_mean(rows):.4f} top1={repo_mean(rows, 5):.3f} recall={repo_mean(rows, 3):.3f}  diff={d:+.4f} [{lo:+.4f}, {hi:+.4f}]", flush=True)


if __name__ == "__main__":
    base = baseline(DEV)
    show("semble", base, base)
    every = list(GROUPS)
    if sys.argv[1:] == ["l2"]:
        for l2 in (0.1, 0.3, 1, 3, 10):
            show(f"all features, l2={l2}", cv(cols_of(every), l2=l2), base)
        show("all + symbol interactions", cv(cols_of(every), cols_of(["retrieval", "exact", "name"]), 3), base)
        for gap in (1, 3, 100):
            show(f"all, gap={gap}", cv(cols_of(every), gap=gap), base)
        sys.exit()
    if sys.argv[1:] == ["single"]:  # each feature added alone to the two retrieval scores
        seed = ["sp_sum3", "sp_rrf", "de_rrf", "de_max"]
        show("seed: " + " ".join(seed), cv(cols_of(seed)), base)
        rows = sorted(((repo_mean(r), n, r) for n in NAMES if n not in seed for r in [cv(cols_of([*seed, n]))]), key=lambda t: -t[0])
        for _, n, r in rows:
            show(f"seed + {n}", r, base)
        sys.exit()
    full = cv(cols_of(every))
    show("all", full, base)
    show("retrieval only", cv(cols_of(["retrieval"])), base)
    for g in every[1:]:
        show(f"retrieval + {g}", cv(cols_of(["retrieval", g])), base)
    for g in every:
        show(f"all - {g}", cv(cols_of([x for x in every if x != g])), base)
