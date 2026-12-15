"""Where the targets are lost: the rank of the best target chunk and of the best target file in every list. `where.py [class]`"""
import sys

from lab import *  # noqa: F403


def targets(r, t):
    """Files of the targets, and their chunks (all of them for a target without lines)."""
    files, chunks = [], []
    for x in t.get("relevant") or t["targets"]:
        for p in [p for p in r.paths if bench._path_matches(p, x["path"])] if "targets" in t else [x["path"]] * (x["path"] in r.at):
            f = r.at[p]
            files.append(f)
            a, b = r.first[f], r.first[f + 1]
            chunks += [c for c in range(a, b) if x.get("start_line") is None or (r.places[c][2] <= x["end_line"] and r.places[c][3] >= x["start_line"])]
    return sorted(set(files)), sorted(set(chunks))


def rank_in(scores, ids):
    """Of the best of ids, from 1; None if no signal."""
    if not len(ids) or scores[ids].max() <= 0:
        return None
    return int((scores > scores[ids].max()).sum()) + 1


def maxsim(r, i):
    """idf * best cosine of every query token, over the tokens of all chunks."""
    ids = sorted(set(r.queries[i]["blink"]))
    if not ids:
        return np.zeros(r.n)
    e = unit(blink())
    if not hasattr(r, "_binary"):
        r._binary = r.text.copy()
        r._df = np.asarray((r._binary > 0).sum(0)).ravel()
    sims = e[ids] @ e.T
    out = np.zeros(r.n)
    for j, t in enumerate(ids):
        m = r._binary.copy()
        m.data = np.maximum(sims[j][m.indices], 0)
        out += np.log(1 + (r.n - r._df[t] + 0.5) / (r._df[t] + 0.5)) * m.max(1).toarray().ravel()
    return out


def signals(r, i):
    q = r.direction(i)
    return {"bm25f": r.scores[i].astype(float), "shimmer": r.shimmer_of(i), "dense chunk": r.chunk_vectors @ q,
            "dense+head": unit((r.text + r.head) @ blink()) @ q, "file vec": (r.vectors @ q)[r.file_of], "maxsim": maxsim(r, i)}


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "nl-code"
    r = Repo("t3code")
    print("rank of the best target chunk / file")
    table = []
    for repo, i, c, t in asked():
        if repo != "t3code" or c != which:
            continue
        files, chunks = targets(r, t)
        s = signals(r, i)
        row = {n: (rank_in(v, chunks), rank_in(r.best(v), files)) for n, v in s.items()}
        hits = run(r, i)
        row["final"] = (next((n for n, h in enumerate(hits, 1) if any(h["path"] == x["path"] and t3._overlap(h, x) for x in t["relevant"])), None),
                        next((n for n, h in enumerate(hits, 1) if r.at[h["path"]] in files), None))
        table.append(row)
        print(t["id"], " ".join(f"{n} {a}/{b}" + " |" for n, (a, b) in row.items()), t["query"][:60], flush=True)
    for n in table[0]:
        print(f"{n:12}", " ".join(f"@{k}: chunk {sum((x[n][0] or 1e9) <= k for x in table)} file {sum((x[n][1] or 1e9) <= k for x in table)};" for k in (10, 64, 128, 256, 1000)), "of", len(table))
