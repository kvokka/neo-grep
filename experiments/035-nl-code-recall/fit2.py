"""All signals with the inherited score and the neighbours in the directory, weights fitted on the probes and the labelled dev queries, held-out repositories."""
from anchors import *  # noqa: F403
from fitfile import fit


def directory(o, names):
    """Per file: the mean of the 3 best files of its directory without itself."""
    best = best_of(o, o["s"]["bm"]) / 10
    by = defaultdict(list)
    for j, f in enumerate(o["files"]):
        by[names[f]].append(j)
    out = np.zeros(len(best))
    for js in by.values():
        order = sorted(js, key=lambda j: -best[j])
        for j in js:
            others = [best[k] for k in order[:4] if k != j][:3]
            out[j] = sum(others) / 3
    return out


if __name__ == "__main__":
    D, P = load("dump"), load("probe")
    Q = D + P
    attach(Q)
    nd, base = len(D), evaluate(Q)
    both = lambda name, new: show(name, [(D, new[:nd], base[:nd]), (P, new[nd:], base[nd:])])  # noqa: E731
    size = defaultdict(int)
    for o in Q:
        size[o["repo"], o["class"] == "probe"] += 1
    repos = sorted({o["repo"].removeprefix("whole-") for o in Q})
    of = np.array([hash((o["i"], 7)) % 6 if o["repo"] == "t3code" else repos.index(o["repo"].removeprefix("whole-")) % 6 for o in Q])
    tables = []
    for o in Q:
        files, x = features(o)
        v = np.maximum(best_of(o, 0.85 * o["a"]["few"]) - best_of(o, o["s"]["bm"]), 0) / 10
        d = directory(o, {f: m[0].rpartition("/")[0] for f, m in o["meta"].items()} if "dirs" not in o else o["dirs"])
        tables.append((files, np.column_stack([x, v[files], d[files]]), np.isin(o["files"][files], o["targets"][0]).astype(float)))
    columns = [*NAMES, *MORE, "inherit", "dir"]
    start = np.concatenate([WEIGHTS, np.zeros(len(columns) - 13)])
    for name, keep in (("weights of 031 + inherit, dir", ["inherit", "dir"]), ("inherit", ["inherit"]), ("dir", ["dir"]), ("dense, inherit", [*MORE, "inherit"]), ("refit all", columns)):
        on = np.array([c in keep for c in columns])
        new, lessons = np.zeros_like(base), []
        for f in range(6):
            data = [(x[:, on], y, (3 if o["repo"] == "t3code" else 1 if o["repo"].startswith("whole") else 0.25) / size[o["repo"], o["class"] == "probe"], x[:, ~on] @ start[~on]) for (_, x, y), o, g in zip(tables, Q, of) if g != f and y.sum()]
            # The rest of the recipe is one more column with the weight 1, which stays.
            w = fit([(np.column_stack([a, b]), y, c) for a, y, c, b in data], np.append(start[on], 1.0), l2=0.02)
            lessons.append(w)
            for j in np.flatnonzero(of == f):
                files, x, _ = tables[j]
                o = Q[j]
                s = np.maximum(o["s"]["bm"], 0.85 * o["a"]["few"]) if "inherit" in keep else o["s"]["bm"]
                new[j] = scores(o, ranked(o, files, np.column_stack([x[:, on], x[:, ~on] @ start[~on]]) @ w, lambda _: s))  # noqa: B023
        both(name, new)
        print("    ", " ".join(f"{n} {v:.2f}" for n, v in zip([*np.array(columns)[on], "rest"], np.mean(lessons, 0))), flush=True)
