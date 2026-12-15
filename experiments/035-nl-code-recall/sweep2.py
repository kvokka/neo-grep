"""Links by hand: a file is as good as the best chunk elsewhere that uses a name which only it defines."""
from fitfile import *  # noqa: F403


def run_links(Q, L, gain, pool=0, **kw):
    w, out = np.append(WEIGHTS, 1.0), []
    for o in Q:
        files, x = features(o, **kw)
        e = L[o["repo"], "probe" if o["class"] == "probe" else "dump"][o["i"]]
        if pool:
            more = pick(e[:, 1], pool)
            files = np.unique(np.concatenate([files, more[e[more, 1] > 0]]))
            k = {**kw, "pool": (*kw.get("pool", ()),)}
            x = wide_features(o, files, **k)
        out.append(scores(o, ranked(o, files, np.column_stack([x[:, :13], gain(x, e[files])]) @ w)))
    return np.array(out)


def wide_features(o, files, texts=64, **_):
    """Features of given files, with the texts of the recipe."""
    s, x = o["s"], o["x"][files].copy()
    read = pick(s["bm"], texts)
    shim = np.zeros(len(o["files"]))
    np.maximum.at(shim, o["place"][read], s["shim"][read] / max(s["shim"][read].max(initial=0), 1e-9))
    x[:, F["shimmer"]] = shim[files]
    for f in ("file_vec", "path_vec"):
        x[:, F[f]] = scaled(x[:, F[f]])
    x[:, 8:] *= 0.0 if o["q"]["said"] >= SAID else o["q"]["gate"]
    return x


if __name__ == "__main__":
    D, P, L = load("dump"), load("probe"), links()
    base = {id(q): evaluate(q) for q in (D, P)}
    print({k: int(v.sum()) for q in (D, P) for k, v in groups(q).items()})
    show("031", [(Q, base[id(Q)], base[id(Q)]) for Q in (D, P)])
    bm = F["bm"]
    for pool in (0, 32):
        for what, col in (("use1", 1), ("tests", 0)):
            for share, a in ((0.85, 1.24), (0.85, 2.5), (1.0, 2.5), (1.0, 4.0)):
                g = lambda x, e: a * np.maximum(share * e[:, col] - x[:, bm], 0)  # noqa: B023, E731
                show(f"max(bm, {share} {what}) x {a} pool {pool}", [(Q, run_links(Q, L, g, pool), base[id(Q)]) for Q in (D, P)])
