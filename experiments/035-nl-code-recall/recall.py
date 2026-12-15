"""Recall of the target file and chunk in every list, on the probes: share of queries with the target among the first k. `recall.py`"""
import json
from concurrent.futures import ProcessPoolExecutor

from lab import *  # noqa: F403
from where import rank_in, targets

KS = (10, 64, 128, 256, 1000)
bucket = lambda o: "0-.25" if o <= 0.25 else ".25-.5" if o <= 0.5 else ".5-1"  # noqa: E731


def lists(r, i):
    q = r.direction(i)
    if not hasattr(r, "_head"):
        r._head = unit((r.text + r.head) @ blink())
    return {"bm25f": r.scores[i].astype(float), "shimmer": r.shimmer_of(i), "dense chunk": r.chunk_vectors @ q, "dense+head": r._head @ q, "file vec": (r.vectors @ q)[r.file_of]}


def go(name):
    r, out = Repo(name, "probe"), []
    tasks = json.loads((CACHE / ("probeaskwhole" if name.startswith("whole") else "probeask") / f"{name}.json").read_text())["tasks"]
    for i, t in enumerate(tasks):
        files, chunks = targets(r, t)
        s = lists(r, i)
        ranks = {n: (rank_in(v, chunks) or 10**9, rank_in(r.best(v), files) or 10**9) for n, v in s.items()}
        hits = run(r, i)
        ranks["ng"] = tuple(next((n for n, h in enumerate(hits, 1) if bench._covers(h, x)), 10**9) for x in (t["targets"][0], {"path": t["targets"][0]["path"]}))
        out.append((name, bucket(t["overlap"]), ranks))
    return out


if __name__ == "__main__":
    names = sorted(p.stem for d in ("probeask", "probeaskwhole") for p in (CACHE / d).glob("*.json"))
    with ProcessPoolExecutor(3) as pool:
        rows = [x for xs in pool.map(go, names) for x in xs]
    kind = lambda name: "t3code" if name == "t3code" else "large" if name.startswith("whole") else "small"  # noqa: E731
    for where in ("t3code", "large", "small"):
        for b in ("0-.25", ".25-.5", ".5-1"):
            x = [z[2] for z in rows if z[1] == b and kind(z[0]) == where]
            print(f"\n{where}, overlap {b}, {len(x)} probes: file@" + "/".join(map(str, KS)) + " | chunk@ the same")
            for n in x[0]:
                print(f"{n:12}", " ".join(f"{np.mean([z[n][1] <= k for z in x]):.2f}" for k in KS), "|", " ".join(f"{np.mean([z[n][0] <= k for z in x]):.2f}" for k in KS))
            for a, k1, k2 in (("shimmer", 128, 64), ("dense chunk", 128, 64), ("dense+head", 128, 64), ("shimmer", 64, 64), ("bm25f", 256, 64)):
                base = np.mean([z["bm25f"][1] <= 64 for z in x])
                print(f"  files: bm25f@64 {base:.3f}, with {a}@{k2}: {np.mean([min(z['bm25f'][1], z[a][1]) <= 64 for z in x]):.3f}, with @{k1}: {np.mean([z['bm25f'][1] <= 64 or z[a][1] <= k1 for z in x]):.3f}")
