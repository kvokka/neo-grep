"""Where the targets of grade 2 stand in the whole tree, by every signal: results/retrieval.txt. The three slow models by the estimate of the README, next to the bias of that estimate."""
import json

import numpy as np
from lab import CACHE, TREES, Tree, cell, measure, show
from draw import best, signals

KS = (10, 64, 128, 256)
FULL, SLOW = ("ng", "bm25f", "static", "maxsim", "edge"), ("edge-f32", "denserepr", "lateon", "qwen")


def file_scores(t, s):
    out = np.full(len(t.paths), -np.inf, np.float32)
    np.maximum.at(out, t.file, s)
    return out


def true_ranks(t, s, chunks, files):
    """(rank of the best file, rank of the best chunk)."""
    by_file = file_scores(t, s)
    f, c = by_file[files].max(), s[chunks].max()
    return tuple(1 + int((x > y).sum()) if np.isfinite(y) else 10**9 for x, y in ((by_file, f), (s, c)))


def estimate(t, own, uniform, far, s, chunks, files):
    """The same from the sample. s: chunk -> score of the sampled ones, NaN elsewhere. A chunk of a stratum counts as a file of its own, so files are too low rather than too high."""
    pool, inside = np.array(own["pool"]), np.isin(t.file, files)
    # Of files, the best of the sampled chunks: the target chunks and the 8 best by edge.
    best_file, best_chunk = np.nanmax(np.where(inside, s, np.nan)), np.nanmax(s[chunks])
    ranks = []
    for limit, by_file in ((best_file, True), (best_chunk, False)):
        above = pool[s[pool] > limit]
        n = 1 + (len(set(t.file[above]) - set(files)) if by_file else len(above))
        for stratum in own["strata"]:
            n += stratum["of"] / len(stratum["chunks"]) * (s[stratum["chunks"]] > limit).sum()
        n += far / max(len(uniform), 1) * (s[uniform] > limit).sum()
        ranks.append(n)
    return tuple(ranks)


def control(t, s, uniform, chunks):
    return float((s[uniform] > np.nanmax(s[chunks])).mean())


def alone(t, s, q):
    """NDCG@10 by file and span of a model as the only signal over the whole tree."""
    by_file, files = file_scores(t, s), []
    for f in best(by_file, 40):
        own = np.arange(t.first[f], t.first[f + 1])
        files.append((float(by_file[f]) / 1e3, own[np.argsort(-s[own], kind="stable")].tolist()))
    return measure(show(t, files), q)[:2]


def whole(guess, tree_of):
    """The trees that the models of the sample have also seen whole: true ranks next to the estimate for the same queries."""
    for names in (("edge-f32", "lateon"), ("edge-f32", "denserepr", "lateon")):
        trees = [t for t in TREES if all((CACHE / f"scores/{n}-whole-{t}.npz").exists() for n in names)]
        if not trees:
            continue
        true, ndcg = {}, {}
        for tree in trees:
            t = Tree(tree)
            s = signals(t, whole=True)
            for i, q in enumerate(t.queries):
                if q["class"] != "nl-code":
                    continue
                for n in ("static", "maxsim", "bm25f", "edge", *(f"{n}-whole" for n in names)):
                    true.setdefault(n, []).append(true_ranks(t, s[n][i], *t.targets(q)))
                    ndcg.setdefault(n, []).append(alone(t, s[n][i], q))
        true, ndcg, own = {n: np.array(v) for n, v in true.items()}, {n: np.array(v) for n, v in ndcg.items()}, np.isin(tree_of, trees)
        print(f"\nWhole trees {', '.join(trees)}, {own.sum()} queries: true ranks, and NDCG@10 of the signal alone\n\n{HEAD}")
        for n, v in true.items():
            print(f"| {n} | {row(v)} | {ndcg[n][:, 0].mean():.3f} / {ndcg[n][:, 1].mean():.3f} |")
        for n in names:
            print(f"| {n}, estimate | {row(guess[n][own])} | |")
        for a, b, why in (("edge-f32-whole", "maxsim", "context"), ("edge-f32-whole", "static", "context"), ("denserepr-whole", "static", "context, one vector"), ("lateon-whole", "edge-f32-whole", "size, one family"), ("lateon-whole", "denserepr-whole", "size"), ("lateon-whole", "static", "context and size"), ("lateon-whole", "bm25f", "")):
            if a in true and b in true:
                d = ndcg[a] - ndcg[b]
                print(f"{a} - {b}: " + "; ".join(f"{w} @{k} {cell((true[a][:, j] <= k).astype(float) - (true[b][:, j] <= k))}" for j, w in enumerate(("file", "chunk")) for k in (10, 64, 256)) + f"; NDCG {cell(d[:, 0])} / {cell(d[:, 1])}", why)


HEAD = "| | " + " | ".join(f"{w} @{k}" for w in ("file", "chunk") for k in KS) + " | alone |\n|" + " --- |" * 10


def row(v):
    return " | ".join(f"{np.mean(v[:, j] <= k):.3f}" for j in (0, 1) for k in KS)


