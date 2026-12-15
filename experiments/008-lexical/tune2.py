"""Coordinate ascent on both dev sets. Objective: semble dev raw + 2 * reranked + t3-dev file raw + span raw (all NDCG@10)."""
from recipe import SEMBLE_ONLY as RECIPE
from t3lab import *  # noqa: F403

GRID = {"k1": (0.2, 0.3, 0.45, 0.6, 0.9), "len": (80, 0), "b_code": (0.25, 0.5, 0.75), "file_w": (0, 0.1, 0.2, 0.35), "file_k1": (2, 5, 10), "path_w": (0.25, 0.4, 0.55, 0.75, 1), "path_k1": (1, 2, 4, 8),
        "q_exact": (0, 0.02, 0.05, 0.1), "q_adj": (0, 0.06, 0.12, 0.25), "q_cpart": (0.1, 0.25, 0.5, 1), "w_name": (2, 3, 4, 6), "w_comment": (1, 1.5, 2), "w_stem": (1, 2, 3), "w_dirs": (0, 0.5, 1),
        "b_stem": (0.5, 0.75, 1), "b_name": (0, 0.25, 0.5, 0.75), "idf": (0.5, 0.75, 1, 1.25), "prior": (0, 0.5), "stop": (False, True, 2)}
get = lambda v, k: v[k[0]][k[2:]] if k[:2] in ("w_", "b_") else v[k]  # noqa: E731
T = None


def t3one(a):
    return a[0], T.both(a[1])


def scores(V):
    """{name: (J, [semble raw, rerank, t3 file, t3 span])} on the two dev sets"""
    with get_context("fork").Pool(2) as p:
        t3 = dict(p.imap_unordered(t3one, V.items(), chunksize=1))
    se = run(V, SPLITS["dev"], 4)
    out = {}
    for v in V:
        m, e = means(se[v], SPLITS["dev"]), t3[v][T3DEV].mean(0)
        out[v] = (m[0] + 2 * m[3] + e[0] + e[2], np.round([m[0], m[3], e[0], e[2]], 4).tolist())
    return out


if __name__ == "__main__":
    T = T3()
    print("shimmer", scores({"s": SHIM})["s"], flush=True)
    T.bm25f(RECIPE)  # fills the cache before the forks
    cur = opt(RECIPE, len=80, b_code=0.5, b_name=0.5, b_comment=0.5, k1=0.3, file_w=0.1, path_w=0.5)
    best, row = scores({"c": cur})["c"]
    print("start", round(best, 4), row, flush=True)
    for rnd in range(int(sys.argv[1])):
        res = scores({(k, x): opt(cur, **{k: x}) for k, xs in GRID.items() for x in xs if x != get(cur, k)})
        gain = sorted(((r[0] - best, c) for c, r in res.items()), key=lambda t: -t[0])
        print(rnd, [(*c, round(float(g), 4), *res[c][1]) for g, c in gain[:10]], flush=True)
        moves, used = [], set()
        for g, (k, x) in gain:
            if g > 0.001 and k not in used:
                used.add(k), moves.append((k, x))
        tries = {n: opt(cur, **dict(moves[:n])) for n in (1, 2, 3, 4, 6, 9) if n <= len(moves)}
        res = scores(tries) if tries else {}
        n = max(res, key=lambda n: res[n][0], default=None)
        if n is None or res[n][0] < best + 0.002:
            break
        cur, (best, row) = tries[n], res[n]
        print("  took", moves[:n], round(best, 4), row, flush=True)
        (CACHE / "tune2.json").write_text(json.dumps(cur))
    print(cur)
