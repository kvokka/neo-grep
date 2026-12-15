# 001-semble: how semble works, what it costs, where it is weak

semble v0.9.1 (`git describe`: `v0.9.1-1-g10a08d6`, clone in `experiments/_data/semble`), installed as a uv tool at
`~/.local/bin/semble` (Python 3.15, model2vec 0.12.1, model2vec-rs 0.6.1, vicinity 0.4.6, tree-sitter 0.26.1,
semble-grammars 0.1.2). Everything below is read from the source, not the README, unless marked "claim".

## 1. Algorithm spec

### 1.1 File discovery (`index/file_walker.py`, `index/files.py`)

- Recursive `os.scandir`, entries sorted by path, symlinks skipped (files and dirs).
- Always-ignored dirs: `.git .hg .svn __pycache__ node_modules .venv venv .tox .mypy_cache .pytest_cache
  .ruff_cache .cache .semble .next dist build .eggs`.
- Ignore files: `.gitignore` and `.sembleignore` in every walked dir (gitignore semantics via `pathspec`
  `GitIgnoreSpec`, last match wins, negations honoured), `.git/info/exclude` of the root (follows worktree `.git`
  files), and `.gitignore` files of the dirs between the cwd and the root when the root is below the cwd. No global
  gitignore, no `.ignore`/`.rgignore`.
- Extension allow-list: ~250 extensions mapped to a language (`_EXTENSION_TO_LANGUAGE`). Content type `code` (the
  default) excludes doc languages (markdown, rst, html, ...), config (yaml, toml, ini, xml, proto, ...) and data
  (json, csv). `--content docs|config|all` adds them. Files without an extension (`Makefile`, `Dockerfile`) are never
  indexed. A negated gitignore pattern with a suffix (`!*.foo`) bypasses the extension filter.
- Size filter: skip files > 1,000,000 bytes (`SEMBLE_MAX_FILE_BYTES`) with a warning; skip files < 128 bytes that are
  whitespace only. No binary, minified or generated-file detection. Read as UTF-8 with `errors="replace"`.

### 1.2 Chunking (`chunking/`)

- Parser: tree-sitter (`tree_sitter` 0.26 Python binding) with grammars from `semble-grammars` 0.1.2: a per-platform
  archive inside the wheel, extracted to `~/.cache/semble/grammars/0.1.2/<platform>/` on first use. 77 grammars on
  linux-arm64 (all 19 benchmark languages are covered). Language = file extension lookup; no shebang/content sniffing.
- Target size `_DESIRED_CHUNK_LENGTH_CHARS = 750` (measured in UTF-8 bytes on the tree-sitter path, chars on the line
  path). Algorithm (`_merge_node_inner`, recursion cap 500):
  1. Node without children, or node shorter than 50 bytes: one chunk = the node.
  2. Otherwise walk its children left to right. A child longer than 750 is recursed into. Otherwise start a group at
     the child and greedily extend it with following children while the group stays <= 750 bytes.
  3. `_merge_adjacent_chunks`: greedily merge consecutive groups while the merged length (sum of group lengths, gaps
     not counted) stays <= 750.
  The chunk text is `source[start:end]`; whitespace between groups is dropped, so chunks are contiguous byte ranges
  that never overlap. There is no overlap/stride, no size floor after merging, and a single long leaf (a long string)
  makes one big chunk.
- Fallback (no extension mapping, no grammar, parser error): lines, greedily merged up to 750 chars.
- `start_line`/`end_line` are 1-based, computed by bisecting newline offsets. Typical chunk: 10-25 lines.

### 1.3 Lexical retrieval: Shimmer learned sparse model (replaced BM25 on 2026-12-05, commit 22a6c4c)

