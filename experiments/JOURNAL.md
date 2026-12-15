# Experiment journal

One entry per tried method. Read this file before you start an experiment. Do not repeat an entry that is here: build on
it, or state in your entry why you ran it again.

Rules:

- Details, scripts and raw numbers go in `experiments/NNN-topic/README.md`. Only the conclusion goes here.
- Add your entry with one shell append (`cat >> experiments/JOURNAL.md <<'EOF'`), never with a file rewrite: other
  agents append at the same time.
- Entry format:

  ```
  ## NNN-topic — <verdict: ADOPTED | REJECTED | PARKED | BASELINE | RESEARCH>
  - Question: one line.
  - Result: the numbers that decide it (accuracy, speed, memory), with the machine-independent comparison.
  - Decision: what neo-grep does because of it.
  - Details: experiments/NNN-topic/README.md
  ```

- Large downloads (models, datasets, cloned repos) go in `experiments/_data/` or `experiments/_cache/`. Both are
  ignored by git.
- Machine for all numbers unless stated: aarch64 Linux (OrbStack VM), 9 cores, 11 GB RAM, no GPU.
## 006-freshness-cost — ADOPTED
- Question: can an index be checked for freshness on every query without a daemon and read without mmap, and still beat a ripgrep scan?
- Result: t3code (10,415 searchable files, 238 MB): rg full scan 25-30 ms, of which the gitignore walk is 10-13 ms. `stat` of every known file and directory in 9 threads: 1.1 ms. `fs::read` of 64 MB: 8.6 ms; 100 scattered 4 KB `pread`s: 0.03 ms. `ng grep` on ripgrep's crates with no index already equals rg in time, RSS (30 MB) and match counts.
- Decision: freshness = parallel stat of a stored file+directory table (no walk, no daemon). Index files are read with `read_at` on demand behind a dictionary under 1 MB; never load an index whole. Indexed exact query budget: under 5 ms.
- Details: experiments/006-freshness-cost/README.md

## 004-embedding-models-survey — RESEARCH
- Question: which small models, techniques, Rust runtimes and tools can beat semble's accuracy at equal or better speed?
- Result: published numbers only, nothing run here. semble 0.9.1 = blink-code-16M-int8 + Shimmer (static sparse) + RRF + ranking stack: NDCG@10 0.856, index 121 ms, p50 0.63 ms. Its ablation: Shimmer 0.731 raw / 0.850 ranked, blink 0.651 / 0.816, both 0.856 (dense adds +0.006). Transformers cannot encode 35k files in seconds (estimate: 100k chunks at 364 docs/s = ~4.6 min); transformer rerank of 30 chunks costs ~110-330 ms. "Jev" = TypeSafe AI decision model: no embeddings, network API, offline judge/labeller use only.
- Decision: the baseline to beat is current semble, not potion-code-16M + BM25. Try in order: field-aware ranking on a parity port; Shimmer rebuilt from blink-code-16M; MaxSim rerank over static token vectors; retrained static dense model (needs GPU); agent-side identifier expansion. No transformer in the default path.
- Details: experiments/004-embedding-models-survey/README.md

