"""Qwen3-Reranker reads the question together with every chunk of the pool, the targets put in: _cache/052/rerank/TREE.json, id -> {chunk: score}.
The GGUF has the instruction of a web search inside its template. A copy gets one for this task, of the same length."""
import json
import math
import time

from lab import CACHE, TREES, Tree
from models import Llama

WEB = b"Given a web search query, retrieve relevant passages that answer the query"
CODE = b"Given a description of behaviour, find the code or docs that implement it."
PORT = 8153


def main():
    home, out = CACHE / "models/qwenrr", CACHE / "rerank"
    out.mkdir(exist_ok=True)
    if not (home / "code.gguf").exists():
        data = (home / "qwen3-reranker-0.6b-q8_0.gguf").read_bytes()
        assert len(WEB) == len(CODE) and data.count(WEB) == 1
        (home / "code.gguf").write_bytes(data.replace(WEB, CODE))
    with Llama("qwenrr/code.gguf", PORT, "--reranking") as server:
        for tree in TREES:
            t, path = Tree(tree), out / f"{tree}.json"
            sample = json.loads((CACHE / f"sample/{tree}.json").read_text())["queries"]
            done = json.loads(path.read_text()) if path.exists() else {}
            for q in t.queries:
                if q["id"] not in sample or q["id"] in done:
                    continue
                chunks = sorted({*sample[q["id"]]["pool"], *t.targets(q)[0]})
                started = time.time()
                texts = [t.document(c)[:4000] for c in chunks]
                answer = server.ask("POST", "/v1/rerank", {"query": q["query"].strip(), "documents": texts})
                scores = {chunks[x["index"]]: x["relevance_score"] for x in answer["results"]}
                assert len(scores) == len(chunks) and all(math.isfinite(s) for s in scores.values())
                done[q["id"]] = scores
                part = path.with_suffix(".part")
                part.write_text(json.dumps(done))
                part.rename(path)
                print(tree, q["id"], len(chunks), "chunks", answer["usage"]["total_tokens"], f"tokens {time.time() - started:.0f} s", flush=True)


if __name__ == "__main__":
    main()