There is no BM25 any more and no corpus statistics (no IDF). `SEMBLE_SPARSE_MODEL_NAME`, default
[`minishlab/shimmer`](https://huggingface.co/minishlab/shimmer), loaded with `model2vec.sparse.SparseStaticModel`.

- Files: `model.safetensors` 850,656 B (CSR matrix `embeddings.{indptr i64[30001], indices i32[76292],
  data f32[76292]}`, shape 30000x30000, avg 2.54 non-zeros per row), `tokenizer.json` 448 KB.
- Tokenizer: HF `tokenizers` WordPiece, vocab 30,000, BertNormalizer (lowercase, no accent strip), BertPreTokenizer
  (split on whitespace and punctuation, so `parse_config` -> `parse _ config`, `getHTTPResponse` -> WordPiece pieces).
  No explicit camelCase/snake_case splitting. No special tokens. Documents and queries are not truncated
  (`max_length=None`).
- Each token t has a sparse "code" row E[t] over the vocabulary: itself (diagonal) plus ~1.5 related tokens, e.g.
  `config` -> {config 0.81, configuration 0.345, configurations 0.095, configur 0.043, configure 0.014}.
- Document vector (`_encode_document_batch`), with c = bag of token counts, diag = diagonal of E:
  `L = c . diag`; `v = (c @ E) ** 0.7 * max(L, 1) ** -0.4`; then BM25-style saturation with b = 0:
  `w = v * (k1 + 1) / (v + k1)` with `k1 = 0.2`.
- Query vector (`_encode_query_batch`): only the query's own tokens, `q[t] = sqrt(count_t) * diag[t] ** p`. The model
  config has `p = 2.0` but semble overrides it to `p = 1.0` (`_NORM_COEFFICIENT`). Tokens with weight 0 are dropped.
- Score = dot(q, w). Stored as an inverted index (`SparseIndex`): postings sorted by token, `offsets[t]..offsets[t+1]`
  into `docs i32` / `weights f32`. Query = for each query token, `scores[docs] += q_t * weights`. Exact, no pruning.
- Text that goes into the sparse index is enriched (`enrich_for_sparse`):
  `f"{content} {stem} {stem} {stem} {last 3 dir names}"`, i.e. the file stem 3 times and the last 3 directory names.

### 1.4 Dense retrieval: blink-code-16M-int8 static embeddings, brute force

- `SEMBLE_MODEL_NAME`, default [`minishlab/blink-code-16M-int8`](https://huggingface.co/minishlab/blink-code-16M-int8)
  (model2vec `StaticModel`, encoding runs in the Rust `model2vec_rs` backend).
- Files: `model.safetensors` 16,000,088 B (`embeddings` int8 [62500, 256], no scale, no per-token weights, no token
  mapping), `tokenizer.json` 1.57 MB, `config.json` `{max_length: 8192, normalize: true, embedding_dtype: int8}`.
- Tokenizer: WordPiece, vocab 62,500, uncased (BertNormalizer lowercase + strip accents), BertPreTokenizer.
- Embedding = mean of the int8 rows of all tokens (as f32), then L2-normalised. Verified: a numpy re-implementation
  gives cosine 1.0000 against `model.encode`. Chunks: raw chunk content, no path enrichment, no truncation. Query:
  `model.encode([query])`, truncation at 8192 tokens. Distilled from CodeRankEmbed (137M) + contrastive training
  (claim, model card).
- Search: `vicinity` `BasicBackend` (cosine): normalise query, `vectors @ q`, `argpartition` top-k. Brute force over all
  chunk vectors (f32 [N, 256] in memory, 1 KB per chunk). No ANN.

### 1.5 Hybrid fusion (`search.py`)

1. `alpha = 0.3` if the query is a "symbol query", else `0.5` (`resolve_alpha`).
2. Candidates: top `5 * top_k` from dense and top `5 * top_k` from sparse (sparse drops zero scores).
3. Each list is converted to RRF scores `1 / (60 + rank)` (rank 1-based); raw scores are discarded.
4. `combined = alpha * rrf_dense + (1 - alpha) * rrf_sparse` over the union (missing = 0).
5. If reranking is on (default for `content=code`): the three steps below, else plain sort.

Symbol query regex (`_SYMBOL_QUERY_RE`, whole stripped query): namespace-qualified (`A::B`, `a.b`, `A\B`, `a->b`),
or leading underscore, or a single identifier containing an uppercase letter or underscore (`getUser`, `get_user`,
`HTTP`), or starting with uppercase. A plain lowercase word (`session`) and anything with a space is natural language.

### 1.6 Rerank heuristics (`ranking/boosting.py`, `ranking/penalties.py`), in order

`max` below is the max combined score at that moment.

1. File coherence (`boost_multi_chunk_files`): per file, `file_sum` = sum of its candidates' scores; the best chunk of
   each file gets `+ 0.3 * max * file_sum / max(file_sum)`.
2. Query boost (`apply_query_boost`):
   - Symbol query: names = {last identifier after `::`, `\`, `->`, `.`} plus the full query if it differs.
     Definition test per chunk = regex `(^|\s)(class|module|defmodule|def|interface|struct|enum|trait|type|func|
     function|object|abstract class|data class|fn|fun|package|namespace|protocol|record|typedef)\s+(ns.)*NAME(\s|[<({:\[;]|$)`
     (case-sensitive, multiline) or SQL `CREATE (TABLE|VIEW|PROCEDURE|FUNCTION)` (case-insensitive).
     Boost = `3.0 * max`, times 1.5 if the file stem matches the name (exact, `_` removed, or trailing `s` stripped,
     case-insensitive). Applied to candidates and also to ALL chunks of the index whose file stem matches the
     name (these non-candidates enter with score = boost only). This is an O(chunks) Python scan per symbol query.
   - Natural-language query:
     a. Stem match: keywords = `[a-zA-Z_]\w*` tokens with len > 2, lowercased, minus 35 stopwords. Path parts =
        `split_identifier(stem)` + `split_identifier(parent dir)` (camel/snake split, keeps the whole token too).
        Matches = exact or prefix overlap with the shorter side >= 3 chars. If `matches/len(keywords) >= 0.1`:
        `+ 1.0 * max * matches/len(keywords)` on every candidate of that file.
     b. Embedded symbols: CamelCase/camelCase words in the query (`[A-Z][a-z]\w*[A-Z]\w*` or `[a-z]\w*[A-Z]\w+`)
        get the definition boost at half strength (`1.5 * max`, x1.5 on stem match); non-candidate scan uses stem
        equality or `symbol.startswith(stem)` with stem length >= 4.
3. `rerank_topk`: if `alpha < 1` multiply by path penalties: test files/dirs x0.3 (regexes for 14 languages plus
   `tests?/`, `__tests__/`, `spec/`, `testing/`), `__init__.py` / `package-info.java` x0.5, `compat/`, `_compat/`,
   `legacy/` x0.3, `examples?/`, `_examples/`, `docs_src/` x0.3, `.d.ts` x0.7 (multiplicative). Then a greedy pass
   in score order with file saturation: the n-th chunk from an already-selected file (n >= 2) is multiplied by
   `0.3 ** (n - 1)`. Final sort, cut to `top_k`.

Ablation (claim, `benchmarks/README.md`): Shimmer alone 0.731 NDCG@10, Shimmer + rerank 0.850, dense alone 0.651,
dense + rerank 0.816, hybrid + rerank 0.856. The heuristics add +0.12; the dense model adds +0.006 on top of
Shimmer + rerank.

### 1.7 Output

CLI: `semble search QUERY [PATH|GIT_URL ...] [-k 5] [--max-snippet-lines N] [--format json|text] [--content ...]`.
JSON: `{"query", "results": [{"file_path", "start_line", "end_line", "score", "content"}]}`; `content` is the whole
chunk by default, first N lines with `--max-snippet-lines N`, absent with 0. Default `top_k` is 5 (CLI and MCP).
`find-related FILE LINE` = dense-only neighbours of the chunk at that line, restricted to the same language. Several
paths/URLs are indexed separately and merged (paths prefixed with the repo name). Git URLs are shallow-cloned to a
temp dir. Every search appends a line to `~/.cache/semble/savings.jsonl` (token-savings stats).

### 1.8 Persistence and repeated CLI calls (`cache.py`, `index/index.py`)

- Cache dir: `$SEMBLE_CACHE_LOCATION` or `$XDG_CACHE_HOME/semble` (`~/.cache/semble`), one dir per
  `sha256(resolved path)`, sub-dir `index` (or `index-<content types>`):
  `chunks.json` (every chunk with its full text, orjson), `sparse_index/index.npz` (postings + packed chunk ids),
  `semantic_index/vectors.npy` (f32 [N, 256]) + `arguments.json`, `metadata.json` (model names, chunk size, format
  version 3, and a manifest `{path: {mtime_ns, start, count}}`).
- Every CLI call is a fresh Python process: imports (numpy, scipy, tokenizers, tree-sitter, model2vec), loads both
  models, then `get_validated_cache` re-walks the whole tree (gitignore matching in Python), stats every file and
  compares the set of files and every `mtime_ns` with the manifest. Hit: load all 3 files and the models again, stat
  every file again for token-savings stats. Miss: incremental rebuild (unchanged files reuse chunks, vectors and
  postings; changed files are re-chunked and re-embedded), then the whole index is rewritten after the results are
  printed. There is no daemon; the index is never rebuilt from scratch unless the model, chunk size, content type or
  format version changed.
- Indexing parallelism: the CLI sets `SEMBLE_INDEX_WORKERS=4` (spawned processes chunk files when >= 200 files are
  stale); embedding is batched 1024 chunks at a time in the main process. The Python API defaults to 0 workers.

### 1.9 MCP server (`mcp.py`)

`semble` with no sub-command (or `semble --http --port 8000`) starts an MCP server (needs the `semble[mcp]` extra; not
installed in this uv tool). Tools: `search(query, repo, top_k=5, max_snippet_lines=10, content)` and
`find_related(file_path, line, repo, top_k=5, ...)`; `repo` is a local path, an https git URL, or a list of them. The
model loads in the background at server start. Indexes live in an in-process LRU of 10 entries (optional idle eviction
`SEMBLE_MCP_IDLE_TIMEOUT`), are built in a thread and saved to the disk cache. Before each call a local index is
re-validated (full walk + stat) unless it was built less than 3x its build time ago; on mismatch it is evicted and
rebuilt (incrementally). Multi-repo merges are cached. In MCP mode a warm query costs only the re-validation walk plus
the search (~1 ms on benchmark-sized repos).

## 2. semble's benchmark

Source: [`benchmarks/README.md`](https://github.com/MinishLab/semble/blob/main/benchmarks/README.md), code in
`benchmarks/{data,metrics,run_benchmark,speed_benchmark}.py`, results in `benchmarks/results/*.json`.

- Dataset: 1251 queries over 63 repos pinned by commit (`repos.json`), 19 languages (3 repos each, 9 for Python).
  Categories: semantic 703, architecture 344, symbol 204 (the README says 711/343/204). Queries and labels were
  generated by Claude Sonnet 4.6 and checked by the same model as judge (claim, README). There is no train/test split:
  the ranking constants of section 1.6 are tuned on this same set.
- Annotation format (`annotations/<repo>.json`): a list of
  `{"query", "relevant": [path | {path, start_line, end_line}], "secondary": [...], "category"}`. Paths are relative
  to the repo root; each repo is indexed at its `benchmark_root` (e.g. `src/flask`), median ~0.7 MB, largest
  `zig/lib/std` 16 MB / 669 files. 1.20 targets per query; only 34 of 1496 targets have a line span, so in practice
  it scores file ranking.
- Metrics: binary NDCG@10; a target counts at the rank of the first returned chunk that covers it (path equal or
  `/`-suffix, span overlap when given); ideal DCG uses `min(10, n_targets)`. Headline = mean over the 63 repos. Speed:
  in-process Python, index time without model load, query p50 over 5 runs, one repo per language.
- Claims (benchmarks/README.md, NDCG@10 / index / query p50): semble 0.856 / 121 ms / 0.63 ms; CodeRankEmbed (137M)
  0.839 / 116 s / 16 ms; Shimmer alone 0.731; ColGREP 0.693; zvec-grep 0.670 / 3.4 s / 391 ms; ck 0.642;
  codebase-memory-mcp 0.630; grepai 0.561; probe 0.387; cs 0.200; ripgrep 0.126 / - / 14 ms. Token efficiency: 382
  expected tokens per query vs 46,578 for "ripgrep + read file" (99% fewer).
- Their ripgrep baseline (`benchmarks/tools.py:run_ripgrep_count`) searches the whole query as ONE fixed string
  (`rg --count --ignore-case --fixed-strings "how does dependency injection work"`), which almost never matches. That
  is why it scores 0.126. A plain OR of the query words scores 0.593 (below).

### Reproduction on this machine

Exact commands (from the repo root):

```bash
git clone https://github.com/MinishLab/semble experiments/_data/semble   # 10a08d6, v0.9.1 + 1 doc commit
cd experiments/bench
mise x -- uv run bench.py sync                                           # 63 repos, 1.3 GB
mise x -- uv run bench.py run semble  --out results/semble-full.json      # ~3 min
mise x -- uv run bench.py run ripgrep --out results/ripgrep-full.json
```

| tool | NDCG@10 | recall@10 | MRR@10 | top-1 hit | in-process p50 |
| --- | ---: | ---: | ---: | ---: | ---: |
| semble 0.9.1 (API) | **0.8556** | 0.9653 | 0.8374 | 0.747 | 2.6 ms |
| ripgrep, words OR'ed, files by match count | 0.5926 | 0.8332 | 0.5319 | | 7.6 ms (process) |
| semble claim | 0.856 | | | | 0.63 ms |

The full 1251-query headline is reproduced exactly (their two Shimmer-era result files say 0.8556 and 0.8560). Per
language it matches their table to +-0.001 (e.g. go 0.920, typescript 0.738, haskell 0.716, c 0.761). By category:
semble architecture 0.802, semantic 0.853, symbol 0.956; ripgrep 0.599 / 0.550 / 0.732. The `semble-cli` adapter
gives identical scores to the API on flask + fastapi (0.8249), at ~0.9 s per query instead of ~1 ms.

semble returns 0 relevant files in the top 10 for 18 of 1251 queries; several of those look like label noise (e.g.
"file system event watching with inotify or kqueue" -> semble ranks `unix/kqueue.c`, `unix/linux.c`). The headroom
is in rank order, not recall: recall@10 is 0.965 but the first hit is relevant only 74.7% of the time.

## 3. Cost on this machine (`measure.py`)

Command per directory (medians of 5 runs, 3 for t3code; rg in the same loop as a reference):

```bash
cd experiments/bench
mise x -- uv run ../001-semble/measure.py DIR --runs 5 --query Q1 --query Q2 --query Q3 > ../001-semble/cost-NAME.json
```

The machine was shared with other agents, so read the ratios, not the absolute ms. "CLI build" = first
`semble search` with an empty cache (process start + imports + model load + walk + chunk + embed + save). "CLI warm" =
the same command with the index on disk. "API" = `SembleIndex.from_path` in one Python process (no chunking
workers), then `search(top_k=10)`. RSS = `/usr/bin/time -v` max RSS.

| | fastapi | laravel-framework | zig `lib/std` | t3code |
| --- | ---: | ---: | ---: | ---: |
| files / chunks indexed | 46 / 1,188 | 1,607 / 11,681 | 550 / 26,017 | 30,251 / 380,022 |
| `semble --version` (startup floor) | 296 ms | 340 ms | 344 ms | 425 ms |
| CLI build (cold, no index) | 712 ms | 1,639 ms | 2,313 ms | 31.4 s |
| CLI warm query | 617 ms | 697 ms | 763 ms | 4,399 ms |
| `rg -c -i -F -e w...` same query | 8 ms | 14 ms | 14 ms | 74 ms |
| API: index build (model loaded) | 252 ms | 999 ms | 2,540 ms | 55.2 s |
| API: query p50 after build | 0.7 ms | 4.8 ms | 10.5 ms | 21 ms |
| API warm path: re-validate (walk + stat) | 2 ms | 29 ms | 10 ms | 1,733 ms |
| API warm path: load index from disk | 5 ms | 40 ms | 76 ms | 1,906 ms |
| API: first query after load (lazy init) | 160 ms | 168 ms | 191 ms | 214 ms |
| API: query p50 after load | 0.8 ms | 5.9 ms | 10.1 ms | 36 ms |
| max RSS, CLI build | 213 MB | 324 MB | 517 MB | 5,501 MB |
| max RSS, CLI warm query | 212 MB | 246 MB | 309 MB | 2,023 MB |
| max RSS, rg | 25 MB | 25 MB | 25 MB | 31 MB |
| index on disk | 3.5 MB | 32.7 MB | 72.9 MB | 1,152 MB |
| index bytes per chunk | 3,077 | 2,936 | 2,936 | 3,178 |

Fixed costs per CLI call: Python imports ~220 ms, loading both models ~135 ms, lazy init on the first query
~160-210 ms (lazy initialisation, not profiled further). So a warm CLI query on a 46-file repo is ~600 ms for ~1 ms of
search. On t3code the index is 1.15 GB (`sparse_index/index.npz` 528 MB, `vectors.npy` 389 MB f32, `chunks.json`
287 MB with every chunk's text, `metadata.json` 3.9 MB manifest); a warm CLI call walks and stats 30k files, stats them again, reads
1.2 GB, peaks at 2 GB and takes 4.4 s, 60x ripgrep. The cold build peaks at 5.5 GB (the 4 chunking workers plus the
main process); with ~3 such builds in parallel this 11 GB machine would OOM. In-process query time grows with the
chunk count (0.7 ms at 1.2k chunks, 10 ms at 26k, 21-36 ms at 380k): brute-force dense dot product, sparse postings
and the O(chunks) symbol-definition scan.

What happened on t3code: it completed, no crash, no file-count limit. It indexed 30,251 files including the
vendored `.repos/` trees (18k files, not git-ignored), skipped `node_modules`, and indexed no JSON/Markdown/YAML.

## 4. Weaknesses = openings for neo-grep

1. **Per-call startup.** A CLI call costs 0.3 s before any work and ~0.6 s with a warm index on a tiny repo, 4.4 s on
   t3code. Agents that call the CLI (semble's own AGENTS.md integration does) pay this every query. A Rust binary
   that mmaps a prebuilt index can answer in ~10 ms. Only MCP mode amortises it, and MCP needs a long-lived server.
2. **Index format.** ~3 KB per chunk: f32 vectors (1 KB/chunk, could be int8 or binary + rerank, 4-32x smaller),
   sparse postings as f32 + i32 (could be quantised u8 impacts + compressed doc ids), and a full copy of every chunk's
   text in JSON (redundant: the source is on disk). Not mmap-able: every call parses and copies it all into RAM.
3. **Staleness check = full walk.** Every warm call walks and stats the whole tree in Python (1.7 s on t3code) and any
   change rewrites the whole 1.2 GB index. Opening: incremental per-file segments, git-index/mtime fast path, or a
   watcher.
4. **Memory at scale.** 5.5 GB peak to build 380k chunks, 2 GB to query them. Brute-force dense search over all
   vectors per query (no ANN) and a Python O(chunks) definition scan on symbol queries.
5. **The dense model barely matters on this benchmark.** Their own ablation: Shimmer + rerank 0.850 vs hybrid 0.856
   (+0.006). Most of the gain over raw retrieval (+0.12) is the hand-tuned rerank: path penalties, file-stem boosts,
   definition regexes, file saturation. A lexical index with code-aware ranking may match semble without any
   embedding model; the model is worth keeping only if it wins on a held-out set.
6. **Overfit risk / no held-out set.** Constants (alpha 0.3/0.5, RRF k 60, x3 definition boost, x0.3 test penalty,
   0.3 saturation decay, ...) were tuned on the same 1251 queries they report. neo-grep needs a second, held-out
   evaluation (e.g. own labels on t3code, or SWE-bench file localisation) before we trust a win on this one.
7. **It is a file-ranking benchmark on small subtrees.** 98% of targets are whole files; median indexed dir is
   ~0.7 MB. Nothing measures line-level precision, large monorepos, vendored code or generated files.
8. **Query classes it handles weakly.** Architecture ("how does X work") 0.802 and TypeScript 0.738, Haskell 0.716,
   C 0.761 are the weakest cells. Queries about tests are penalised x0.3 by design. Multi-word code queries
   (`parse_config json`) are treated as natural language. No exact/regex mode: a string literal or error message is
   only found if tokenisation and ranking happen to surface it, and results are top-k only (no exhaustive "all
   usages"). Bag-of-tokens models on both sides: no word order, no call-graph or import context.
9. **Coverage gaps.** Default content is code only (no Markdown, JSON, YAML, TOML, Dockerfile, Makefile, files
   without extension); no binary/minified/generated detection beyond a 1 MB cap; no global gitignore; only 77
   tree-sitter grammars (others fall back to 750-char line windows); `.repos`-style vendored code is indexed.
10. **Side effects.** Every search appends to `~/.cache/semble/savings.jsonl`; the harness runs write there too.

## 5. Files

- `measure.py`: the cost measurement above. `cost-{fastapi,laravel-framework,zig,t3code}.json`: raw output.
- Harness and benchmark data: `experiments/bench/` (see its README).
