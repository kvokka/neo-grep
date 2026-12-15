"""Which signal has a target file of grade 2 among its first k, on the five large sets, over all files and (docs) over documentation alone. $P/signals.py"""
from last043 import *  # noqa: F403

if __name__ == "__main__":
    rows, kinds = defaultdict(list), defaultdict(int)
    for name in LARGE:
        r = Repo(name)
        prose = np.array([bool(PROSE.search(p)) for p in r.paths])
        V, shim = stored(r), {}
        C = l35.unit(r.text @ l35.blink() + r.head @ l35.blink())
        print(name, "files", len(r.paths), "documentation", prose.sum(), "chunks", r.n, "of documentation", prose[r.file_of].sum(), flush=True)
        for rr, i, s, c, targets, _ in TASKS:
            if rr != name or c not in ("docs", "nl-code", "cross-lang-misc", "config-error"):
                continue
            d, best = r.direction(i), [r.at[t["path"]] for t in targets if t["grade"] == 2 and t["path"] in r.at]
            if not best:
                continue
            of = {"BM25F": r.best(r.scores[i]), "Shimmer": r.best(r.shimmer(i)), "vector per chunk": r.best(C @ d + 1), "vector per file": V @ d + 1}
            if c == "docs":
                kinds["prose" if prose[best].any() else "code"] += 1
            for n, v in of.items():
                rank = lambda v: min(int((v > v[b]).sum()) + 1 for b in best)  # noqa: E731
                rows[c, n].append(rank(v))
                if c == "docs" and prose[best].any():
                    best_ = [b for b in best if prose[b]]
                    rows["docs, target is documentation", n].append(min(int((v > v[b]).sum()) + 1 for b in best_))
                    rows["the same, among documentation", n].append(min(int((v[prose] > v[b]).sum()) + 1 for b in best_))
    print(dict(kinds), "\n| class | signal | " + " | ".join(f"@{k}" for k in (1, 5, 10, 32, 64, 128, 256)) + " | of |\n" + "| --- " * 10 + "|")
    for (c, n), v in rows.items():
        print(f"| {c} | {n} | " + " | ".join(str(sum(x <= k for x in v)) for k in (1, 5, 10, 32, 64, 128, 256)) + f" | {len(v)} |")
