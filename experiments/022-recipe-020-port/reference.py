"""What recipe.py of 020 computes at every stage for the fixture of src/search/parity.rs.

From experiments/bench, with HF_HUB_OFFLINE=1:
    mise x -- uv run --with snowballstemmer python ../022-recipe-020-port/reference.py ../../tests/recipe
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "020-semble-gap"))
from recipe import FEATURES, Index, model  # noqa: E402


def stages(ix, query):
    c = ix.candidates(query)
    if c is None:
        return {"query": query, "terms": ix.query(query), "bm25f": [], "files": {}, "hits": []}
    hits = lambda pairs: [[ix.paths[ix.chunks[x][0]], *ix.chunks[x][1:3], float(v)] for x, v in pairs]  # noqa: E731
    return {
        "query": query,
        "terms": c["weights"],
        "gate": c["gate"],
        "bm25f": hits((x, c["score"][x]) for x in c["order"][:10]),
        "files": {ix.paths[f]: [r[n] for n in FEATURES] for f, r in zip(c["files"], c["rows"])},
        "hits": hits((x, v) for v, x in ix.rank(c, model())),
    }


if __name__ == "__main__":
    at = Path(sys.argv[1])
    ix = Index.from_dir(at / "repo")
    queries = [stages(ix, q) for q in (at / "queries.txt").read_text().splitlines()]
    (at / "reference-020.json").write_text(json.dumps({"queries": queries}, indent=1, ensure_ascii=False) + "\n")
