# 002 — zvec-grep (zg): spec, measurements, weaknesses

Subject: [zvec-ai/zvec-grep](https://github.com/zvec-ai/zvec-grep), release **v0.3.1** (npm `@zvec/zvec-grep@0.3.1`,
2026-11-18). The source was read at tag `v0.3.1`; `main` at `1aa0077` (2026-12-14) is 52k changed lines ahead in
`rust/crates`, and the notable later change is listed in the spec. The repository also contains the legacy TypeScript
implementation (`src/`, npm 0.2.x). The released product is the Rust workspace in `rust/`.

Machine: aarch64 Linux (OrbStack VM), 9 cores, 11 GB RAM, no GPU. Other agents used the machine during the runs.
Every number below is a median of 10 hyperfine runs after 2 warmups, unless marked as a single run.

## 1. Spec (enough to reimplement the ideas)

### Process and packaging

- Native Rust binary `zg` (57 MB) plus `libzvec_c_api.so` (35 MB, the zvec C++ engine) and `libonnxruntime.so` (17 MB).
  The install is 106 MB on linux-arm64. Optional llama.cpp/CUDA plugins are separate packages.
- Two modes. **Direct**: every CLI call opens the index, answers, exits. **Server**: a resident daemon on
  `127.0.0.1:7999` serves CLI, HTTP and MCP clients, keeps indexes and models loaded, and runs file watchers with
  background refresh. `--mode auto` uses the daemon when it runs.
- `unsafe_code = "deny"` in the workspace. The unsafe code sits in the zvec, ort and llama bindings.

### What is indexed

- Workspace = directory with `.zvec-grep/` (the index lives **inside the source tree**; there is no option to put it
  elsewhere, issue #146). Scan: `ignore` crate rules (`.gitignore`, hidden files excluded, no symlinks, nested Git
  repositories traversed), binary files skipped, images skipped. There is no default size limit, but 1 file of
  t3code was skipped as `too_large`.
- Formats: code (C, C++, Go, Java, JS, PHP, Python, Rust, TS, TSX through tree-sitter 0.27; Vue/Svelte `<script>`
  blocks), Markdown (heading sections), plain text, data files (JSON, YAML: plain-text chunks), PDF (liteparse +
  PDFium).
- Change detection: (size, mtime) equal → unchanged; otherwise SHA-256 of the content is compared, so a `git checkout`
  that only touches mtimes re-hashes but does not re-embed. A changed file is deleted by `file_id` and fully
  re-extracted.

### Chunking (entities and fragments)

- Code: one tree-sitter parse per file. Every symbol becomes an **entity**: function, class, interface, enum, alias,
  module, top-level value (TS `const`), methods inside classes. Metadata: `symbol_name`, `symbol_type`, `scope`
  (breadcrumb, e.g. `Class::method`), `signature` (declaration without body, comments and attributes stripped),
  `documentation` (doc comments), arity, exported flag. Source between symbols becomes anonymous "gap" entities, so
  every byte is searchable.
- An entity longer than the budget is split into **fragments**: max 3,600 UTF-16 code units, 540 overlap, cut at a
  newline if one lies in the last 30 % of the window. The budget is reduced by the length of the metadata header.
  Markdown and text use the same 3,600/540 numbers.
- t3code: 9,778 files → 171,910 entities (17.6 per file). zvec-grep: 1,118 files → 16,273 entities.

### Text sent to each index

- **Embedding input** per fragment: header lines `symbol: <type> <name>`, `scope: …`, `signature: …`, `doc: …`, then
  the fragment source.
- **FTS text** per fragment: symbol name, scope, signature, documentation, then the fragment source.

### Embedding models

