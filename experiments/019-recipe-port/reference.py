"""What recipe.py (017) computes at every stage, as JSON for the tests in src/search/parity.rs and for compare.py.

From experiments/bench, with HF_HUB_OFFLINE=1:  R="mise x -- uv run --with snowballstemmer python ../019-recipe-port/reference.py"
    $R fixture ../../tests/recipe          # rewrites reference.json and stems.txt from repo/ and queries.txt
    flock ../_cache/heavy.lock $R bench    # all 64 trees -> experiments/_cache/019/reference/<repo>.json (3 min)
"""
import json
import sys
from multiprocessing import get_context
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / p) for p in ("017-consolidation", "bench")]
import bench  # noqa: E402
import t3  # noqa: E402
from recipe import FEATURES, PART, Index, model, stem  # noqa: E402

OUT = HERE.parent / "_cache" / "019" / "reference"


def stages(ix, query):
    c = ix.candidates(query)
    if c is None:
        return {"query": query, "terms": ix.query(query), "bm25f": [], "files": {}, "hits": []}
    hits = lambda pairs: [[ix.paths[ix.chunks[x][0]], *ix.chunks[x][1:3], float(v)] for x, v in pairs]  # noqa: E731
    return {
        "query": query,
        "terms": c["weights"],
        "bm25f": hits((x, c["score"][x]) for x in c["order"][:10]),
        "files": {ix.paths[f]: [r[n] for n in FEATURES] for f, r in zip(c["files"], c["rows"])},
        "hits": hits((x, v) for v, x in ix.rank(c, model())),
    }


def dump(root, queries):
    ix = Index.from_dir(root)
    chunks = [[] for _ in ix.paths]
    for f, start, end, _, _, header in ix.chunks:
        chunks[f].append([start, end, header])
    files = {p: {"chunks": c, "definitions": sorted([n, line] for *_, line, n in d)} for p, c, d in zip(ix.paths, chunks, ix.defs)}
    return {"files": files, "queries": [stages(ix, q) for q in queries]}, ix


def one(job):
    name, root, queries = job
    out = OUT / f"{name}.json"
    if not out.exists():
        out.write_text(json.dumps({"root": str(root), **dump(root, queries)[0]}))
    return name


def main():
    if sys.argv[1] == "fixture":
        at = Path(sys.argv[2])
        data, ix = dump(at / "repo", (at / "queries.txt").read_text().splitlines())
        (at / "reference.json").write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    specs = bench.load_specs()
    tasks = bench.load_tasks(specs)
    jobs = [(r, bench.repo_dir(specs[r]), [t["query"] for t in tasks if t["repo"] == r]) for r in sorted({t["repo"] for t in tasks})]
    jobs.insert(0, ("t3code", t3.FAIR, [q["query"] for q in t3.load_queries()]))
    with get_context("fork").Pool(4, maxtasksperchild=1) as pool:
        for name in pool.imap_unordered(one, jobs):
            print(name, flush=True)
    # A vocabulary for the stemmer: every part of every word of the trees.
    words = {p.lower() for _, root, _ in jobs for f in Path(root).rglob("*") if f.is_file() and f.stat().st_size < 1e6
             for p in PART.findall(f.read_text(errors="ignore")) if p.isascii() and len(p) >= 4 and p.isalpha()}
    (OUT.parent / "stems.txt").write_text("".join(f"{w} {stem(w)}\n" for w in sorted(words)))
    print(len(words), "words")


if __name__ == "__main__":
    main()