def main():
    true, guess, inside, tree_of, ids, controls = {n: [] for n in FULL}, {}, [], [], [], {}
    for tree in TREES:
        t, sample = Tree(tree), json.loads((CACHE / f"sample/{tree}.json").read_text())
        full, slow = signals(t), {}
        for n in SLOW:
            path = CACHE / f"scores/{n}-{tree}.npz"
            if path.exists():
                x = np.load(path)
                slow[n] = np.full((len(t.queries), len(t.file)), np.nan, np.float32)
                slow[n][:, x["chunks"]] = x["scores"]
        uniform = np.array(sample["uniform"])
        for i, q in enumerate(t.queries):
            chunks, files = t.targets(q)
            if q["class"] == "nl-ident" and chunks:
                for n, s in {**full, **slow}.items():
                    if n != "ng":
                        controls.setdefault(n, []).append(control(t, s[i], uniform, chunks))
            if q["class"] != "nl-code":
                continue
            own = sample["queries"][q["id"]]
            place = np.argsort(np.argsort(-full["edge"][i], kind="stable"))
            rest = place >= 4096
            rest[own["pool"]] = False
            seen = set(np.load(CACHE / f"sample/{tree}.npy").tolist())
            hide = np.array([c not in seen for c in range(len(t.file))])
            for n in FULL:
                true[n].append(true_ranks(t, full[n][i], chunks, files))
            for n, s in {**{n: full[n] for n in ("bm25f", "static", "maxsim", "edge")}, **slow}.items():
                guess.setdefault(n, []).append(estimate(t, own, uniform[rest[uniform]], rest.sum(), np.where(hide, np.nan, s[i]), chunks, files))
            inside.append((bool(set(files) & set(t.file[own["pool"]])), bool(set(chunks) & set(own["pool"]))))
            tree_of.append(tree)
            ids.append(q["id"])
    true, guess, tree_of = {n: np.array(v) for n, v in true.items()}, {n: np.array(v) for n, v in guess.items()}, np.array(tree_of)
    json.dump({"ids": ids, "true": {n: v.tolist() for n, v in true.items()}, "estimate": {n: v.tolist() for n, v in guess.items()}}, (CACHE / "ranks.json").open("w"))
    head = "| | " + " | ".join(f"{w} @{k}" for w in ("file", "chunk") for k in KS) + " |\n|" + " --- |" * 9
    print(f"{len(ids)} nl-code queries. Share with a target of grade 2 among the first k of the whole tree, true ranks\n\n{head}")
    for n in FULL:
        print(f"| {n} | {row(true[n])} |")
    print("| pool | " + " | ".join(f"{x:.3f}" for x in np.mean(inside, 0)) + " | (file, chunk; 64 at most)")
    print(f"\nEstimated from the sample. The first four are known: the difference to the table above is the bias\n\n{head}")
    for n in guess:
        print(f"| {n} | {row(guess[n])} |")
    hit = lambda v, j, k: (v[:, j] <= k).astype(float)  # noqa: E731
    print("\nPaired differences, 95%; the second interval draws trees first")
    pairs = [("edge", "maxsim", true, "context, a vector per token"), ("edge", "static", true, "context"), ("edge", "bm25f", true, ""), ("edge", "ng", true, "")]
    pairs += [(a, b, guess, why) for a, b, why in (("denserepr", "static", "context, one vector"), ("lateon", "edge", "size, one family"), ("qwen", "denserepr", "size, one vector"), ("qwen", "edge", "large against small"), ("edge-f32", "edge", "int8")) if a in guess and b in guess]
    for a, b, of, why in pairs:
        for j, what in enumerate(("file", "chunk")):
            print(f"{a} - {b} ({'estimate' if of is guess else 'true'}) {what}: " + "; ".join(f"@{k} {cell(hit(of[a], j, k) - hit(of[b], j, k))}" + (f" {cell(hit(of[a], j, k) - hit(of[b], j, k), tree_of)}" if k == 64 else "") for k in (10, 64, 256)), why)
    print("\nBy tree, file @64: " + "; ".join(f"{n} " + " ".join(f"{tree} {np.mean(true[n][tree_of == tree][:, 0] <= 64):.2f}" for tree in TREES) for n in FULL))
    some = np.stack([true[n][:, 0] for n in FULL])
    print("file among the first k by at least one of " + ", ".join(FULL) + ": " + ", ".join(f"@{k} {np.mean(some.min(0) <= k):.3f}" for k in KS))
    print("\nControl: nl-ident, share of 800 random chunks above the target, mean and median")
    for n, v in controls.items():
        print(f"  {n}: {np.mean(v):.4f} {np.median(v):.4f} (n = {len(v)})")
    whole(guess, tree_of)
    print("\nmedian rank of the file / chunk, true: " + ", ".join(f"{n} {np.median(v[:, 0]):.0f} / {np.median(v[:, 1]):.0f}" for n, v in true.items()))


if __name__ == "__main__":
    main()