- Default for a code-dominant workspace (≥ 60 % code bytes, files capped at 64 KiB in the estimate):
  **`local/potion-code-16m-v2`** = [minishlab/potion-code-16M-v2](https://huggingface.co/minishlab/potion-code-16M-v2),
  a Model2Vec **static** embedding: tokenizer → token-ID lookup in a 256-dim table (31 MB safetensors) → mean over
  tokens (unknown tokens dropped, max 1,024 tokens, longer input truncated) → L2 normalise. Cosine metric. Runs locally
  on CPU in-process; no neural network runs at query or index time. Batch 256, 2 concurrent batches.
- Default for text-dominant workspaces: `local/bekko-256-int8` (256 dims, ONNX).
- Other choices (one model per workspace): MiniLM-L6 (384), bge-small-en-v1.5 (384), multilingual-e5-small (384),
  jina-embeddings-v2-base-code (768, 8k), nomic-embed-text-v1.5 (768), gte-modernbert-base (768), embeddinggemma-300m
  and qwen3-embedding-0.6b (llama.cpp GGUF), potion-retrieval-32m (512), potion-multilingual-128m (256), and remote
  Qwen APIs (`qwen/qwen3.7-text-embedding` 1024 dims, `text-embedding-v4`, `qwen3-vl-embedding`). Remote models
  need consent per workspace.
- **The published agent benchmarks use the remote Qwen3.7 Text Embedding API, not the local default.**

### Storage (zvec 0.9 via `zvec-rust`)

Collections under `.zvec-grep/index/`: `files`, `directories`, `entities` (entity records **including the full source
text**), `fragments_<model-hash>` (the search projection), optional `graph` (call graph, off by default).
`fragments` schema per row:

| Field | Type | Index |
| --- | --- | --- |
| `file_id` (u32), `entity_id`, `document_id` | scalar | inverted |
| `file_name`, `ancestor_directory_ids`, metadata fields (`symbol_name` hashed, `symbol_type`, …) | scalar | inverted / wildcard |
| `text` | string | **FTS**: tokenizer `jieba`, filter `lowercase` (v0.3.1) |
| `embedding` | **FP16** vector, dim 256 | **HNSW, M = 50, ef_construction = 500**, cosine; query `ef` = zvec default 300 |

- Writes go in batches of 1,024 rows, then `optimize()` builds/merges segments (HNSW build) — 38 s of the 184 s
  t3code rebuild.
- `main` after v0.3.1 (#508, 2026-12-11): code-dominant workspaces get a `code` FTS filter that splits camelCase and
  snake_case identifiers before lowercasing. v0.3.1 does **not** split identifiers.

### Query pipeline (`zg "<query>"`)

1. Routing: a single path-shaped word (`auth.ts`) first matches file names, then literal text. Otherwise the
   positional words form one **hybrid** group = an FTS route and a vector route with the same text. `--fts`,
   `--vector`, `--hybrid` add separate groups; `--fuse` merges groups.
2. Query embedding with the same model (49 ms for potion-code, includes model load).
3. **Adaptive recall**: each route asks zvec for top-`depth` fragments, depth 200 → ×2 → max 2,000, until the
   distinct entity pool ≥ max(5 × limit, 50) or a route returns fewer rows than asked. Optional `--prefer-symbol`
   adds an FTS route filtered to exact `symbol_name`.
4. **Fusion**: fragments roll up to entities; per route the entity keeps its best rank; score = Σ 1/(60 + rank) (RRF,
   k = 60).
5. Load every candidate entity (content + metadata) from `entities`.
6. **Rule ranking** (no learned reranker; a reranker interface exists but is unused):
   normalised RRF + capped (1.25) bonuses: exact/qualified symbol-name match, definition intent (0.85 for a bare
   symbol query, 0.40 for one identifier inside a longer query, 0.10 for several), path affinity of query terms to the
   file stem and two nearest directories (≤ 0.35); multiplied by path-role factors: tests 0.65, dependencies 0.60,
   examples 0.75, generated 0.55 (waived when the query asks for them); +≤ 0.15 file support from up to two other
   definitions in the same file. Greedy selection with a per-file factor 1/(1 + 0.5 × already selected).
7. Output `limit` (default 7) hits.

### Lexical-only path

`zg --rg …` embeds the `grep`/`ignore` crates (ripgrep's libraries, `--engine default`, no PCRE2) with ripgrep's
flags; it needs no index. On t3code `zg --rg -F ProviderService` took 27 ms vs `rg` 21 ms.

### CLI surface and output

`zg <query>`, `--fts`, `--vector`, `--hybrid`, `--fuse`, `--rg`, `--callers/--callees` (graph), `--index`
(`--rebuild`, `--drop`, `--embedding`, scan rules `-g/-t/--hidden/--max-filesize/…`), `--status`, `--server
on|off`, `--install` (agent integrations), MCP over HTTP or stdio. Filters: `-g`, `-t`, `--category`,
`--modified-after/before`, `--symbol-type`. **No JSON output on the CLI** (`--json` is rejected; MCP returns
structured results). Text output, `--preview none|short|full|detail`:

```text
#1 apps/server/src/terminal/NodePtyAdapter.ts:270-272
270	resize(cols: number, rows: number): void {
```

`detail` adds symbol/heading metadata, outlines and file grouping; `--trace` adds per-hit ranks and scores.

## 2. Measurements

Commands (index copy, so `~/proj/work/t3code` stays untouched; ZVEC_GREP_HOME and the model cache in `_data/`):

```sh
git clone --no-hardlinks ~/proj/work/t3code experiments/_data/t3code-zg      # HEAD 1b86da6
. experiments/_data/zgenv.sh   # ZG=…/zg, ZVEC_GREP_HOME, ZVEC_GREP_MODEL_CACHE, ZVEC_GREP_MODE=direct
/usr/bin/time -v $ZG --index . --color never
hyperfine -N --warmup 2 --runs 10 "$ZG '<query>' --limit 5 --preview none --color never"
python3 -I experiments/002-zvec-grep/evict.py <zg install> <model cache> .zvec-grep   # cold runs
```

Raw output in [`results/`](results/); [`hfsum.py`](hfsum.py) prints the tables from the hyperfine JSON.

### Index build

| Corpus | Files indexed (text MB) | Entities | Wall | CPU (user+sys) | Peak RSS | Index on disk |
| --- | --- | --- | --- | --- | --- | --- |
| t3code, whole repo (first build) | 9,778 (≈ 156) | 171,910 | **153 s** | 333 s | **2.14 GB** | **1,003 MiB** |
| t3code, `--rebuild --debug` | 9,778 | 171,910 | 184 s | 371 s | 2.12 GB | 1,003 MiB |
| zvec-grep source, `--rebuild` | 1,118 (13.7) | 16,273 | 19.9 s | 27.7 s | 1.16 GB | 111 MiB |

- The whole t3code repo (35k tracked files; 9,778 indexable after `.gitignore` and hidden `.repos/`) indexed without
  failures; no fallback to a subdirectory was needed.
- Stage times of the t3code rebuild (summed over workers): prepare/extract 27 s, embedding 125 s, commit 95 s,
  optimize 38 s. The stages overlap across workers, so they do not add up to the wall time; a static-model lookup by
  itself costs far less than 125 s, so the embedding stage includes waiting on the pipeline (not profiled further).
- Index size ≈ 6.4× the indexed text (1,003 MiB / 156 MB): `fragments` 735 MiB (text + FTS postings + FP16 vectors +
  HNSW M = 50 graph), `entities` 258 MiB (second copy of the source), `files` 11 MiB.

### Incremental update (t3code, single runs)

| Change | Wall | CPU | Peak RSS | Written |
| --- | --- | --- | --- | --- |
| No change (`zg --index`) | 0.84 s | 0.77 s | 412 MB | 2 MB |
| 1 line appended to one file | **12.6 s** | 19.8 s | 1.46 GB | **≈ 1.0 GiB** |
| Revert that line | 12.6 s | 19.5 s | 1.48 GB | ≈ 1.0 GiB |

A one-line edit rewrites about the whole index (optimize step); the issue is known upstream (#108: 15 MiB written for
a 24-byte edit in a one-file workspace).

### Query latency, t3code (direct mode = new process per query)

| Query | Wall median | Wall min | CPU | Peak RSS |
| --- | --- | --- | --- | --- |
| 10 hybrid queries (range of medians) | **779–798 ms** | 771–785 ms | 873–892 ms | **578–659 MiB** |
| `--fts` only (Q1) | 732 ms | 720 ms | 824 ms | 409 MiB |
| `--vector` only (Q1) | 779 ms | 769 ms | 871 ms | 620 MiB |
| Cold: page cache of binary, libs, model, index evicted (9 runs, 3 queries) | 0.86–1.07 s (median 0.87 s) | | 0.93–1.18 s | 611–653 MiB |
| First query after the index build (single run) | 2.85 s | | | 653 MiB |
| `zg --version` | 3 ms | | | 26 MiB |

`--debug` shows where the time goes for one query: search itself 72 ms (query embedding 49, recall 10, load 12,
ranking 1); the other ≈ 710 ms is opening the zvec collections. The evictions used `posix_fadvise(DONTNEED)`; the VM
host still caches the files (≈ 120 major faults per run), so "cold" is an optimistic lower bound.

Server mode (daemon resident, `--mode server --refresh off`): **14–24 ms** per query, client 52 MiB; the daemon held
**912 MiB RSS** for the t3code workspace.

zvec-grep source tree (direct mode): 479–498 ms per query, 488–493 MiB peak RSS.

### Relevance by hand (t3code, top 5, default hybrid)

Relevant = the hit is code (or a doc section) that answers the question. Checked against `rg` for the real locations.

| # | Query | Relevant in top 5 | Failure |
| --- | --- | --- | --- |
| 1 | where is the websocket connection to the server established | 1 (+1 doc) | #1 `DROPPED_REQUEST_HEADERS` set, #2 error-pattern list, #4 server README title. Missed `apps/server/src/ws.ts`, `apps/mobile-nitro/src/platform/webSocketConnection.ts` |
| 2 | how is a codex provider session started | 0.5 | Docs setup page, a provider-name array, an unrelated approval callback, a constant. Missed `thread/start` in `CodexAdapterV2.ts:8941` (9k-line file) |
| 3 | `ProviderService` (exact identifier) | **0** | The token occurs only inside `SourceControlProviderService` and a path string; jieba keeps `sourcecontrolproviderservice` as one token, so FTS cannot match; vector returns other `Provider*Service` names. `rg -F` finds all 5 lines in 21 ms |
| 4 | create a git worktree for a thread | 2 | #1 a 400-line React hook, #4 an eval NDJSON line. Missed `GitManager.ts`, `HandoffGit.ts`, `TaskFolders.ts` (`git worktree add`) |
| 5 | terminal resize handling | 4 | #3 an error `get message()` getter |
| 6 | parse JSON-RPC messages from the codex app server | **0** | #1 and #2 are one-line `override get message()` getters, #3 a transcript fixture. Missed `packages/effect-codex-app-server/src/protocol.ts` |
| 7 | keyboard shortcut keybinding configuration | 5 | — |
| 8 | sqlite database migrations | 2 | Two log-message constants and an error getter fill 3 slots |
| 9 | retry with exponential backoff | 5 | (all are lexical `Schedule.exponential` / `BACKOFF` hits) |
| 10 | upload image attachments from the chat composer | 5 | — |

**Precision@5 ≈ 0.50** (25 / 50, half points for partial hits). Failure patterns: (a) tiny entities (one-line getters such as `get message()`,
constants) win on both routes because short texts have high BM25 and a static-embedding mean dominated by one word;
(b) exact identifiers inside longer camelCase names are invisible to FTS in v0.3.1; (c) huge files/entities are
under-ranked; (d) docs and fixtures compete with code. On zvec-grep's own tree, 4 queries: Rust unit tests in the
same `.rs` file ranked #1 twice (path-based test penalty does not see `mod tests`), and "where is the hnsw index
configured" missed `storage/fragments/mod.rs` (0/5).

## 3. Published claims and benchmarks

- README benchmark chart ([README](https://github.com/zvec-ai/zvec-grep#benchmarks),
  [benchmarks/README.md](https://github.com/zvec-ai/zvec-grep/blob/main/benchmarks/README.md)), paired agent runs with
  and without zg, **remote Qwen3.7 Text Embedding**:
  - SWE-QA-Bench, 20 tasks, 11 repositories, 3 runs/profile, Claude Code + Claude Opus 5 (high): judge score
    80.42 → 81.92 (+1.50 pp), input tokens 559K → 294K (−47.3 %), tool calls 23.42 → 9.70 (−58.6 %), agent time
    127.5 s → 79.7 s (−37.5 %).
  - BrowseComp-Plus, 80 cases, 100,195 documents, 2 trials/profile, Codex gpt-5.6-sol (medium): accuracy
    98.67 % → 99.00 %, input tokens −37.56 %, tool calls −43.52 %, agent time −38.58 %.
  - Case studies on Pylint, Matplotlib and Django (judge score, tokens, tool calls, time; image only).
- Retrieval-only suite (SWE-QA20, BEIR, DuRetrieval, Quarry, AACR, ViDoRe v3) runs in CI per PR; no absolute
  numbers are published in the repository.
- Claims: "unifies ripgrep, BM25, and vector search behind one local-first interface"; "less searching, less
  context".
- The gain is shown for agent answers with a remote 1024-dim model. No published number covers the local default
  model, index cost, latency or memory.

## 4. Weaknesses (measured or from the issue tracker)

1. Direct-mode latency ≈ 0.8 s per query on a 10k-file repo, almost all of it index open; a fast CLI needs the
   daemon (912 MiB resident).
2. Memory: 2.1 GB peak to index t3code, 0.6 GB per direct query.
3. Index 6.4× the source, stored inside the source tree, with two copies of the text (issue #65).
4. Write amplification: a one-line edit takes 12.6 s and rewrites ≈ 1 GiB (issue #108); daemon memory grows after
   repeated refreshes (issue #527).
5. Precision@5 ≈ 0.50 by hand on t3code with the local default model; exact identifiers inside camelCase are missed
   (fixed on `main` by the `code` filter, not released). Open issues #403 and #56 report code-retrieval misses.
6. HNSW M = 50 / ef_construction = 500 on a 256-dim static model is costly to build and adds little: the static
   embedding is the quality limit, not the ANN recall.
7. No JSON output on the CLI; no structural (AST pattern) search, only symbol metadata filters and an optional call
   graph.
8. Heavy install: 106 MB of binaries plus 31 MB model; ONNX Runtime and zvec C++ libraries ship even for the static
   model.

## 5. What neo-grep takes from it

- Worth copying: symbol entities with signature/scope/doc headers for both FTS and embeddings; gap chunks so every
  byte is covered; adaptive recall depth; RRF over entities; cheap rule ranking (definition bonus, path affinity,
  test/dependency penalties, per-file diversity); size+mtime then content-hash change detection.
- To beat: open cost (aim for mmap-able index, no collection load: < 30 ms per CLI query without a daemon), index
  size (no duplicate text, no FP16 HNSW for 172k vectors — a flat or IVF scan over 256-dim int8 vectors is ~44 MB and
  milliseconds), incremental update proportional to the change, identifier-aware tokenisation, and a penalty for
  trivial entities.
