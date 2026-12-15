"""Work per query of the recipe, as counts over all benchmark queries and repos (input for the cost table in README.md)."""
from fit import FEATS
from lab import load, np

files, chunks, defs, terms_defs, text = [], [], [], [], []
for repo, qs in FEATS.items():
    d = load(repo)
    nd = [sum(k[1] in ("func", "type") for k in x[2]) for x in d["files"].values()]
    for q in qs:
        files.append(len(q["files"]))
        cs = {c for v in q["fchunks"].values() for c in v}
        chunks.append(len(cs))
        text.append(sum(len(d["chunks"][c].content) for c in cs))
        defs.append(sum(nd[f] for f in q["files"]))
        terms_defs.append(sum(len(v) for v in q["dspans"].values()))
for n, v in (("candidate files", files), ("candidate chunks", chunks), ("bytes of candidate chunks", text), ("func/type definitions in candidate files", defs), ("... that share a word with the query", terms_defs)):
    print(f"{n:<44} median={np.median(v):>8.0f}  p95={np.percentile(v, 95):>8.0f}")
