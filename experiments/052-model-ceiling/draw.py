"""The chunks that the slow models encode, as the README declares them: _cache/052/sample/TREE.npy and TREE.json (per query its pool and strata)."""
import json

import numpy as np
from lab import CACHE, TREES, Tree

EACH, UNIFORM, STRATA = 16, 800, ((16, 256, 24), (256, 4096, 24))


def signals(t, whole=False):
    """whole: also of the models whose whole trees came later. name -> scores per query and chunk, higher is better, for the four that know the whole tree."""
    n = len(t.file)
    static, edge = np.load(CACHE / f"static/{t.name}.npz"), np.load(CACHE / f"scores/edge-{t.name}.npz")
    assert (edge["chunks"] == np.arange(n)).all()
    ng = np.full((len(t.queries), n), -np.inf, np.float32)
    for i, q in enumerate(json.loads((t.dir / "queries.json").read_text())):
        for place, (_, file, chunk) in enumerate(q["ranked"]):
            ng[i, t.first[file] + chunk] = -place
    bm = np.memmap(t.dir / "bm25f.f32", np.float32, "r").reshape(len(t.queries), n)
    more = {n: np.load(p)["scores"] for n in ("edge-f32", "lateon", "denserepr") if (p := CACHE / f"scores/{n}-whole-{t.name}.npz").exists()} if whole else {}
    return {"ng": ng, "bm25f": bm, "static": static["mean"], "maxsim": static["maxsim"], "edge": edge["scores"], **{f"{n}-whole": v for n, v in more.items()}}


def best(scores, k):
    k = min(k, len(scores) - 1)
    at = np.argpartition(-scores, k)[:k]
    at = at[np.argsort(-scores[at], kind="stable")]
    return at[np.isfinite(scores[at])]


if __name__ == "__main__":
    (CACHE / "sample").mkdir(exist_ok=True)
    total = 0
    for tree in TREES:
        t, random = Tree(tree), np.random.default_rng(52)
        s = signals(t)
        uniform = random.choice(len(t.file), UNIFORM, replace=False)
        every, out = [uniform], {"uniform": uniform.tolist(), "queries": {}}
        for i, q in enumerate(t.queries):
            targets, files = t.targets(q)
            if q["class"] == "nl-ident":
                every.append(targets)
            if q["class"] != "nl-code":
                continue
            pool = np.unique(np.concatenate([best(s[n][i], EACH) for n in ("ng", "bm25f", "static", "edge")]))
            order, strata = best(s["edge"][i], 4096), []
            for a, b, take in STRATA:
                rest = np.setdiff1d(order[a:b], pool)
                strata.append({"of": len(rest), "chunks": sorted(random.choice(rest, take, replace=False).tolist())})
            near = [t.first[f] + best(s["edge"][i][t.first[f] : t.first[f + 1]], 8) if t.first[f + 1] - t.first[f] > 8 else np.arange(t.first[f], t.first[f + 1]) for f in files]
            every += [pool, t.targets(q, 1)[0], *near, *[x["chunks"] for x in strata]]
            out["queries"][q["id"]] = {"pool": pool.tolist(), "strata": strata}
        every = np.unique(np.concatenate([np.asarray(x, np.int64) for x in every]))
        np.save(CACHE / f"sample/{tree}.npy", every)
        (CACHE / f"sample/{tree}.json").write_text(json.dumps(out))
        total += len(every)
        print(tree, len(every), "pool", np.mean([len(x["pool"]) for x in out["queries"].values()]).round(1))
    print(total)
