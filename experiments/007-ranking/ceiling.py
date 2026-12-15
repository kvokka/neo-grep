"""Recall of relevant targets in the fused candidates before any reranking, and the NDCG@10 an oracle order would get."""
import sys

from lab import SEMBLE, SPLITS, TASKS, fuse, hits, load, np, repo_mean, score_query

split = sys.argv[1] if len(sys.argv) > 1 else "dev"
rows = {}
for repo in SPLITS[split]:
    d = load(repo)
    for qi, t in enumerate(TASKS[repo]):
        for name, pool, n in (("semble pool (50+50)", 50, 100), ("top 50", 500, 50), ("top 128", 500, 128), ("top 500", 500, 500)):
            f = fuse(d, qi, SEMBLE | {"pool": pool})
            ids = sorted(f, key=lambda i: -f[i])[:n]
            h = hits(d, ids)
            _, rec, _ = score_query(h, t["targets"], len(h))
            found = [x for x in h if score_query([x], t["targets"], 1)[2]]
            oracle, _, _ = score_query(found, t["targets"], max(len(found), 10)) if len(t["targets"]) == 1 else (rec, 0, 0)
            rows.setdefault(name, []).append((repo, qi, rec, oracle, len({x["path"] for x in h})))
for name, r in rows.items():
    print(f"{name:<20} target recall={repo_mean(r, 2):.4f}  oracle ndcg~{repo_mean(r, 3):.4f}  files in pool={np.mean([x[4] for x in r]):.0f}")
