"""Stage 3a: semble's own formula with re-tuned constants (coordinate ascent on NDCG@10, dev only).

`mise x -- uv run ../007-ranking/tune.py` prints one-constant ablations, then the tuned constants and their
leave-repos-out score. It reads the dev split only.
"""
from functools import lru_cache

from lab import B, P, SEMBLE, SPLITS, TASKS, bootstrap, load, np, repo_mean, score_query, topk

MAXPOOL = 128
FLAGS = ("test", "reexport", "compat", "examples", "dts")


@lru_cache(maxsize=None)
def table(repo):
    """Per query: everything semble's formula reads, as arrays over candidate chunks."""
    d, out = load(repo), []
    for qi, t in enumerate(TASKS[repo]):
        q = d["queries"][qi]
        sym = B.is_symbol_query(q)
        st, dt = topk(d["sparse"][qi], MAXPOOL, True), topk(d["dense"][qi], MAXPOOL)
        srank, drank = {c: i + 1 for i, c in enumerate(st)}, {c: i + 1 for i, c in enumerate(dt)}
        base = set(st) | set(dt)
        ch = d["chunks"]
        unit = {ch[i]: 0.0 for i in base}
        names = {B._extract_symbol_name(q), q.strip()} if sym else set(B._EMBEDDED_SYMBOL_RE.findall(q))
        low = {n.lower() for n in names}

        def stem_ok(c):  # semble's rule for lifting a definition from outside the candidates
            s = B._file_stem(c.file_path)
            t = s.replace("_", "")
            if sym:
                return B._stem_matches(s, B._extract_symbol_name(q).lower())
            return any(s == n or t == n or len(s) >= 4 and n.startswith(s) or len(t) >= 4 and n.startswith(t) for n in low)

        if names:
            for c in ch:
                if c not in unit and any(n in c.content for n in names) and B._definition_tier(c, names, 1.0):
                    unit[c] = 0.0
        tier = {c: B._definition_tier(c, names, 1.0) for c in unit} if names else unit
        ratio = dict(unit)
        if not sym:
            B._STEM_BOOST_MULTIPLIER = 1.0
            B._boost_stem_matches(ratio, q, 1.0)
        ids = sorted((d["pos"][c] for c in unit), key=lambda i: ch[i].start_line)
        cs = [ch[i] for i in ids]
        files = {f: i for i, f in enumerate(dict.fromkeys(c.file_path for c in cs))}
        flags = np.array([[bool(P._TEST_FILE_RE.search(c.file_path) or P._TEST_DIR_RE.search(c.file_path)),
                           c.file_path.rsplit("/", 1)[-1] in P._REEXPORT_FILENAMES, bool(P._COMPAT_DIR_RE.search(c.file_path)),
                           bool(P._EXAMPLES_DIR_RE.search(c.file_path)), c.file_path.endswith(".d.ts")] for c in cs], float)
        h = [{"path": c.file_path, "start_line": c.start_line, "end_line": c.end_line} for c in cs]
        cover = np.array([[score_query([x], [g], 1)[2] > 0 for g in t["targets"]] for x in h])
        lift = np.array([bool(names) and stem_ok(c) for c in cs])
        out.append(dict(sym=sym, lift=lift, s=np.array([srank.get(i, 9999) for i in ids], float), d=np.array([drank.get(i, 9999) for i in ids], float),
                        tier=np.array([tier[c] for c in cs]), ratio=np.array([ratio[c] for c in cs]), flags=flags,
                        file=np.array([files[c.file_path] for c in cs]), cover=cover, ids=ids))
    return out


DISC = 1 / np.log2(np.arange(2, 12))


def ndcg(cover, order):
    """cover[order] -> NDCG@10 as in bench.score_query (one gain per rank, each target once)."""
    c = cover[order[:10]]
    first = [int(np.argmax(c[:, j])) for j in range(c.shape[1]) if c[:, j].any()]
    return DISC[list(set(first))].sum() / DISC[: min(10, cover.shape[1])].sum()


