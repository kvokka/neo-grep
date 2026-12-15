"""Finalists on dev, test and all 63 repos, with paired repo-cluster bootstrap against Shimmer and the index cost.
Run with FULL=1. Writes results.json (per repo means) next to this file."""
from recipe import RECIPE, SEMBLE_ONLY
from lab import *  # noqa: F403

NB = opt(RECIPE, exp=0.6, exp_model="potion-code-16M-v2")
V = {"shimmer (semble)": SHIM, "dense only": {"gen": "dense_only"}, "old semble BM25": {"gen": "old_bm25"}, "BM25 split parts": BM25F,
     "BM25 split + porter": opt(BM25F, stem="porter"), "BM25 split + porter + joined": opt(BM25F, stem="porter", kinds="pjw", q_adj=0.25),
     "shimmer * corpus idf": opt(SHIM, idf=1.0), "shimmer, camel split": opt(SHIM, split=True), "shimmer table from blink-code": opt(SHIM, model="blink-code-16M"), "shimmer table from potion-code": opt(SHIM, model="potion-code-16M-v2"),
     "tuned on semble dev only": SEMBLE_ONLY, "RECIPE": RECIPE, "RECIPE + potion-code neighbours": NB,
     "RECIPE + shimmer rrf .7": {"gen": "rrf", "a": RECIPE, "b_": SHIM, "mix": 0.7}}
if __name__ == "__main__":
    assert FULL
    res = run(V, jobs=2)
    cols = [(0, "raw10"), (1, "rec10"), (2, "rec128"), (5, "raw10 1/file"), (3, "rerank"), (6, "rerank no dense")]
    for sp_ in ("dev", "test", "all"):
        repos = REPOS if sp_ == "all" else SPLITS[sp_]
        print(f"\n### {sp_} ({len(repos)} repos)\n\n| generator | " + " | ".join(c for _, c in cols) + " |\n|---|" + "---:|" * len(cols))
        for v, r in res.items():
            m = means(r, repos)
            print(f"| {v} | " + " | ".join(f"{m[i]:.4f}" for i, _ in cols) + " |")
        print("\ndifference to shimmer (semble), 95% interval\n")
        for v in V:
            if v != "shimmer (semble)":
                print(f"| {v} | " + " | ".join("{:+.4f} [{:+.4f}, {:+.4f}]".format(*boot(res[v], res["shimmer (semble)"], repos, i)) for i in (0, 3, 6)) + " |")
        print("RECIPE + neighbours vs RECIPE", ["{:+.4f} [{:+.4f}, {:+.4f}]".format(*boot(res["RECIPE + potion-code neighbours"], res["RECIPE"], repos, i)) for i in (0, 3, 6)])
        print("semble-only vs RECIPE", ["{:+.4f} [{:+.4f}, {:+.4f}]".format(*boot(res["tuned on semble dev only"], res["RECIPE"], repos, i)) for i in (0, 3, 6)])
        print("RECIPE no dense + rerank vs semble full", "{:+.4f} [{:+.4f}, {:+.4f}]".format(*boot(res["RECIPE"], res["shimmer (semble)"], repos, 6, other=3)))
        print("RECIPE raw 1/file vs semble full", "{:+.4f}".format(means(res["RECIPE"], repos)[5] - means(res["shimmer (semble)"], repos)[3]))
    print("\n| generator | postings/chunk | terms/chunk | touched/query (mean over repos) | doc-id bytes | +u8 weight | dictionary | total bytes/chunk |\n|---|---:|---:|---:|---:|---:|---:|---:|")
    for v, r in res.items():
        t = {k: sum(x[1].get(k, 0) for x in r.values()) for k in ("chunks", "postings", "terms", "doc_bytes", "dict_bytes", "path_postings", "files")}
        if t["postings"]:
            c = t["chunks"]
            print(f"| {v} | {t['postings'] / c:.0f} | {t['terms'] / c:.2f} | {means(r, REPOS)[4]:.0f} | " + (f"{t['doc_bytes'] / c:.0f} | {t['postings'] / c:.0f} | {t['dict_bytes'] / c:.0f} | {(t['doc_bytes'] + t['postings'] + t['dict_bytes'] + 2 * t['path_postings']) / c:.0f} |" if t["doc_bytes"] else "| | | |"))
    keep = ("shimmer (semble)", "old semble BM25", "tuned on semble dev only", "RECIPE")
    (HERE / "results.json").write_text(json.dumps({"columns": METRICS} | {v: {x: np.round(res[v][x][0].mean(0), 4).tolist() for x in REPOS} for v in keep}) + "\n")
    specs = bench.load_tasks(bench.load_specs())
    cat = {r: [t["category"] for t in specs if t["repo"] == r] for r in REPOS}
    print("\nby category, all repos, mean over queries: raw, rerank")
    for c in ("symbol", "semantic", "architecture"):
        print(c, {v: np.round(np.concatenate([res[v][r][0][[x == c for x in cat[r]]] for r in REPOS]).mean(0)[[0, 5, 3]], 4).tolist() for v in ("shimmer (semble)", "old semble BM25", "RECIPE")})
    print("by language, raw 1/file / rerank: RECIPE minus shimmer")
    lang = {r: s["language"] for r, s in bench.load_specs().items()}
    for l in sorted(set(lang.values())):
        rs = [r for r in REPOS if lang[r] == l]
        a, b = means(res["RECIPE"], rs), means(res["shimmer (semble)"], rs)
        print(f"  {l}: raw {a[0] - b[0]:+.3f} rerank {a[3] - b[3]:+.3f}")
