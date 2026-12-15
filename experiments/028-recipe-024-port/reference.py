"""What recipe.py of 024 computes at every stage for the fixture of src/search/parity.rs.

From experiments/bench, with HF_HUB_OFFLINE=1:
    mise x -- uv run --with snowballstemmer python ../028-recipe-024-port/reference.py ../../tests/recipe
"""
import json
import sys
from pathlib import Path

EXP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXP / "024-one-recipe"))
from recipe import Index  # noqa: E402

sys.path.insert(0, str(EXP / "022-recipe-020-port"))
from reference import stages  # noqa: E402  it takes the weights from the module `recipe`, which is 024's here

at = Path(sys.argv[1])
ix = Index.from_dir(at / "repo")
queries = []
for q in (at / "queries.txt").read_text().splitlines():
    queries.append(stages(ix, q))
    c = ix.candidates(q)
    print(f"{q!r}: {c and c['why']}")
(at / "reference-024.json").write_text(json.dumps({"queries": queries}, indent=1, ensure_ascii=False) + "\n")