def order(q, p):
    a = p["alpha_sym"] if q["sym"] else p["alpha_nl"]
    s = np.where(q["s"] <= p["pool"], (1 - a) / (p["rrf_k"] + q["s"]), 0) + np.where(q["d"] <= p["pool"], a / (p["rrf_k"] + q["d"]), 0)
    cand = s > 0
    if not cand.any():
        return np.array([], int)
    m = s.max()
    fs = np.bincount(q["file"], s)
    best = np.zeros(len(fs), int)
    for i in np.argsort(s, kind="stable"):
        best[q["file"][i]] = i
    s = s.copy()
    has = fs > 0
    s[best[has]] += p["coherence"] * m * fs[has] / fs.max()
    m = s.max()
    unit = p["definition"] * m * (1 if q["sym"] else p["embedded"])
    s += unit * np.where(q["tier"] > 1, p["def_stem"], q["tier"]) * (cand | q["lift"] | bool(p.get("def_index")))
    s += np.where(cand & (q["ratio"] >= 0.1), q["ratio"], 0) * m * p["stem"]
    s *= np.prod(np.where(q["flags"] > 0, [p[f] for f in FLAGS], 1.0), axis=1)
    o = np.argsort(-s, kind="stable")
    seen, eff = {}, s.copy()
    for i in o:
        f = q["file"][i]
        eff[i] *= p["decay"] ** seen.get(f, 0)
        seen[f] = seen.get(f, 0) + 1
    return np.argsort(-np.where(s > 0, eff, -1), kind="stable")


def score(p, repos):
    return [(r, qi, ndcg(q["cover"], order(q, p))) for r in repos for qi, q in enumerate(table(r))]


GRID = dict(rrf_k=[5, 10, 20, 40, 60, 100], pool=[30, 50, 80, 128], alpha_sym=[0, .1, .2, .3, .4, .5], alpha_nl=[0, .1, .2, .3, .4, .5, .6, .7],
            coherence=[0, .15, .3, .5, .7, 1, 1.5, 2], definition=[0, 1, 2, 3, 5], def_stem=[1, 1.5, 2, 3], embedded=[0, .25, .5, .75, 1],
            stem=[0, .5, .75, 1, 1.5, 2, 3], test=[.1, .2, .3, .5, .7, 1], reexport=[.3, .5, .7, 1], compat=[.1, .3, .5, 1],
            examples=[.1, .3, .5, 1], dts=[.3, .5, .7, 1], decay=[.01, .1, .2, .3, .5])


def ascend(repos, start=SEMBLE, rounds=3):
    p, cur = dict(start), repo_mean(score(start, repos))
    for _ in range(rounds):
        before = cur
        for k, vals in GRID.items():
            for v in vals:
                x = repo_mean(score(p | {k: v}, repos))
                if x > cur + 1e-5:
                    p, cur = p | {k: v}, x
        if cur - before < 1e-4:
            break
    return p, cur


if __name__ == "__main__":
    dev = SPLITS["dev"]
    base = score(SEMBLE, dev)
    print(f"semble formula on dev: {repo_mean(base):.4f}")
    for name, ch in {"no rerank at all": dict(coherence=0, definition=0, stem=0, test=1, reexport=1, compat=1, examples=1, dts=1, decay=1),
                     "- coherence": dict(coherence=0), "- definition": dict(definition=0), "- stem": dict(stem=0), "- path penalties": dict(test=1, reexport=1, compat=1, examples=1, dts=1),
                     "+ definition index": dict(def_index=1), "+ pool 128": dict(pool=128), "- saturation": dict(decay=1), "one chunk per file first": dict(decay=.001), "sparse only": dict(alpha_sym=0, alpha_nl=0), "dense only": dict(alpha_sym=1, alpha_nl=1)}.items():
        r = score(SEMBLE | ch, dev)
        print(f"  {name:<26} {repo_mean(r):.4f}  {repo_mean(r) - repo_mean(base):+.4f}")
    folds = [dev[i::5] for i in range(5)]
    held = []
    for f in folds:
        p, _ = ascend([r for r in dev if r not in f])
        held += score(p, f)
        print("fold", {k: v for k, v in p.items() if v != SEMBLE[k]}, f"held-out {repo_mean(score(p, f)):.4f} vs {repo_mean([x for x in base if x[0] in f]):.4f}", flush=True)
    key = {x[:2]: x for x in held}
    print("5-fold held-out on dev: %.4f, diff %+.4f [%+.4f, %+.4f]" % (repo_mean(held), *bootstrap([key[x[:2]] for x in base], base)))
    p, cur = ascend(dev)
    print(f"tuned on all dev: {cur:.4f}", p)
