"""Second check, nothing tuned here: 240 queries of experiments/005 on t3code without .repos/ (code, docs and config).
Binary gains. Run prep.py t3code first."""
from lab import *  # noqa: F403
from recipe import RECIPE, TUNED

V = {"shimmer (semble)": SHIM, "dense only": {"gen": "dense_only"}, "old semble BM25": {"gen": "old_bm25"}, "BM25 split + porter + joined": opt(BM25F, stem="porter", kinds="pjw", q_adj=0.25), "tuned BM25F": TUNED, "RECIPE": RECIPE,
     "RECIPE, no path": opt(RECIPE, path_w=0.0, w_stem=0, w_dirs=0), "RECIPE, path half": opt(RECIPE, path_w=0.5), "RECIPE, no file context": opt(RECIPE, file_w=0.0), "RECIPE, idf 1": opt(RECIPE, idf=1.0),
     "RECIPE, b 0": opt(RECIPE, b_code=0, b_name=0, b_comment=0), "RECIPE + potion-code neighbours": opt(RECIPE, exp=0.6, exp_model="potion-code-16M-v2"), "RECIPE + edit fallback": opt(RECIPE, fallback="edit", fb_top=1),
     "RECIPE + shimmer rrf .7": {"gen": "rrf", "a": RECIPE, "b_": SHIM, "mix": 0.7}, "RECIPE + shimmer rrf .5": {"gen": "rrf", "a": RECIPE, "b_": SHIM, "mix": 0.5}}
R = Repo("t3code")
print(R.n, "chunks", R.file.max() + 1, "files")
S = {v: generate(R, x) for v, x in V.items()}
cls = np.array([t["category"] for t in R.tasks])
for level in ("file", "span"):
    if level == "file":
        span, fast = R.rel, []
        for t, m in zip(R.tasks, span):
            paths = sorted({g["path"] for g in t["targets"]})
            t["targets"] = [{"path": p} for p in paths]
            fast.append(np.array([[c.file_path == p for c in R.chunks] for p in paths]))
        R.rel = fast
    else:
        R.rel = span
        rows = list(map(json.loads, (HERE.parent / "005-t3code-evalset" / "queries.jsonl").open()))
        for t, q in zip(R.tasks, rows):
            t["targets"] = q["relevant"]
    E = {v: R.evaluate(s, t) for v, (s, t, _) in S.items()}
    b, rng = E["shimmer (semble)"], np.random.default_rng(0)
    pick = rng.integers(0, len(b), (10000, len(b)))
    print(f"\n{level} level | raw10 | rec10 | rec128 | rerank | touched | raw vs shimmer | rerank vs shimmer")
    for v, e in E.items():
        ci = lambda c: "{:+.3f} [{:+.3f}, {:+.3f}]".format((e - b)[:, c].mean(), *np.percentile((e - b)[:, c][pick].mean(1), [2.5, 97.5]))  # noqa: B023, E731
        print(f"| {v} | " + " | ".join(f"{x:.3f}" for x in e.mean(0)[:4]) + f" | {e[:, 4].mean():.0f} | {ci(0)} | {ci(3)} |")
    for c in sorted(set(cls)):
        print("  ", c, {v: np.round(E[v][cls == c].mean(0)[[0, 2, 3]], 3).tolist() for v in ("shimmer (semble)", "old semble BM25", "RECIPE")})
