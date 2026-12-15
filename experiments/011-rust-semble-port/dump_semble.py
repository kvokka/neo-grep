"""Dump what semble computes at every stage, for the differential tests in src/search/parity.rs.

Usage (from experiments/bench of the main checkout, $W is the checkout to write to):
    uv run $W/experiments/011-rust-semble-port/dump_semble.py bench $W/experiments/_cache/semble-dump [REPO...]
    uv run $W/experiments/011-rust-semble-port/dump_semble.py fixture $W/tests/search

`bench` writes, per benchmark repo, <repo>.json (root, chunks, and per query the sparse, dense and final rankings as
[chunk index, score] pairs) and <repo>.{dense,sparse}.ids (token ids of every chunk from the `tokenizers` crate's own
pipeline, u32 little endian, each chunk prefixed with its count). `fixture` rewrites the committed semble.json and
tokenizer.json from repo/ and queries.txt.
"""

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path.cwd()))
import bench  # noqa: E402
from semble import SembleIndex  # noqa: E402
from semble.index.sparse import enrich_for_sparse  # noqa: E402
from semble.index.sparse_index import load_sparse_model  # noqa: E402
from semble.search import _search_semantic, _search_sparse  # noqa: E402

TOP = 50  # semble's candidate count for top_k = 10


TOKENIZER_CASES = [
    "def parse_config(path): return HTTPServer2(path)",
    "snake_case camelCase SCREAMING_CASE kebab-case a.b::c->d",
    "Ünïcödé naïve café Straße İstanbul ΑΣΣ ﬁnal ½ ①",
    "中文字符串 and 한국어 テスト кириллица Ёлка العربية",
    "emoji 👩‍💻 🚀 flag 🇩🇪 → … — “quoted” «x» €5 ©",
    "tab\tnew\nline\rcr\x0bvt\x0cff nbsp\u00a0thin\u2009zwsp\u200bend\ufeffbom\ufffd",
    "nul\x00inside bell\x07 del\x7f nel\x85 esc\x1b[0m",
    "[UNK] a[PAD]b [CLS][SEP] [cls] [PAD [UNK]] [MASK]",
    "a" * 100 + " " + "b" * 101 + " " + "é" * 100 + " " + "é" * 101,
    "e\u0301 a\u0308\u0323 \u0301alone q\u0307\u0323",
    "0x1F 3.14e-10 1_000_000 v1.2.3 #!/usr/bin/env $HOME ${x} \\n \\ `tick` ~^|",
    "",
    " \n\t ",
]


def token_ids(tokenizer, texts):
    """Token ids as the models see them: the unknown token is left out."""
    tokenizer.no_truncation()
    unk = tokenizer.token_to_id("[UNK]")
    for start in range(0, len(texts), 1024):
        for enc in tokenizer.encode_batch_fast(texts[start : start + 1024], add_special_tokens=False):
            yield [i for i in enc.ids if i != unk]


def write_ids(path, tokenizer, texts):
    with path.open("wb") as f:
        for ids in token_ids(tokenizer, texts):
            f.write(np.array([len(ids), *ids], dtype="<u4").tobytes())


def stages(index, queries):
    number = {chunk: i for i, chunk in enumerate(index.chunks)}

    def rows(results):
        return [[number[r.chunk], r.score] for r in results]

    chunks = [[c.file_path, c.start_line, c.end_line, len(c.content.encode())] for c in index.chunks]
    ranked = []
    for query in queries:
        sparse = _search_sparse(query, index._sparse_index, index.chunks, TOP, None)
        dense = _search_semantic(query, index.model, index._semantic_index, index.chunks, TOP, None)
        final = index.search(query, top_k=10)
        ranked.append({"query": query, "sparse": rows(sparse), "dense": rows(dense), "final": rows(final)})
    return {"chunks": chunks, "queries": ranked}


def bench_repos(out, names):
    out.mkdir(parents=True, exist_ok=True)
    specs = bench.load_specs()
    tasks = bench.load_tasks(specs)
    for name in names or sorted(specs):
        root = bench.repo_dir(specs[name])
        index = SembleIndex.from_path(root)
        dump = {"root": str(root), **stages(index, [t["query"] for t in tasks if t["repo"] == name])}
        (out / f"{name}.json").write_text(json.dumps(dump))
        write_ids(out / f"{name}.dense.ids", index.model.tokenizer, [c.content for c in index.chunks])
        sparse_texts = [enrich_for_sparse(c) for c in index.chunks]
        write_ids(out / f"{name}.sparse.ids", load_sparse_model().tokenizer, sparse_texts)
        print(name, len(index.chunks), flush=True)


def fixture(dir):
    index = SembleIndex.from_path(dir / "repo")
    queries = (dir / "queries.txt").read_text().splitlines()
    (dir / "semble.json").write_text(json.dumps(stages(index, queries), ensure_ascii=False, indent=1) + "\n")
    dense = token_ids(index.model.tokenizer, TOKENIZER_CASES)
    sparse = token_ids(load_sparse_model().tokenizer, TOKENIZER_CASES)
    cases = [{"text": t, "dense": d, "sparse": s} for t, d, s in zip(TOKENIZER_CASES, dense, sparse)]
    (dir / "tokenizer.json").write_text("[\n" + ",\n".join(map(json.dumps, cases)) + "\n]\n")


if __name__ == "__main__":
    mode, out, *names = sys.argv[1:]
    if mode == "bench":
        bench_repos(Path(out), names)
    else:
        fixture(Path(out))
