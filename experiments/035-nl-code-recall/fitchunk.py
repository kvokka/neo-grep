"""Which chunk of the right file: fit on the probes (leave repositories out), softmax over the chunks of the target file."""
from prose import *  # noqa: F403


def chunk_table(queries, names, pool=(("head", 64),)):
    rows = []
    for o in queries:
        hit = np.isin(o["chunks"], o["targets"][1])
        for f in np.unique(o["place"][hit]):
            a = o["starts"][f]
            m = slice(a, a + o["n"][f])
            if 1 < o["n"][f] and not hit[m].all():
                bm = max(o["s"]["bm"][m].max(), 1e-9)
                cols = [o["s"]["bm"][m] / bm, o["s"]["shim"][m] / max(o["s"]["shim"][m].max(), 1e-9)] + [o["s"][n][m] for n in ("dense", "head", "path", "idf")]
                z = dict(zip(NEW, cols))
                rows.append((o["repo"], np.column_stack([z[n] for n in names]), hit[m]))
    return rows


def fit(rows, l2=1e-3, steps=400, lr=0.05):
    w = np.ones(rows[0][1].shape[1])
    m = v = np.zeros_like(w)
    count = {r: sum(x[0] == r for x in rows) for r in {x[0] for x in rows}}
    X = np.concatenate([x for _, x, _ in rows])
    seg = np.repeat(np.arange(len(rows)), [len(x) for _, x, _ in rows])
    y = np.concatenate([h for *_, h in rows])
    weight = np.array([1 / np.sqrt(count[r]) for r, *_ in rows])
    weight /= weight.sum()
    start = np.concatenate([[0], np.cumsum([len(x) for _, x, _ in rows])])[:-1]
    for t in range(1, steps + 1):
        s = X @ w
        s -= np.maximum.reduceat(s, start)[seg]
        e = np.exp(s)
        p = e / np.add.reduceat(e, start)[seg]
        h = np.where(y, e, 0)
        g = h / np.add.reduceat(h, start)[seg]
        grad = X.T @ ((p - g) * weight[seg]) + l2 * w
        m, v = 0.9 * m + 0.1 * grad, 0.999 * v + 0.001 * grad**2
        w = w - lr * 5 * (m / (1 - 0.9**t)) / (np.sqrt(v / (1 - 0.999**t)) + 1e-9)
    return w


def accuracy(rows, w):
    return np.array([h[np.argmax(x @ w)] for _, x, h in rows])


if __name__ == "__main__":
    P, D = load("probe"), load("dump")
    folds = sorted({o["repo"] for o in P})
    fold = {r: i % 6 for i, r in enumerate(folds)}
    for names in (("bm",), ("shim",), ("head",), ("bm", "shim"), ("bm", "head"), ("bm", "dense"), ("bm", "idf"), ("bm", "shim", "head"), ("bm", "shim", "dense"), ("bm", "shim", "dense", "head", "path", "idf")):
        rows, lab = chunk_table(P, names), chunk_table(D, names)
        got = np.zeros(len(rows))
        for k in range(6):
            w = fit([x for x in rows if fold[x[0]] != k])
            m = np.array([fold[x[0]] == k for x in rows])
            got[m] = accuracy([x for x in rows if fold[x[0]] == k], w)
        t3c = np.array([x[0] == "t3code" for x in rows])
        w = fit(rows)
        t3l = [x for x in lab if x[0] == "t3code"]
        print(f"{'+'.join(names):34} first chunk right: t3 probes {got[t3c].mean():.3f}, semble probes {got[~t3c].mean():.3f}, t3 dev labels ({len(t3l)}) {accuracy(t3l, w).mean():.3f}", np.round(w, 2), flush=True)
