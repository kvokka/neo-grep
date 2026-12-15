"""Per query everything a variant can use, for the files that any list has near its top: _cache/035/tab/{dev,probe}/REPO.pkl. `table.py`"""
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor

from lab import *  # noqa: F403
from where import targets

DEPTH = 400  # files of every list


def idf_direction(r, i):
    """The direction of the query with every token weighted by how rare it is among the chunks."""
    ids = r.queries[i]["blink"]
    if not hasattr(r, "_df"):
        r._df = np.asarray((r.text > 0).sum(0)).ravel()
    if not ids:
        return np.zeros(256, np.float32)
    w = np.log(1 + (r.n - r._df[ids] + 0.5) / (r._df[ids] + 0.5)).astype(np.float32)
    return unit((w[:, None] * blink()[ids]).sum(0, keepdims=True))[0]


def go(a):
    name, dump = a
    r, out = Repo(name, dump), []
    whole = unit((r.text + r.head) @ blink())
    with_path = unit(unit((r.text + r.head) @ blink()) + 0.3 * unit(r.path @ blink())[r.file_of])
    todo = [(i, "probe", t) for i, t in enumerate(json.loads((CACHE / ("probeaskwhole" if name.startswith("whole") else "probeask") / f"{name}.json").read_text())["tasks"])] if dump == "probe" else \
           [(i, c, t) for repo, i, c, t in asked() if repo == name]
    for i, c, t in todo:
        q, d, w = r.queries[i], r.direction(i), idf_direction(r, i)
        s = {"bm": r.scores[i].astype(np.float32), "shim": r.shimmer_of(i).astype(np.float32), "dense": r.chunk_vectors @ d, "head": whole @ d, "path": with_path @ d, "idf": whole @ w}
        files = np.unique(np.concatenate([top(r.best(v), DEPTH) for v in s.values()] + [top(r.vectors @ d, DEPTH), r.file_of[top(s["bm"], 1000)]])).astype(int)
        chunks = np.concatenate([np.arange(r.first[f], r.first[f + 1]) for f in files]) if len(files) else np.zeros(0, int)
        out.append({"i": i, "class": c, "task": t, "q": {k: q[k] for k in ("query", "gate", "said", "wanted")}, "files": files, "chunks": chunks,
                    "place": np.searchsorted(files, r.file_of[chunks]), "x": r.features[i][files].astype(float), "s": {k: v[chunks] for k, v in s.items()},
                    "targets": targets(r, t), "words": q["query"].split()})
    keep = {f for o in out for f in o["files"]}
    meta = {f: (r.paths[f], [(int(a), int(b), None) for a, b in r.places[r.first[f] : r.first[f + 1], 2:]], r.files[f][4]) for f in keep}
    (CACHE / "tab" / dump).mkdir(parents=True, exist_ok=True)
    pickle.dump({"name": name, "meta": meta, "queries": out, "n": r.n, "first": r.first}, (CACHE / "tab" / dump / f"{name}.pkl").open("wb"), -1)
    return name, len(out)


if __name__ == "__main__":
    only = sys.argv[1:]
    jobs = [(p.name, d) for d in ("dump", "probe") for p in (CACHE / d).iterdir() if d == "probe" or not p.name.startswith("whole")]
    with ProcessPoolExecutor(3) as pool:
        for x in pool.map(go, sorted([j for j in jobs if not only or any(j[0].startswith(o) for o in only)], key=lambda x: x[0] != "t3code")):
            print(*x, flush=True)
