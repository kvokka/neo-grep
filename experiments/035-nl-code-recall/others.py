"""Where semble and zvec-grep have the targets of the dev `nl-code` queries, per signal. No held-out set. From experiments/bench:
    . ../_data/zgenv.sh; mise x -- uv run python ../035-nl-code-recall/others.py"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bench"))
import t3  # noqa: E402

dev = json.loads((t3.bench.HERE / "t3-splits.json").read_text())["dev"]
Q = [q for q in t3.load_queries() if q["id"] in dev and q["class"] == "nl-code"]
KS = (10, 64, 256, 1000)


def ranks(hits, q):
    f = next((n for n, h in enumerate(dict.fromkeys(h["path"] for h in hits), 1) if any(h == x["path"] for x in q["relevant"])), 10**9)
    c = next((n for n, h in enumerate(hits, 1) if any(h["path"] == x["path"] and t3._overlap(h, x) for x in q["relevant"])), 10**9)
    return c, f


def show(name, got):
    print(f"{name:26}", "chunk " + " ".join(f"@{k} {sum(c <= k for c, _ in got)}" for k in KS), "| file " + " ".join(f"@{k} {sum(f <= k for _, f in got)}" for k in KS),
          "|", " ".join(f"{q['id'][4:]}:{f if f < 10**9 else '-'}" for q, (_, f) in zip(Q, got)), flush=True)


def zvec(route):
    env, got = {**os.environ, "ZVEC_GREP_MODE": "direct"}, []
    for q in Q:
        out = subprocess.run([os.environ["ZG"], route, q["query"], "--limit", "1000", "--preview", "none", "--color", "never", "--refresh", "off"], cwd=t3.ZG_TREE, env=env, capture_output=True, text=True)
        hits = [{"path": m[1], "start_line": int(m[2]), "end_line": int(m[3] or m[2])} for m in re.finditer(r"^#\d+ (.+?):(\d+)(?:-(\d+))?$", out.stdout, re.M)]
        assert hits, out.stderr + out.stdout[:300]
        got.append(ranks(hits, q))
    show("zvec-grep " + route, got)


def semble():
    """With all content, as in the fair comparison."""
    from semble import SembleIndex
    from semble import search as ss
    from semble.types import ContentType

    ix = SembleIndex.from_path(t3.FAIR, [ContentType(c) for c in ("code", "docs", "config")])
    place = lambda rs: [{"path": r.chunk.file_path, "start_line": r.chunk.start_line, "end_line": r.chunk.end_line} for r in rs]  # noqa: E731
    show("semble sparse (Shimmer)", [ranks(place(ss._search_sparse(q["query"], ix._sparse_index, ix.chunks, 1000, None)), q) for q in Q])
    show("semble dense (blink)", [ranks(place(ss._search_semantic(q["query"], ix.model, ix._semantic_index, ix.chunks, 1000, None)), q) for q in Q])
    show("semble final", [ranks(place(ix.search(q["query"], top_k=1000)), q) for q in Q])


if __name__ == "__main__":
    if sys.argv[1:] == ["semble"]:
        sys.exit(semble())
    for route in ("--fts", "--vector", "--hybrid"):
        zvec(route)