## 001-semble — RESEARCH
- Question: how semble 0.9.1 works, can its benchmark be reproduced here, what it costs, where neo-grep can beat it.
- Result: reproduced the headline exactly: NDCG@10 0.8556 on 1251 queries / 63 repos (claim 0.856), recall@10 0.965,
  MRR@10 0.837, top-1 hit 0.747. An honest ripgrep floor (query words OR'ed, files by match count) scores 0.593; their
  published ripgrep 0.126 searches the whole query as one literal. semble = Shimmer learned-sparse (no IDF, replaced
  BM25) + blink-code-16M-int8 static embeddings (62.5k x 256 int8, mean pool), brute force, RRF k=60 with alpha
  0.3/0.5, then hand-tuned rerank. Their ablation: Shimmer + rerank 0.850 vs full hybrid 0.856, so the dense model adds
  only +0.006. Cost: CLI process floor ~0.3 s, warm CLI query 0.6 s on a 46-file repo, 4.4 s and 2.0 GB RSS on t3code
  (380k chunks), where the cold build takes 31 s and peaks at 5.5 GB; index ~3 KB per chunk (1.15 GB for t3code);
  ripgrep on the same queries: 8-74 ms, 25-31 MB. 98% of targets are whole files on small subtrees (median 0.7 MB);
  the rerank constants are tuned on the test set.
- Decision: score neo-grep with experiments/bench (`uv run bench.py run neo-grep`, stub calls `ng search --json -k K`)
  against semble 0.8556 and the 0.593 grep floor. Target a lexical-first design with code-aware rerank, an mmap-able
  compact index and ~10 ms per CLI call; keep a dense model only if it wins on a held-out set, which we still need to
  build (the semble set alone invites overfitting).
- Details: experiments/001-semble/README.md, experiments/bench/README.md

## 005-t3code-evalset — RESEARCH
- Question: what labeled query set measures search accuracy on a large real repo (t3code @ 1b86da638c, 35k files, 24k of them vendored in `.repos/`)?
- Result: 240 queries, 40 per class (nl-code, nl-ident, symbol, docs, config-error, cross-lang-misc), 392 relevant spans (294 grade 2) over 264 files, targets drawn by seeded stratified sampling; 30 ripgrep 16 exact-count checks and 15 ast-grep 0.51 structural-count checks. `validate.py --recompute` passes. No tool was ranked yet.
- Decision: use it as the accuracy benchmark on a large repo; score a hit by overlap with a span, not by start line. Known bias: one LLM read each target and wrote its query (comment vocabulary leaks in), single annotator, `.tsx` under-represented, only 4 typo/abbreviation queries.
- Details: experiments/005-t3code-evalset/README.md

## 002-zvec-grep — RESEARCH
- Question: what does zvec-grep (zg v0.3.1, Rust) index and how, and what does it cost and return on t3code?
- Result: tree-sitter symbol entities (+ gap chunks, 3,600/540-char fragments) with signature/scope/doc headers; local
  default potion-code-16m-v2 (Model2Vec static, 256-dim, mean pool) in FP16 HNSW (M 50, ef_c 500) inside zvec, plus
  zvec FTS (jieba + lowercase, no identifier split in v0.3.1); hybrid = FTS + vector, RRF k=60 over entities, then
  rule ranking (symbol/definition/path bonuses, test/dep penalties, per-file decay); no learned reranker. Whole t3code
  indexed: 9,778 files, 172k entities, 153 s, 2.14 GB peak RSS, 1,003 MiB index (6.4x the text). Direct CLI query
  0.78-0.80 s warm, 0.87 s page-cache-evicted, 0.6 GB RSS (search itself 72 ms, the rest is index open); server mode
  14-24 ms with a 912 MiB daemon. One-line edit: 12.6 s, ~1 GiB rewritten. Hand P@5 on 10 queries ~0.50; misses an
  exact identifier inside camelCase (`ProviderService`: 0/5, rg finds all 5 in 21 ms) and ranks one-line getters and
  constants high. Published wins (-47 % tokens, -59 % tool calls, +1.5 pp judge on SWE-QA) use the remote Qwen3.7
  embedding API, not the local model.
- Decision: copy the entity model (symbol headers, gap chunks), adaptive recall, RRF over entities, cheap rule ranking
  and size+mtime+hash change detection; beat it on open cost (mmap index, no collection load, < 30 ms CLI without a
  daemon), index size (no second text copy, no HNSW for ~172k static vectors), incremental cost proportional to the
  edit, and identifier-aware tokens with a penalty for trivial entities.
- Details: experiments/002-zvec-grep/README.md

## 003-exact-structural-baselines — BASELINE
- Question: what speed and memory must neo-grep beat for exact (rg) and structural (ast-grep) search on t3code?
- Result: 31 rg queries + 17 ast-grep patterns/rules with fixed result hashes (queries.tsv, run.sh). rg 16, warm, 10k
  files: 17-35 ms wall / 80-125 ms CPU / 30-50 MiB for literals, 11 ms for the walk alone, 57-90 ms with -j1
  (~2.2 GB/s per core); worst rg: `\p{Cyrillic}+` 364 ms CPU, `--hidden` 62 ms. ast-grep 0.51: 0.95-2.1 s wall,
  8-13 s CPU, 160-180 MiB for every TS pattern or rule, selective or not (same literal: 1,070 ms vs rg 22 ms). Cause
  in the source: ast-grep parses every file of the language before its fixed-string check; rule mode has no text
  prefilter. All five library crates (grep-searcher 0.1.18, grep-regex 0.1.15, ignore 0.4.35, ast-grep-core/-language
  0.51.4) need no unsafe in the caller (only the optional MmapChoice::auto is unsafe). Wall times of sub-100 ms
  queries vary up to 3x under the shared load; CPU time is stable.
- Decision: neo-grep checks a pattern's literal leaves with memmem before parsing (~50x on selective patterns with no
  index), adds an n-gram index for rare literals and extractable regexes, a per-file node-kind bitset for kind-only
  rules, and keeps a full rg-speed scan path for common tokens and literal-free regexes. Check identity with
  `NG_RG=ng NG_SG="ng ast" ./run.sh` (`same` column).
- Details: experiments/003-exact-structural-baselines/README.md

## 011-rust-semble-port — ADOPTED
- Question: can `ng search` reproduce semble 0.9.1's ranking in Rust, and what does it cost with no index on disk?
- Result: NDCG@10 0.8551 vs 0.8556 on 1251 queries / 63 repos, recall@10 equal (0.9653). Chunks and token ids identical
  on 61 repos, final scores within 1e-12 given semble's candidate order; the 2 queries whose NDCG differs are ties in
  numpy's sort order. Back to back on a loaded machine, semble -> ng: in-process build 375 -> 39 ms (fastapi),
  2,668 -> 240 ms (laravel), 5,024 -> 603 ms (zig std); a CLI call that builds everything 45 / 320 / 698 ms vs 1.5-1.7 s
  for semble with a warm index; RSS 47-201 MB vs 211-517 MB. Fixed start cost 1.1 ms CPU. t3code: 5.4-10 s, 2.06 GB.
  Tree-sitter parsing is about 65% of the build CPU.
- Decision: this is the base for ranking experiments; models are flat tables inside the binary, no model2vec-rs. The
  grammars must be compiled with `-fno-strict-aliasing` (gcc 15 -O3 otherwise corrupts the heap in tree-sitter-haskell).
  Next: store the index, since the rebuild is the whole cost of a call.
- Details: experiments/011-rust-semble-port/README.md
