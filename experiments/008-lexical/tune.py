"""Coordinate ascent on dev. Objective: raw ndcg@10 + 2 * reranked ndcg@10. Usage: tune.py START_JSON_OUT NAME [rounds]"""
from lab import *  # noqa: F403

GRID = {"k1": (1.2, 1.5, 2, 3, 4), "b_all": (0.4, 0.5, 0.6, 0.75, 0.9), "idf": (0.5, 0.75, 1), "stop": (False, True),
        "w_stem": (1, 2, 3, 4), "w_dirs": (0, 0.5, 1, 2), "w_name": (2, 3, 4, 6), "w_sig": (0, 0.25, 0.5, 1), "w_comment": (0.5, 0.75, 1, 1.5),
        "w_string": (0.25, 0.5, 1), "w_scope": (0, 0.5, 1), "b_stem": (0.5, 0.75, 1), "b_dirs": (0, 0.5, 1),
        "b_name": (0.3, 0.5, 0.75, 1), "b_comment": (0, 0.3, 0.5, 0.75), "q_adj": (0, 0.25, 0.5), "q_join": (0.5, 1, 2),
        "q_whole": (0.5, 1, 2), "q_cpart": (0.5, 1), "q_exact": (0, 0.05, 0.1, 0.2), "idf_on": ("chunk", "file"),
        "file_w": (0.25, 0.5, 0.75, 1), "file_k1": (1, 2, 4), "file_b": (0, 0.3), "path_w": (0.8, 1.2, 1.6), "path_k1": (2, 4, 6), "prior": (0, 0.5)}


def get(v, k):
    return v[k[0]].get(k[2:], v["b"]["*"] if k[0] == "b" else 0) if k[:2] in ("w_", "b_") and k != "b_all" else v["b"]["*"] if k == "b_all" else v[k]


def score(r, repos):
    m = means(r, repos)
    return m[0] + 2 * m[3]


def ascend(cur, grid, log, rounds=6, repos=SPLITS["dev"], jobs=4, eps=0.0008):
    best = score(run({"c": cur}, repos, jobs)["c"], repos)
    print("start", round(best, 4), file=log, flush=True)
    for rnd in range(rounds):
        V = {(k, x): opt(cur, **{k: x}) for k, xs in grid.items() for x in xs if x != get(cur, k)}
        res = run(V, repos, jobs)
        gain = sorted(((score(res[c], repos) - best, c) for c in V), key=lambda t: -t[0])
        print(rnd, [(c, round(g, 4)) for g, c in gain[:12]], file=log, flush=True)
        # try the best move alone, and the best 2, 3, 5 moves on different options together
        moves, used = [], set()
        for g, (k, x) in gain:
            if g > eps / 2 and k not in used:
                used.add(k), moves.append((k, x))
        tries = {n: opt(cur, **dict(moves[:n])) for n in (1, 2, 3, 5, 8) if n <= len(moves)}
        if not tries:
            break
        res = run(tries, repos, jobs)
        n = max(tries, key=lambda n: score(res[n], repos))
        new = score(res[n], repos)
        if new < best + eps:
            break
        cur, best = tries[n], new
        print("  took", moves[:n], round(best, 4), np.round(means(res[n], repos), 4).tolist(), file=log, flush=True)
    return cur, best


if __name__ == "__main__":
    # reached by two earlier ascents from textbook BM25F values (grids with wider ranges, no q_exact)
    start = opt(BM25F, stem="porter", kinds="pjwx", k1=2, idf=0.75, q_adj=0.25, q_exact=0.1, path_w=1.2, path_k1=4, w_stem=2, w_name=4, w_sig=0.5,
                b_comment=0.3, b_name=0.75, b_stem=1, b_dirs=0.5, oov=1.0, file_w=0.5, file_b=0)
    cur, best = ascend(start, GRID, sys.stdout, rounds=3)
    (HERE / "tuned-bm25f.json").write_text(json.dumps(cur, indent=1) + "\n")
    print(cur)
