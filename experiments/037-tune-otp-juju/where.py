"""Rank of the best grade-2 file in every signal, for the natural-language classes of juju, otp and t3code dev. $P/where.py"""
from last import *  # noqa: F403

NL = ("nl-code", "docs", "cross-lang-misc", "config-error")


def signals(r, i):
    s = r.scores[i]
    shim, d = r.shimmer(i), r.direction(i)
    cv = r.chunk_vectors @ d
    fv = r.vectors @ d
    q = r.queries[i]
    return {"bm25f": r.best(s), "density": r.features[i][:, F["dens"]], "shimmer": r.best(shim), "chunk vec": r.best(cv), "file vec": fv,
            "path vec": r.features[i][:, F["path_vec"]], "def name": r.features[i][:, F["def_name"]]}


def rank_of(v, files):
    return min(int((v > v[f]).sum() + ((v == v[f]).sum() - 1) / 2) + 1 if v[f] > 0 else 10**6 for f in files)


if __name__ == "__main__":
    P = prepared()
    repos, got = {}, defaultdict(lambda: defaultdict(list))
    for r, i, s, c, targets, id in TASKS:
        if s == "semble" or c not in NL:
            continue
        R = repos.setdefault(r, None) or repos.update({r: Repo(r)}) or repos[r]
        files = [R.at[t["path"]] for t in targets if t["grade"] == 2 and t["path"] in R.at]
        row = {k: rank_of(v, files) if files else 10**7 for k, v in signals(R, i).items()}
        cand = P[r, i]["paths"]
        row["ng final"] = next((n for n, h in enumerate(dict.fromkeys(h["path"] for h in results(P[r, i], k=50)), 1) if h in {t["path"] for t in targets if t["grade"] == 2}), 10**6)
        row["best of all"] = min(v for k, v in row.items())
        for k, v in row.items():
            got["new" if s in NEW else s, c][k].append(v)
        if s in NEW and "-v" in sys.argv:
            print(id, row)
    for key, sig in got.items():
        print(key, len(sig["bm25f"]), "not indexed", sum(v == 10**7 for v in sig["bm25f"]))
        for k, v in sig.items():
            v = np.array(v)
            print(f"   {k:12}" + " ".join(f"@{n}: {(v <= n).sum():3}" for n in (1, 5, 10, 20, 64, 128, 256, 1000)))
