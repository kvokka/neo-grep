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

## 010-t3code-eval — BASELINE
- Question: how accurate are semble, zvec-grep and ripgrep on the t3code query set at file and at span level, and why do they miss?
- Result (no `.repos/`, NDCG@10 file / span, lines in the top 5): semble default .527 / .438 / 78; semble
  `--content all` .647 / .549 / 74; zvec-grep whole entities .642 / .569 / 804, the lines it prints .642 / .535 / 36;
  ripgrep OR-of-words .088 at file level. `symbol` and `nl-ident` are near the ceiling (file .89-.99), `nl-code` is at .15 span NDCG for
  both. Misses of 240: semble all 62 (30 right file but wrong lines, 13 outranked, 12 vocabulary gap, 4 not indexed),
  zvec-grep 69 (19 vocabulary, 16 outranked, 15 wrong lines, 15 not indexed: hidden files).
- Decision: target span NDCG@10 > 0.57 at ≤ 75 returned lines in the top 5, and report `r100L` (span recall in the
  first 100 returned lines). Index markdown, yaml, json and hidden tracked files by default. Score with
  `uv run t3.py run neo-grep`.
- Details: experiments/010-t3code-eval/README.md, experiments/bench/README.md

## 009-dense — REJECTED (chunk vectors in the default index); PARKED (static MaxSim)
- Question: is semble's dense branch worth its cost, is there a better small static model or quantisation, does MaxSim over static token vectors pay, how much can any reranker still gain?
- Result (NDCG@10 dev / test / all 63; intervals are 95%): hybrid .8661 / .8365 / .8557, sparse-only .8539 / .8423 / .8498: dense adds
  +.006 [-.007, +.019], all of it on queries with under 75% word overlap (+.055 on the 44 lowest); on t3code it adds -.004 file / -.008 span and
  loses on `nl-code`. No static model beats blink-code-16M-int8 (potion-code-v2 +.002, all general-English models -.010 to -.019). Sign bits + int8
  top 512 lose nothing: 380k chunks in 1.4 ms vs 4.4 ms, 1 thread. MaxSim as third RRF list +.005 [-.004, +.016], of which +.004 is plain IDF on exact tokens.
  MaxSim on the sparse top 200 with no chunk vectors: .8628 / .8416 / .8554, equal to the hybrid; on t3code +.018 [+.009, +.028] file, +.011
  [+.005, +.017] span over sparse-only, for 0.57 ms per query, 110 B per chunk, 16 MB table. Ceiling: oracle top 32 .964 (fused) / .992 (after the stack), but
  Jev as judge gains at most +.018 on 150 dev queries; TinyBERT-L2, ettin-17m, LateOn-edge take 178-1207 ms per query and hurt if used alone.
- Decision: no chunk vectors by default. Add IDF on exact tokens to the lexical branch first, then re-test static MaxSim (sparse top 200, RRF weight 0.2) on
  top of 008. No transformer reranker. Expect about +.02 at most from any reranker on this set; differences under .01 are noise here.
- Details: experiments/009-dense/README.md

## 007-ranking — RESEARCH
- Question: how much of the ordering headroom can cheap features recover over semble's hand-set rerank, and does it hold on held-out data?
- Result: a 14-feature linear score over files (then best chunk per file) on semble's own candidates and models. NDCG@10
  dev 0.866 -> 0.901 (held-out folds), test 0.836 -> 0.886 (+0.050, 95% interval +0.022 to +0.082), all 63 repos
  0.856 -> 0.898, first result relevant 74.6% -> 81.2%. t3code queries from 005 (197 with indexed targets, unseen by both
  tools): 0.507 -> 0.543 (+0.036, +0.010 to +0.063). Survives everywhere: full definition index for exact names, blink
  vectors per file and per path. Benchmark only: "name words the query does not explain" (the largest gain there, nothing
  on t3code). No gain: re-tuned semble constants (+0.003 on test), import hop, ordered names, boosted trees (below
  linear), more than about 14 features. No evidence: test/docs intent gates, position in file (labels cannot judge
  them). Retrieval is not the limit on the benchmark: recall of the 50 + 50 pool is 0.988. On t3code the wrong chunk in
  the right file costs 0.15 NDCG, and paraphrase-only queries stay near 0.11 for both tools. Estimated cost 10 to 80 us
  per query, not measured in Rust.
- Decision: port this recipe instead of semble's boosts (weights in 007-ranking/model.json). It needs 2 file vectors, a
  definition-name table with word postings, and word-to-chunk postings. Do not spend more time on file-level rerank
  features. Next: choice of chunk inside a file, and paraphrase queries, both judged on span labels.
- Details: experiments/007-ranking/README.md
## 015-exact-path-fixes — ADOPTED
- Question: can the index answer exactly what ripgrep prints, on any tree and after any change, without a daemon?
- Result: 21 confirmed defects of review 014 are fixed or fall back to the walk. 0 differences from rg 16.0.0 in 207
  argument lists, 480 comparisons after edits, 24,000 fuzzed comparisons (8,677 answered by the index) and 126 on
  t3code. `-t`, `-T` and `-g` are exact on the index, because it also records hidden and ignored files. Speed was not
  measured.
- Decision: the file list depends on every rule input (ignore files, `.git`, `.jj`, worktree and global excludes), and
  any doubt means a walk and a rebuild. Every part of the index has a checksum. `tests/oracle.rs` is the contract: a
  new flag needs a line there. Still a walk: `-g 'dir/**'` above a skipped directory, `--hidden`, `-u`, file arguments.
- Details: experiments/015-exact-path-fixes/README.md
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

## 008-lexical — ADOPTED (code-aware BM25F, no model, replaces Shimmer as the sparse generator)
- Question: what is the best lexical candidate generator, and can Shimmer be beaten or rebuilt for code?
- Result (NDCG@10, recipe vs Shimmer): semble raw dev .793 / .734, test .754 / .731, all .780 / .733 (+.047 [+.027, +.067]); under semble's
  fusion + rerank dev .881 / .867, test .856 / .838 (+.019 [+.001, +.036]), all .872 / .857. Without any dense model + rerank: .864, equal to full
  semble (.857). t3code raw file / span: t3-test .711 / .607 vs .674 / .578 (+.037 [-.010, +.086] / +.029 [-.022, +.080], not proven alone).
  53 postings and about 193 B per chunk vs 136 postings; half the postings read. Symbols .99 vs .78, but docs queries .69 vs .86: Shimmer is
  still better there. A recipe tuned on semble's repos only scored higher there (test .791 / .867) and LOST to Shimmer on t3code (.635 vs .672).
  Shimmer = norms + 15 neighbours of blink-8M (rebuilt exactly); tables from blink-code / potion-code do not help and cost 3-5x the postings.
  Corpus IDF, camel split and exact terms for out-of-vocabulary words on Shimmer: no gain. semble's old BM25 equals Shimmer after the rerank (-.002).
- Decision: port the recipe (camel/snake/digit parts + Porter2 + joined neighbours; fields name 6, comment 1.5, code 1; path as a separate weak
  per-file term; k1 .45; fixed average lengths, so postings never depend on other chunks; u8 weights). Typos: edit distance to the dictionary, only
  for words with zero df (.652 -> .744 dev, .603 -> .694 test, clean queries unchanged). Tune on both sets from now on, never on semble's alone.
  Open: docs queries (adding Shimmer by score sum gives .79), and 007's rerank must be refitted on this generator.
- Details: experiments/008-lexical/README.md

## 012-chunking — ADOPTED
- Question: which chunking gives the best span accuracy per returned line (semble's pipeline, only chunker and file filter replaced)?
- Result: symbol chunks of at most 750 bytes + header with enclosing signatures and `kind name` + markdown sections at
  500 bytes: span NDCG@10 .606 vs .551 for semble's chunks (+0.055, 95% CI +0.027..+0.084), recall in the first 100
  returned lines .670 vs .621, 51 vs 74 lines in the top 5. Public dev split unchanged (.868 vs .866). Size alone does
  not help (semble's chunks at 500 bytes: .528). Whole entities as in zvec-grep: .586 but 153 lines, and the lowest dev score (.858).
  No gain from: comment blocks as own chunks, doc comment in the header, joining tiny definitions at 0-400 bytes,
  tree-sitter for data files. 1.5x the chunks of semble. `nl-code` stays at or below .21 in every variant.
- Decision: implement `final-pack200` (MAX 750, MD_MAX 500, PACK 200) as specified in the README; store kind and name
  as fields. Repeat the size sweep once neo-grep's own ranking stands; try returning the enclosing definition to raise
  the share of the answer that is returned.
- Details: experiments/012-chunking/README.md
## 013-structural-prefilter — ADOPTED
- Question: can structural search return exactly what ast-grep returns without parsing every file?
- Result: `ng ast` = ast-grep's crates behind a literal condition derived from the pattern or rule. 222 queries on t3code
  and 191 on a fixture tree: no difference from ast-grep 0.51.3 in matches, meta-variables and exit codes. Wall / CPU gain
  with the index: rare call 66x / 154x, rare import 37x / 90x, rare rule 13x / 45x, 1.2x to 4.2x on queries whose words
  are common, never slower; without the index 30x, 34x and 17x on the same three. The 20x gate fails for `throw new
  Error($A)`, `Effect.fail(new $E())`, `useEffect($F, [])` and `$A === $A`: parsing is 92 % of the CPU time, and an
  oracle that opens only files with a match gives 5.5x, 4x and 7x on the first three. Peak RSS is 4 to 10 % above
  ast-grep on six broad queries. A stored node-kind set per file gains 1.1x and 1.0x on the kind-only and literal-free
  queries.
- Decision: literals only, no kind index. A token counts as text only when the grammar proves it: tree-sitter invents
  MISSING tokens, ast-grep skips ERROR nodes, and a NUL byte ends a string. Next: one "has no ERROR node" bit per file
  makes the order of the tokens usable, which selects nearly what the oracle selects (2.4x to 5x fewer bytes).
- Details: experiments/013-structural-prefilter/README.md

## 013-structural-prefilter, one grammar set — ADOPTED
- Question: can `ng search` and `ng ast` share one set of tree-sitter grammars, and what does semble's chunk parity cost to give up?
- Result: two versions of a grammar export one C symbol and the linker silently keeps one: `ng ast` parsed Kotlin and
  Haskell wrongly. With ast-grep's grammars for both: NDCG@10 0.8562 (0.8551 with semble's), recall@10 equal, 18 of 19
  languages unchanged; Kotlin +0.024 from 5 queries whose chunk borders moved, which is luck, not a method. Chunks still
  equal semble's on 50 of 63 repos. `ng ast` = ast-grep on 17 + 15 t3code queries and on Kotlin, Haskell, Scala, PHP and
  Swift repos. Binary 60.5 MB without `ng ast`, 66.8 MB with it. CPU time of `ng search` -19 % to +4 %.
- Decision: the only grammars are those of ast-grep-language, at the versions of ast-grep's lock file. CMake and ERB lost
  theirs and are cut by lines; Starlark uses Python's. Never add a grammar crate that ast-grep-language already brings.
  `-fno-strict-aliasing` stays: six of its scanners have the same bug that crashed the old Haskell grammar.
- Details: experiments/013-structural-prefilter/README.md, "One grammar set"
## 016-semantic-index — ADOPTED
- Question: can `ng search` answer from an index on disk, with the results of the in-memory pipeline, in milliseconds?
- Result: t3code without `.repos/` (9,200 files, 169k chunks), load 12: 8.0 ms min / 9.7 ms median wall, 26 ms CPU, 41 MB,
  against 5.2 s and 925 MB in memory. With `.repos/` (30k files, 380k chunks): 18.7 / 23.5 ms, 70 ms CPU, 55 MB, against
  8.3 s and 2.0 GB; the target of 15 ms is missed there, `lstat` of 40k paths is half of the CPU time. Right after an
  edit of a 15 KB file: +2 ms. Cold build 7.5 s and 379 MB, 64% of it tree-sitter parsing. Index 552 MB (postings 319, rows 196,
  codes 26). Output byte for byte equal on 1251 of 1251 benchmark queries and 479 of 480 t3code queries at k=10; gate 0.8551.
- 009's sign bits with the top 512 rescored keep NDCG but not the results: 42 of 240 t3code queries had the same output.
  Two bits per dimension against the exact query with 1024 exact i16 rows fix that for 1 ms. int8 rows and 8-bit posting
  weights also change the order; 16-bit weights do not (6 of 240 differ in score digits) and would save 128 MB.
- Decision: the file list and the freshness check are the text index's, which now also has a table of the hidden
  directories. Any doubt or damage means the in-memory pipeline and a rebuild. `NG_EXACT=1` is the reference for parity.
  Dropping the dense branch would remove 40% of the index.
- Details: experiments/016-semantic-index/README.md

## 017-consolidation — ADOPTED (the recipe to port; the file vector last, behind a check on fresh queries)
- Question: which single recipe do 007 (ranker), 008 (BM25F), 009 (dense, MaxSim) and 012 (chunks) add up to, tuned on semble dev and t3code together?
- Result (held-out halves, opened once; NDCG@10, recipe vs semble default / semble all content): semble test .828 vs .836 / .829 = a tie
  (-.008 [-.052, +.038] / -.001 [-.045, +.044]); t3code file .784 vs .513 / .647 (+.137 [+.096, +.178] over semble all), span .677 vs .427 / .535
  (+.142 [+.089, +.195]), 58 lines in the top 5 instead of 75. Recipe: 012's chunks over all text files, BM25F of 008 + a header field, files of the
  top 128 chunks, 7 features (BM25F best chunk, file-level density, Shimmer on the text of the top 64, file vector, definition name, language named in
  the query, test path), n-th chunk of a file pays 3 n. 47 MB on t3code, 76k postings read per query; Rust times are not measured.
  Best of 512 feature subsets; the best 6 features lose .006. Without both models: t3code file -.026 [-.046, -.006], semble -.016 [-.037, +.005].
  The file vector (17.6 MB in the binary) helped on the tuning halves (-.014 / -.017 without it) but not on the held-out ones (+.006 / -.008).
- No gain: definition and literal-substring candidate pools (+.001), dense list, Shimmer postings over Shimmer on 64 chunks, MaxSim on symbol-aware chunks,
  pseudo-relevance feedback (hurts), neighbour expansion, flatter idf, 007's file-name words (+.006 semble, -.009 t3code), new BM25F constants.
- Decision: port experiments/017-consolidation/README.md step by step against golden.json: BM25F, ranker and Shimmer first, the file vector last.
  Weak: symbol (.929 vs .956) and architecture queries of semble's set, Go, Rust, PHP, Java there; 18 of 40 nl-code queries find no target file.
- Details: experiments/017-consolidation/README.md

## 021-heldout-sets — BASELINE
- Question: how do semble, zvec-grep and ripgrep score on repositories and queries that no recipe has seen?
- Result: 2 x 150 queries (25 per class of 005) on juju/juju @ 918aa82b58 (Go) and OpenTripPlanner @ 226ee89e64 (Java), 611 spans, targets drawn
  uniformly by file, 124 of 224 natural-language queries share no word with the target, 20 with typos; 30 ripgrep and 15 ast-grep checks each.
  NDCG@10 file / span, juju, otp: semble .371 / .308, .438 / .355; semble all content .408 / .340, .492 / .391; zvec-grep entities .455 / .385,
  .471 / .451; zvec-grep printed lines .455 / .348, .471 / .381 (39 lines in the top 5 against 80-90 of semble); ripgrep OR-of-words .104, .115 at
  file level. semble all and zvec-grep printed tie over 300 queries (span -.001 [-.039, +.035]). Jev as second annotator: precision .43 on 60
  positives at .7 or more, .81 at .9 or more (32 results), $0.39 for 7,486 judgments; only the 78 results confirmed by hand were added, +.002 to
  +.013 for the tools. neo-grep was not run.
- Decision: use both sets once for the final claim (`uv run t3.py run neo-grep --scope juju` and `otp`), report the split by word overlap, and never
  tune on them. Do not add labels on Jev's word alone. Known: labels were pooled without neo-grep (against it), one LLM annotator, `nl-code` is
  near the floor for every tool, differences under .03 (both sets) or .05 (one set) are noise.
- Details: experiments/021-heldout-sets/README.md
## 018-exact-path-cost — ADOPTED
- Question: can `ng grep` use less CPU time and less peak memory than ripgrep on every `rg` query of 003?
- Result: yes, on 31 of 31 with the same output (before: memory lost on 25, CPU time on 5). Without a match 10 against 85 ms CPU and
  17 against 31 MiB, `--files` 2.6 against 24 ms, `import` 85 against 103 ms and 45 against 49 MiB. Closest: `\p{Cyrillic}+` 357
  against 364 ms, `--hidden` 307 against 323 ms. Index build: CPU -20 %, memory 177 to 116 MiB, the same postings.
  On 105,000 files a search in one package costs 8 ms instead of 124, but one of the whole tree takes 34 MiB against 24.
- What did it: no `stat` for a file that is searched anyway, its directory tells the rest; tables used in place; a big
  file is split only if the index says it has no NUL byte, and each piece reads its own part; output in path order with
  1 MiB of early results; `-U` uses the trigrams. A thread costs 2 MB (glibc 2.43 gives its heap a huge page), so at most 8.
- The lazy DFA uses its prefilter for `^literal` only if the state inside a line was first met as a start state: one
  search at the start of each thread halves the CPU time of such a regex.
- Price: one thread at a time holds a line over 512 KiB, for at most 30 ms. A slow regex on minified megabyte lines (rg13)
  takes 101 ms instead of 44, ripgrep 128.
- Open: read the tables in blocks for trees over 100,000 files; a bit for pure ASCII files would halve `\p{...}` queries.
- Details: experiments/018-exact-path-cost/README.md

## 020-semble-gap — ADOPTED as the weights to port, behind one check on 021's sets (the gate may only tell the two benchmarks apart)
- Question: which changes to recipe 017 beat semble on semble's own benchmark with an interval above zero, without losing on t3code?
- Result (held-out halves, opened for the second time, once; NDCG@10): semble set .876 vs semble default .836 (+.040 [+.008, +.075]), all 63 repos .888 vs .856
  (+.032 [+.015, +.051]), 017 had .828 / .848. t3code file .772, span .665: +.125 / +.130 over semble all, but -.012 [-.027, +.001] against 017 (tuning half: -.003),
  in the classes with short queries (config-error, symbol).
- What did it: `ex_func` plus five features of the file, gated by the idf sum of the query (in full up to 15 nats, off from 30): line count (strongest), vector of
  the path words, relative depth, share of the file name the query does not explain, a length-normalised file score. Pool: also the 64 best files by best chunk.
- Where 017 lost (163 of 817 tuning queries): small file before the large central one 44, second target too low 36, file name 35, sibling 15, documents 14,
  definition 10. Recall, chunker, definition extraction and test files are not the cause, for Go, Rust, PHP and Java neither.
- No gain: any prior for the kind of file (removing all non-code files from semble's candidates is worth .001), exact type or case-insensitive names, file named after
  the symbol, coverage, top-3 aggregates, ranks, other gaps, caps per file. Ungated, the same features cost t3code .036. A gate on the number of words costs brief
  queries on t3code .028 [.003, .056]; the idf sum does not.
- Open: inside semble's set the weights do not depend on query length or repo size, so the gate is not proven. Still behind semble: Rust, Go, JavaScript.
- Decision: port the data and the six features, then compare 017 and 020 once on juju and otp before 020 becomes the default. Never tune the gate there.
- Details: experiments/020-semble-gap/README.md
- 020-semble-gap, the 16 MB table: again not confirmed held out (with it +.006 [-.009, +.022] semble, -.008 [-.024, +.005] t3code file; +.026 on the semble tuning half).
  Without it 020 still beats semble default held out, +.034 [+.002, +.071].
## 003 rerun on main after 015, 013 and 018 (results/main-quiet) — BASELINE
- Question: where do `ng grep` and `ng ast` stand against ripgrep 16 and ast-grep 0.51 on t3code, in wall time, on a machine that is nearly quiet (load 5 to 13 on 9 cores)?
- Result: output identical on all 31 `rg` and 17 `sg` queries. `ng grep`: CPU and peak RSS below ripgrep on 31 of 31; wall time below on 28 (0.23x to 0.91x; rare literal 9.9 against 22.0 ms, no match 12.9 against 35.4 ms), equal within noise on 3 (rg04 `import` 35.8±3.8 against 33.3±3.0 ms in a 25-run repeat, rg23 `--count-matches`, rg30 `--hidden`): when nearly every file matches, or the index is not used, the work is the same. More threads do not help (-j6, -j9, -j12 are slower or equal). `ng ast`: wall and CPU below ast-grep on 17 of 17 (0.02x to 0.80x; rare call 17.5 ms against 1059 ms); peak RSS below or equal on 15, 2% above on sg05 and sg07.
- Decision: the exact and structural paths are done for speed and memory on this corpus. Open: `--hidden` from the index; the fixed 5 ms before the first file is searched (index open 0.6, pick 0.4, stat 3.0, candidates 0.3) runs before the search instead of beside it.
- Details: experiments/003-exact-structural-baselines/results/main-quiet/summary.tsv, experiments/018-exact-path-cost/README.md
## 019-recipe-port — ADOPTED (`ng search` is the recipe of 017, on disk; the port of semble is deleted)
- Question: does the recipe give in Rust, from an index on disk, what recipe.py gives, what does it cost, and does the file vector pay?
- Result: over the same files NDCG@10 is that of recipe.py to .001 (semble .8480 / .8480, t3code file .8014 / .8024, span .7087 / .7096), the first chunk is
  the same for 99.3% / 98.8% of the queries; the rest are mostly grammar versions (Kotlin, Scala). Through the binary in the default scope: semble .8493
  (semble itself .8556), t3code .787 file / .696 span (semble .527 / .438, with all content .647 / .549). The default scope costs .0115 on t3code: 5 of 392
  labeled spans are in `.agents/`, `.macroscope/`, `.well-known/`. t3code, before -> now: index 552 -> 52 MB, warm query 19.2 -> 8.7 ms wall and
  70 -> 23 ms CPU, RSS 52 -> 36 MB, after an edit 21.8 -> 16.1 ms, cold build 4.8 -> 3.3 s. Without `.repos/` the build is slower (2.4 -> 3.0 s): it covers
  all text files now. Output from disk and from memory is byte for byte equal on 1,251 benchmark queries.
- The file vector stays by the rule set before (+.005 on both full sets): +.0076 [-.003, +.018] semble, +.0141 [+.000, +.028] / +.0105 t3code, for 17 MB of binary. On
  the held-out halves it is -.006 / +.008 / +.004, none of it significant: look at it again with the next refit.
- Decision: constants and weights are in src/search/recipe.rs; a refit changes numbers there. Bugs of a reference show in a port: `chunk_indent` opens some blocks one
  row at a time. clap: `allow_hyphen_values` on a positional breaks `-k9`. Next: consider `.agents/` for the default scope, Go / Rust / PHP / Java on semble's set.
- Details: experiments/019-recipe-port/README.md
## 023-heldout-exact — ADOPTED
- Question: do `ng grep` and `ng ast` still equal and beat ripgrep and ast-grep on repositories nobody tuned on (juju, OpenTripPlanner; checks written in 021 before any `ng` run there)?
- Result: output identical on 60 of 60 ripgrep checks and 30 of 30 ast-grep checks. `ng grep`: wall and CPU lower on 59 of 60, total wall 618 to 216 ms. `ng ast`: wall lower on 30 of 30, total 6091 to 2226 ms. The run exposed a slow path: a search of one named file took 6.5 ms against ripgrep's 1.6 ms (index opened for nothing, one walker thread per core).
- Decision: named files skip the index and use one walker thread per file; they now tie with ripgrep (1.7 against 1.6 ms), which is the floor for the same engine on the same bytes.
- Details: experiments/023-heldout-exact/README.md
## 022-recipe-020-port — 017 STAYS THE DEFAULT, 020 behind `NG_RECIPE=020`
- Question: does 020, which beats semble on semble's benchmark, also hold on two repositories that no recipe has seen (021: juju, otp), and what does it cost in Rust?
- Result: the port is the reference (semble's benchmark .8874 against .8877, t3code on the same files to .0001, golden.json exact). One run on juju + otp, 300 queries, 020 minus 017:
  file -.013 [-.023, -.004], span -.012 [-.022, -.003]. It loses on symbols (-.044 file) and config-error (-.033), the short queries where its gate is open. Both conditions of the rule
  fail: otp span .432 is below zvec-grep's .451, and span over all is more than .01 below 017. On semble's benchmark 020 is +.032 [+.014, +.050] against semble, 017 -.008 [-.030, +.014].
- Default (017) on the held-out sets, file / span: .525 / .459, against zvec-grep .463 / .418 (whole entities), semble all content .450 / .365, semble .404 / .332. Not ahead: otp span against
  zvec-grep's whole entities (.444 / .451, at 65 against 399 returned lines).
- Cost on t3code, main -> now with 017 / 020: warm query 8.3 -> 8.5 / 8.7 ms, RSS 32.4 -> 33.3 / 34.9 MB, index 52.0 -> 52.2 MB, build the same. `path_vec` is .1 to .2 ms and 1 MB, 4.6 MB on short queries.
- Also: default scope with `.agents`, `.claude`, `.cursor` (t3code file +.007); line numbers in the text output; `ng index --hidden`.
- Lesson: the gate of 020 told the two benchmarks apart, as 020 suspected. A prior for central files costs short queries on large repositories. A value that needs all files belongs in one sum per query, not per term.
- Open: juju and otp are used up for 017 and 020. 39 results without a label look right (unlabeled.md).
- Details: experiments/022-recipe-020-port/README.md
## 026-cli-coverage — ADOPTED
- Question: can `ng grep` and `ng ast` take the flags of ripgrep and ast-grep that agents pass by habit, with the same output from the index and from the walk?
- Result: 31 flags more in `ng grep`, equal to `rg -n` 16.0.0 in bytes and exit code on 468 argument lists and 32,400 fuzzed comparisons (5,422 from the index), no difference. `ng ast` has `scan --rule`, `--selector`, `--strictness` and `-A/-B/-C`, equal to ast-grep 0.51.3 on 1,016 lists.
- Decision: `-v`, `--files-without-match` and `--passthru` use the index for the file list only. `-d`, `-L`, `--no-ignore-vcs`, `--no-ignore-parent` and `--max-filesize` walk. The split of big files stays on for `-n -H -I -0 -M -v -x -s -q --sort path --iglob`. `--stats`, PCRE2 and rewriting are refused with a reason.
- Lesson: with several threads ripgrep writes the line between files itself, always with `\n`; on one thread the printer does, with `\r\n` under `--crlf`. `--sort path` orders by path component (`a/b` before `a.b`), not by text.
- Open: `--hidden` walks, and Claude Code passes it. `--sort modified` is refused. No speed was measured.
- Details: experiments/026-cli-coverage/README.md
## 024-one-recipe — FOUND ON THE TUNING HALVES; the default once juju and otp (one run, by someone else) agree
- Question: which single recipe beats semble on semble's benchmark and loses nothing to 017 on a large repository?
- Result (tuning halves only, held-out folds, NDCG@10): semble set .889 against semble .866 (+.023 [+.003, +.044]), 017 .858, 020 .893; t3code file / span .826 / .752 against .823 / .750 of 017 (+.003 / +.003),
  symbol level, config-error +.022. The target is met, with little room on semble's set.
- Recipe: 017's seven weights untouched + `ex_func` + 020's five file properties and pool behind a new gate. The gate is 020's idf sum, but shut when 70% of the query stands word for word in one of the
  64 texts that Shimmer reads, or when the query is one symbol that one candidate file defines. No new index data, a few lines of Rust.
- Why 020 lost: not the size of the repository. It loses when the query names a place (a message, a flag, a name in words), by .05 to .11 on 2,979 generated probes on t3code and by .04 to .06 on the same
  probes in semble's own repositories. semble's labels want the large central file of a topic, 67% of its symbol targets are named after the symbol. Every file property does it, the refit of 017's weights adds to it.
- No gain or rejected: exact match of the whole query (one typo opens the gate), lead of the best BM25F score, stems or no stopwords in the match, other idf limits. A limit by repository size looks best and is a
  benchmark detector: inside semble's set the gain does not shrink with size.
- Open: a query with the words of a place in another order still loses .10 (as 020); the gate that stops it ("one chunk has all words") gives semble only +.016 [-.004, +.037]. The t3code half opens the gate for 7 of 107 queries, so
  it hardly tests it. On semble's repositories indexed from their root every recipe is .05 behind semble's default, because documents come first in 15% of the queries and the labels name code only; against semble with
  all content 024 is +.023 [+.003, +.043]. otp at span level (017 .444, zvec-grep .451) is not addressed.
- Details: experiments/024-one-recipe/README.md
## 025-fair-labels — ADOPTED (labels of the held-out sets completed by a blind pool with neo-grep in it; two new sets, `iggy` and `galaxy`)
- Question: 021 pooled semble, zvec-grep and ripgrep, not neo-grep. How much did that cost neo-grep, and do the conclusions hold on two more repositories (apache/iggy, Rust; galaxyproject/galaxy, Python)?
- Method: top 5 of semble all content, zvec-grep, neo-grep 017 and 020, without labeled results, shuffled, cut to definitions, judged without the source; verdicts written before the join.
- Result: little was missing. 114 of 6,737 candidates accepted (1.7%), no system moves by more than .016 NDCG@10 on a set. juju + otp, old -> fair, file / span: neo-grep .525 / .458 -> .529 / .468,
  zvec-grep .463 / .418 -> .464 / .417, semble all .450 / .365 -> .448 / .363. 30 of those 56 new labels were places the judge knew from 022's unlabeled.md; without them neo-grep gains nothing.
- Four sets, 600 queries, fair, file / span: neo-grep .504 / .444, 020 .495 / .436, zvec-grep .441 / .390 (printed lines .340), semble all .428 / .331, semble .384 / .301, ripgrep .114.
  neo-grep minus zvec-grep +.063 [+.042, +.084] / +.054 [+.034, +.075]; on the new pair alone +.061 [+.030, +.092] / +.056 [+.027, +.085]. 020 minus 017: -.010 [-.016, -.004] / -.007 [-.013, -.001].
- Not ahead: otp (tie on both levels), iggy span (+.032 [-.005, +.070]), and nl-code on all sets (.077 / .053 against zvec-grep's .092 / .063): behaviour described without any name is near the floor for everyone.
- `ng grep` equal to ripgrep on 60 of 60 and `ng ast` to ast-grep on 30 of 30 checks there; total wall 709 -> 240 ms and 6242 -> 2862 ms, CPU 1807 -> 466 ms and 39530 -> 17916 ms.
- Rule: `iggy` and `galaxy` stay unseen by anyone who tunes and may be run once per future recipe. A new recipe is not in the pool, so its score is a lower bound: pool its top 5 before a close decision.
- Details: experiments/025-fair-labels/README.md
## 028-recipe-024-port — ADOPTED (024 is the only recipe of `ng search`; 017, 020 and `NG_RECIPE` are gone)
- Question: does recipe 024 in Rust match its reference, stay under 10 ms and 40 MB, and win on semble's benchmark without a loss to 017 on sets that its designer never saw?
- Port: stages and top 10 equal on 19 of 19 golden queries; tuning halves .8906 and .8282 / .7525, the same as the reference lists; index equal to no index on 1,491 of 1,491 queries.
- Cost on t3code, 017 / 020 / 024: warm query 8.7 / 8.9 / 8.9 ms, CPU 21.3 / 21.5 / 21.7 ms, RSS 29.5 / 30.6 / 30.2 MB, short queries 30.8 / 34.8 / 32.0 MB (p95 36.7). `said` is .46 ms of CPU on short queries, .08 on long ones.
- Result, one run, nothing tuned after it: semble's benchmark .8856 against semble .8556 (+.030 [+.013, +.048]; on the 22 repositories that were not tuned on +.040 [+.008, +.075]), 017 .8480, 020 .8874.
  600 held-out queries, file / span: .505 / .446, 017 .504 / .444 (+.001 [-.002, +.004] / +.002 [-.001, +.006]), 020 .495 / .436. t3code .800 / .707, 017 .797 / .705.
- Against the best other tool: ahead on both levels with the interval above zero on t3code, juju, galaxy and all 600 (+.064 / +.056). iggy only at file level. otp is a tie (+.028 [-.003, +.060] / -.002 [-.040, +.035]).
- Lesson: on large repositories 024 ties 017 and does not beat it; 405 of 600 lists are the same. The gate removed the loss of 020 on symbols (.950 -> .988). The reserve gate of 024 was not needed and not tried.
- Open: nl-code on the held-out sets (.076 / .051 against zvec-grep's .092 / .063) and otp symbols at span level (.942 against .995). 18 of 3,000 results in the top 5 have no label and were never judged
  (unjudged.jsonl), so the held-out numbers are a lower bound. semble's repositories from their root, where documents come first, are unchanged.
- Details: experiments/028-recipe-024-port/README.md
## 027-hidden-index — ADOPTED
- Question: can the index answer `--hidden`, which Claude Code's Grep tool passes on every search, exactly, and at no cost for a search without it?
- Result (t3code, 31 queries of 003 with `--hidden`, output identical): CPU 14585 -> 4946 ms against ripgrep, lower on 31 of 31; wall 4469 -> 2076 ms, higher on rgh13, rgh15 and rgh19 (1.08x to 1.40x: lines of megabytes, one at a time). `-U --hidden`: 1.8 GB -> 42 MiB. Default scope against `main`: CPU 2326 -> 2011 ms, same index and build. 48,000 fuzzed comparisons, 7,151 with `--hidden` from the index, no difference.
- Decision: a second index for hidden directories, `.git/` included, built at the first `--hidden` (36.6 MB, +1.4 s of CPU) and with every build after that. One index with a flag bit would make every query read 4 times the rows. `--no-ignore`, `-u` and `-uu` walk: the index does not know what is in an ignored directory. `--sort modified|accessed|created` reads the times at the search.
- Lesson: one clone of the regex per thread after all. With one pool of caches for all threads the CPU time of a query depends on the memory layout (30 ms on rg13), so 018 could not see it on rg14. A change that moves CPU time for no reason: try a flag without effect before looking for the cause in the code.
- Lesson: grep-searcher reads a file whole for `-U` before it looks for a NUL byte at its start.
- Open: a path in a hidden directory without `--hidden` walks. `-a -uuu` differs from ripgrep (also before this).
- Details: experiments/027-hidden-index/README.md
## 029-search-cost — BASELINE
- Question: what do `ng search`, semble 0.9.1 and zvec-grep 0.3.1 cost for the same work on t3code, juju and galaxy, and how accurate is zvec-grep on semble's benchmark?
- Cost, `ng` (`main` at 875a0ce) / semble default / zvec-grep, t3code: warm query as a command 11.9 ms / 1.99 s / 834 ms wall, 25 ms / 3.36 s / 926 ms CPU, 29 / 926 / 642 MB RSS; cold build 3.15 / 13.8 / 142 s,
  333 / 2,597 / 2,082 MB; index 72 / 535 / 1,053 MB; query that shows an edit 25 ms / 4.8 s / 12.1 s. juju and galaxy have the same ratios: 70x to 168x for the query, 4x to 52x for the build, 5x to 15x for the index.
- Resident: semble in one Python process 4.7 to 12 ms with 430 to 770 MB, without a look at the disk: level with one process of `ng` (11 to 12 ms) or up to 2.5x faster. The daemon of zvec-grep 23 to 36 ms with 0.7 to 1.1 GB,
  2.3 to 3.1 GB after ten edits; it answers from the old index for 7.6 to 11 s after an edit.
- semble's benchmark, NDCG@10 / recall@10 / MRR@10: zvec-grep 0.3.1 .7922 / .9418 / .7624 (printed lines .7858), semble .8556, `ng` .8856 (confirmed). `ng` minus zvec-grep +.093 [+.072, +.116], on the 22 repositories not
  tuned on +.086 [+.046, +.132]; symbols are a tie. The .670 in semble's README is version 0.2.1: .6709 here with semble's way of counting.
- Decision: quote .792 and not .670 for zvec-grep. Say "one process per query" or "resident" with every latency: `ng` does not beat a resident semble on latency, it beats it on memory and freshness.
- Lesson: in a fixed cycle A, B, C every tool always has the same neighbour. `ng` right behind a resident semble took 2x the time, because BLAS threads go on spinning after an answer. Shuffle the order, or run resident tools in blocks.
- Lesson: zvec-grep 0.3.1 does not index a comment that stands alone at the end of a file, and its daemon refuses `--refresh wait` when one file of the repository has failed. Test freshness with a function.
- Details: experiments/029-search-cost/README.md
## 003 final rerun on a quiet machine (results/final-quiet) — BASELINE
- Question: with every feature merged (recipe 024, CLI flags, hidden index), where do `ng grep` and `ng ast` stand on t3code against ripgrep 16 and ast-grep 0.51, at load 2 to 10 on 9 cores? 62 `rg` queries (31 default, 31 with `--hidden`) and 17 `sg` queries, 15 runs each.
- Result: output identical on 79 of 79. CPU lower on 79. Wall lower on 74; the other 5 are within noise of ripgrep (0.93x to 1.08x in repeats: `import` with and without `--hidden`, `--hidden -F 'yield*'`, `--hidden '\p{Cyrillic}+'`, `--hidden -F Effect.gen`): tokens that are in a third or more of the files, or no literal at all. Peak RSS lower on 64; the other 15 are 0.3 to 10 MiB above (worst: a rare literal with `--hidden`, 45.5 against 35.2 MiB, the table of 25k hidden files; four broad `ng ast` queries 3% above ast-grep).
- Tried and rejected on the way (all measured back to back): thread cap 12 in place of 8 (no wall gain, more memory); a reorder budget of 64 MiB in place of 1 MiB (66.9 against 75.1 ms on one query, +19 MiB, nothing elsewhere); leaving the index for the walk when the trigrams keep over half of the files of a `--hidden` search (no gain: the walk path is itself 3 ms behind ripgrep on such queries).
- Adopted: a long line (512 KiB and more) no longer waits up to 30 ms for the one shared buffer (`\b[A-Z][a-z]+Service\b`: 74.6 to 43.7 ms, ripgrep 130 ms, RSS still below ripgrep); a `--hidden` search whose prefilter keeps every file walks (127 to 111 ms, ripgrep 111 ms).
- Details: experiments/003-exact-structural-baselines/results/final-quiet/summary.tsv
## 030-resident-mode — ADOPTED
- Question: does `ng search` also win when the competitor stays in memory? `ng mcp`, an MCP server on stdio, against a resident semble 0.9.1 and the daemon of zvec-grep 0.3.1 on t3code, juju and galaxy.
- Result, median of 150 calls, t3code / juju / galaxy: `ng mcp` 4.8 / 4.5 / 4.4 ms with 39 / 41 / 37 MB; semble default 11.9 / 8.4 / 5.0 ms with 760 / 584 / 445 MB; zvec-grep 27 / 24 / 35 ms with 914 / 616 / 1,154 MB. CPU per call
  18 / 16 / 15 ms against 360 / 215 / 102 and 36 / 36 / 143. After a pause of one second, as with an agent: 19 / 18 / 15 ms against 33 / 26 / 26 and 81 / 65 / 177. galaxy without a pause is a tie (16 of 30 queries, -0.3 ms [-1.2, +0.3]).
- Every answer is compared with the disk: 3 ms next to the ranking, 0.2 to 0.7 ms of waiting. An edit shows in the next call, 30 of 30; semble needs 1.9 to 3.7 s. Memory 48 to 53 MB after 100 and after 1,100 calls.
- Also for the command: 11.1 to 12.2 -> 9.5 to 9.9 ms. Names are stemmed only if they contain the start of a stem of the query; unknown hidden directories are walked next to the `stat` calls. 540 queries, 0 different.
- Decision: the server and the command share one function, the server only starts with what the last call has left. `grep` and `ast` are child processes: 0.5 ms for the start, and their memory goes with them.
- Rejected: reading the outlines of the candidates on several threads (no gain).
- Lesson: measure a resident tool with pauses too. After 50 ms without work the cores of this VM sleep, and the same call takes 2.5x to 5x the time, for every tool.
- Lesson: the MCP specification of 2026-07-28 has no `initialize`. Support both: clients still send it.
- Details: experiments/030-resident-mode/README.md

## 033-astra-review-mcp — REVIEW, 8 of 10 FIXED
- Question: what is wrong in `ng mcp` and the resident search (`942af3b..34ffcb9`)? Review by Astra with a reproduction for every finding (`repro.py N`).
- Fixed, each reproduction now gives the expected answer: (1) a kept text index was reused after the working directory of the server was renamed, and paths resolved from the old one; (2) a `search` without an index was cut at 1,000 lines;
  (3) the letter mask of the stem prefilter dropped names outside ASCII that fold to the stem (Kelvin sign); (4) a child ended by a signal answered `No matches` without an error; (5) wrong `jsonrpc`, an id that is no string or number and
  `params` that is no object were answered as valid; (8) warnings of a child and the three bytes per invalid byte were outside the limit of 1 MB; (9) the counts kept between calls had keys of any length (52 MiB after 400 long queries, now 13.5);
  (10) two comments.
- Open: (7) one call at a time, so a `grep` on a FIFO blocks the server and `notifications/cancelled` is not read: waits for the concurrent calls of 032. (6) Requests of the 2026-07-28 revision without `clientCapabilities`, and its removed
  `ping` and `initialize`, are still answered: lenient on purpose, no client is hurt.
- Not found in 336 comparisons with a fresh `ng search`: stale results after edits, renames, changed ignore rules, rebuilt or damaged indexes, alternating directories. No flag injection through pattern, path, glob, type or lang.
- Lesson: a filter in front of an exact comparison needs its exception before the filter, not after it.
- Details: experiments/033-astra-review-mcp/README.md
## 031-accuracy-ties — ADOPTED (a symbol's definition first, 40 / n lines for the n-th result); `otp` and nl-code stay ties
- Question: what wins the ties of 024 (`otp`, `iggy` span, nl-code, semble's symbol queries) without a loss elsewhere?
- Result, one run per set after freezing, 031 minus the best other tool: `iggy` span **+.044 [+.006, +.085], won**; semble's symbols .950 -> .968 against .956, +.012 [-.007, +.032], a tie; `otp` file +.031 [-.000, +.063], span
  +.012 [-.025, +.048], ties; nl-code .076 / .051 unchanged, a tie. Against 024: semble's benchmark .8856 -> .8893 (+.004 [+.001, +.008]), t3code span .707 -> .738, 600 held-out queries +.002 file, +.013 [+.007, +.019] span.
  No class of any set has a lower NDCG. Warm query 7.29 -> 7.32 ms, CPU the same, index the same.
- Price: 92 lines in the top 5 instead of 64 (held out), 89 instead of 57 (t3code). Accuracy per line is not better: r100L +.023 on the tuning half, -.007 [-.017, +.003] held out, `otp` -.019 [-.038, -.001]. The share of the answer in
  the top 5 rises, .362 -> .403. `CONTEXT = 0` switches it off.
- Cause on symbols: constructors have the name of their class and came before it (probe: span .75 -> .96), files that use a symbol came before the one that defines it, partial classes.
- No gain or rejected: the whole definition around a chunk (+.002 span for 115 lines: the missed label is in the next chunk, not in the same definition), the same lines for every result, `GAP` above 3, a gain for every overload, for names
  inside a sentence, the gate open for a symbol with several definitions, other weights for prose queries. nl-code fails in the candidates (6 of 19 dev queries have no target there), not in the order.
- Parked: one lowercase word as a symbol (`between`): +.33 on probes that are drawn from definitions, no labelled query moves. Needs labelled queries of one plain word.
- Lesson: a span hit is one shared line, so any longer result gains NDCG. Judge it by r100L and lines too, and on sets that did not choose it. Page cache state alone moves RSS by 2 MB between two copies of one binary.
- Open: `otp` symbols at span level (.953 against .995, a proven loss), not diagnosed to keep the set unread. 77 of 3,000 results in the held-out top 5 were never judged (031/unjudged.jsonl), so these numbers are a lower bound.
- Details: experiments/031-accuracy-ties/README.md
## 034-blind-judging — MEASURED: the lower bound of 031 was nearly exact; `otp` file crosses zero on one label, treat it as a tie
- Question: the held-out top 5 of 031 had 77 results that nobody had judged and that counted as wrong. Are they, and do the ties stand?
- Result: a blind pool of 1,306 candidates (728 new, 578 already judged with the verdict hidden), 12 judges that saw only text and query. **2 of the 77 are accepted.** All 600 queries, 031: file .507 -> .507, span .458 -> .459; minus the
  best other tool (zvec-grep) file +.066 [+.045, +.087], span +.068 [+.047, +.090], won as before.
- `otp` file +.031 [-.000, +.063] -> **+.033 [+.001, +.065]** against semble with all content: won by the interval, but one label of a test class whose answer is not in the returned lines makes it; without it [-.001, +.063]. Still ties:
  `otp` span +.015 [-.021, +.050], docs file +.046 [-.012, +.109], nl-code file -.016 [-.059, +.024] and span -.012 [-.048, +.020]. Still lost: `otp` symbols at span level, -.042 [-.089, -.003].
- Calibration: 98.3% of the 578 hidden verdicts the same, kappa .92; grade 2 again in 62 of 66, grade 1 in only 1 of 8. No judge recognised a source.
- Also found: semble default had 618 unjudged results in its top 5, it had no share in the pool of 025. 5 are accepted, no comparison changes.
- Lesson: when a pool cuts a candidate at an older label, the piece before the answer looks like half an answer: 15 of the 22 new labels are that. Show the whole definition, and count only the part that is new.
- Lesson: unjudged results of a recipe that shares most of its results with a judged one are worth little: 2.6% accepted (025: 1.3 to 2.0%). Judge them before a close decision, do not expect them to make it.
- Details: experiments/034-blind-judging/README.md
## 035-nl-code-recall — REJECTED (ten methods); PARKED: a definition inherits the score of the code that uses it. `nl-code` stays a tie
- Question: 031 found that `nl-code` fails in the candidates. At which stage exactly, and which retriever, vector, expansion or wider pool brings the targets back?
- Where (19 dev queries): 6 targets never enter the pool, 1 is ranked out. Within its first 10 no single list of `ng`, semble or zvec-grep has more of the 19 target files than our BM25F (11; Shimmer 8, vector per chunk 3, per file 5, zvec-grep's
  full text 6 and vectors 5). The signal that knows a lost target has it at rank 23 to 100, behind files that are as plausible. On this half `ng` is at .476 / .421, semble .289 / .140, zvec-grep .268 / .199: the tie is on the held-out sets only.
- Power: 19 queries cannot show less than .1, so 5,062 probes were drawn from the dev repositories: the first sentence of a comment asks for its definition in a tree without that comment. Low-overlap probes on large trees lose the file from
  BM25F's 64 best in 25% (eleven other trees) to 42% (t3code) of the cases.
- No gain on `nl-code` (change at most +.005 file, interval over zero), and at most +.017 on low-overlap probes: pools of 2 and 4 times the size, Shimmer on 256 chunks or as a retriever with its own postings (142 per chunk), a vector per
  chunk (76 MB on t3code, as much as the index) as a pool and as a score, question tokens by idf, the score of a file's tests. A table that translates words of descriptions into stems of code (1.4 million pairs of CodeSearchNet) is
  right (`wait`: timeout, sleep, await) and leaves recall unchanged. Training blink's table further, with negatives from the same repository, leaves recall on the probes nearly as it was.
- Fitting all weights on the probes gains .03 to .04 there and loses .025 to .032 (not significant) on the other t3code queries: probes never ask for a document.
- Parked: a definition gets 85% of the score of the best chunk that uses its name, from the 64 texts that are read anyway. Low-overlap probes on large trees +.018 [+.009, +.028] file, +.015 [+.007, +.025] span, but [-.003, +.039] when
  repositories are drawn first; `nl-code` .000; labelled queries 13 better, 22 worse, -.002 [-.006, +.002]. It misses the rule (a gain on `nl-code` on dev), so it was not ported.
- Decision: no change in `ng`, and no held-out run: `iggy` and `galaxy` keep their one run. Next for this class is data, 100 or more labelled `nl-code` queries on large dev repositories, before another method.
- Lesson: semble's dev trees are too small to lose a file (recall@64 .97 to 1.00). Test recall on their repositories from the root. Further training of a static table needs no GPU, contrary to 004: one pass over 1.3 million pairs takes 2 minutes.
- Details: experiments/035-nl-code-recall/README.md
## 031-exact-ties — ADOPTED
- Question: what keeps `ng grep` level with ripgrep when nearly every file matches, why does it take more memory on 15 rows of 003, and can an absolute path use the index?
- Result: the five ties are gone, two repeats of 40 rounds, wall against ripgrep: `import` 1.03 to 0.63 [0.58, 0.67], `--hidden import` 0.54, `--hidden -F 'yield*'` 0.57, `--hidden '\p{Cyrillic}+'` 0.55, `--hidden -F Effect.gen` 0.50, CPU 0.42 to 0.74. The 15 rows have less memory than the competitor (rgh02 45.5 to 19.6 MiB, broad `ng ast` queries 174 to 128-145 against 173-181). Suite on a quiet machine (results/031-quiet): output identical, and wall, CPU and peak RSS below the competitor on 79 of 79. The same binary at load 11 to 15 (results/031-exact-ties): CPU 79, wall 78, RSS 77.
- What did it: the thread that printed held the lock of the output during its `write`, 8,700 times, and seven others slept; now it holds a token instead, and 16 small files are one task. A posting list of the files with a byte outside of ASCII (format 006). No huge pages (`prctl` through `nix`). A line of megabytes is read in parts and left out when it lacks the literal. `ng ast`: one thread starts with the largest files, not all eight.
- Absolute paths use the index of the repository that holds them, from any directory: 22.9 ms ripgrep, 24.2 before, 9.9 now. A global ignore rule with a slash that names something there leads to the walk. 105,600 fuzzed comparisons, half of them in a new mode `absolute`, 16,225 from the index, 0 different.
- Lesson: ripgrep's peak memory is 14 or 30 MiB, with or without huge pages to be had at that moment. Against its best case `ng` is lower on 42 of 62 rows, else 0.1 to 4.5 MiB above. Turn huge pages off for the competitor before a claim about memory.
- Lesson: more threads and a larger reorder budget gained nothing in 003 because the lock was the limit. Look for the time in which all threads wait at once before changing their number.
- Walk: one clone of the regex per thread there too. CPU 6 to 13% below ripgrep, wall 0.94 to 1.02: a tie. Open: `-u`, `-uu`, `--no-ignore` and a path in a hidden directory without `--hidden` still walk; `--hidden --files` takes 17.0 MiB against 14.0 to 25.4.
- Details: experiments/031-exact-ties/README.md
## 036-heldout-sets-2 — MEASURED: two new held-out sets, `gravitino` (Java) and `velox` (C++); recipe 031 only ties there
- Why: `otp` and `juju` became tuning sets. The next recipe needs sets that nobody has read. **Held out: do not open queries, pools or verdicts of `036-heldout-sets-2/`. One run per frozen recipe**, `t3.py run neo-grep --scope gravitino` and `velox`.
- 150 queries each with the method of 025, committed before any tool ran. Blind pool of 3,711 candidates: the top 5 of `ng`, semble default, semble all content and zvec-grep, always the whole definition, with the labeled places hidden among them. 36 judges, 85 new labels.
- Result, 300 queries, `ng` (031) minus the best other tool (zvec-grep): file NDCG@10 .461, +.023 [-.002, +.048], span .400, +.021 [-.008, +.050]: **ties**, where the four earlier sets gave +.066 and +.068. `gravitino` file +.031 [-.000, +.063] span +.016 [-.022, +.054];
  `velox` file -.008 [-.047, +.030] (against semble all content) span +.026 [-.017, +.069].
- Won: cross-lang-misc at span level, +.055 [+.004, +.107]. Lost, on `velox` against semble with all content: docs at span level -.160 [-.282, -.047], config-error at file level -.081 [-.170, -.001]. All other classes are ties, symbols included.
- Calibration: 175 of 181 places with a first grade 2 accepted again, accepted or not the same for 97.4%, kappa .80; a second judge gave the same grade to 210 of 210. The outcome for the 300 queries is the same with the first labels alone.
- Exact and structural: 90 of 90 checks with the same output. `ng grep` 723 to 240 ms wall, 2,065 to 521 ms CPU. `ng ast` 2,224 to 883 ms on `gravitino`, but 4,944 to 4,863 ms on `velox` with 16% more CPU than ast-grep: C++ is the first language without a gain.
- Lesson: 10,000 bootstrap draws move a bound by .0005, enough to call `gravitino` at file level won. Draw 100,000 or more when a bound is near zero.
- Lesson: showing the whole definition and counting only answers that touch no label removed the artefact of 034.
- Details: experiments/036-heldout-sets-2/README.md
## 037-tune-otp-juju — ADOPTED (the member before its type, `name kind` is a symbol, a file vector by the root of the counts); `otp` symbols are a tie now, `otp` span, docs and nl-code stay ties
- Question: `juju` and `otp` are tuning sets from now on. Why is `ng` behind another tool there, and which general fix helps without more output, time or index?
- Result, frozen, then one run. Held out, `iggy` + `galaxy`, 300 queries, against 031: file .482 -> .492, **+.010 [+.004, +.017]**, span .434 -> .441, **+.007 [+.001, +.013]**; minus the best other tool +.074 [+.042, +.106] / +.077 [+.046, +.109].
  t3code test half +.011 [+.001, +.023] / +.002 [-.001, +.007]; semble's benchmark test -.002 [-.011, +.007], all .8893 -> .8864, -.003 [-.009, +.002], still +.031 [+.014, +.048] over semble.
- Ties of 034: `otp` symbols at span level .953 -> .992, -.003 [-.008, +.000] against zvec-grep (was a loss, tuning set); `otp` file +.041 [+.009, +.074] (won on a tuning set); `otp` span +.026 [-.010, +.062], docs file held out +.027 [-.060, +.120],
  nl-code held out -.007 [-.060, +.034] / -.004 [-.045, +.028]: ties. On the 50 held-out nl-code queries no score changed.
- Cost: warm query 7.57 -> 7.55 ms, CPU, RSS, build and index size the same, 90 lines in the top 5 before and after, r100L -.001 [-.005, +.003].
- New loss: symbol queries on semble's benchmark .968 -> .959, -.009 [-.018, -.002] over both halves (each half alone is a tie). The new vector lets a small file that defines a name pass the large one that repeats it. Not repaired, the recipe was frozen.
- Causes (80 of 300 queries behind the best other tool): no target among the candidates 17, ranked below 10 10, other files before 37, other lines 7, only a whole entity of zvec-grep hits 6, `Type.member` or name + kind 3. Of all 50 nl-code queries 38 have
  no target among the candidates, of 50 docs 21: the words are missing, as 031 and 035 found.
- Rejected for good: the inherited score that 035 parked, .000 / .000 on the 50 nl-code queries and -.027 on nl-ident. Also rejected: files by their vector as candidates (the vector has twice as many nl-code targets in its best 128 as BM25F, and the ranking cannot
  use them), wider pools, new weights, the vector of read chunks, MaxSim, word-for-word share as a feature (config-error +.018, but semble loses), names and comments alone as the vector, tests first when asked.
- Lesson: judge a signal in the recipe, not alone. A vector of names and comments finds nl-code targets twice as well as the one adopted, and adds less, because it repeats BM25F.
- Lesson: ablate before adopting. Four parts gained together, and only one of them held up on top of the others.
- Open: 101 of the 1,500 results in the held-out top 5 were never judged (037/unjudged.jsonl), so these numbers are a lower bound. `iggy` and `galaxy` have had the run of this recipe. The sets of 036 were not run.
- Details: experiments/037-tune-otp-juju/README.md
## 040-symbol-repair — ADOPTED (a defined name is ranked by its count instead of the vector; a symbol nobody defines as written finds the one with the same stems); the symbols of semble are repaired on the dev half only
- Question: 037 lost symbol queries on semble's benchmark (.968 -> .959). What brings them back without giving up its gains, and is there a cheap cause behind `docs`?
- Result, frozen, then one run. semble's symbols, 031 / 037 / 040: dev .958 / .950 / **.959** (+.009 [+.000, +.020] on 037, in-sample), **test .987 / .977 / .977: not repaired** (-.010 [-.036, +.011] against 031), all .965, -.003 [-.012, +.004] against 031: the loss
  is no longer proven, and still a tie with semble (+.009 [-.010, +.029]). semble's benchmark, all: .8873 (031 .8893, 037 .8864), +.032 [+.015, +.049] over semble.
- t3code test half, `iggy`, `galaxy`: no NDCG@10 moved against 037, all won as before. **First run of the new vector on `gravitino` + `velox`: it gains nothing there**, -.001 [-.007, +.004] / -.000 [-.006, +.005] against 031. Against the best other tool both sets stay ties at both levels
  (+.022 [-.004, +.047] / +.021 [-.008, +.050]). `velox` docs at span level (-.160 [-.287, -.043]) and config-error at file level (-.082 [-.172, -.000]) stay lost to semble with all content.
- The other spelling, 2,089 probes on tuning repositories, span: a typo +.076 to +.139, one `s` more or less +.016 to +.078, camel against snake +.007 to +.044. Cause: BM25F had the corrected word, the list of wanted names did not.
- Cost: warm query 7.40 -> 7.41 ms, CPU, RSS, index and lines in the top 5 the same, no new constant, no rebuild of the index.
- Rejected: the old vector as a second one, number of lines, number of chunks, the count on top of the vector, the count for names without a definition; one lowercase word as a symbol (parked by 031, now `formatter` -.30 and `session` -.17: closed);
  sections for `.rst` and other text without a grammar (docs -.004 [-.046, +.035] when markdown is the test); more for documentation files (docs +.020, cross-lang-misc -.018, semble -.002).
- Lesson: four queries carried the repair on the dev half, and it did not transfer to the test half. A class of 135 queries at .95 has too few misses to tune on: draw more of them first.
- Lesson: a gain on one held-out pair (037: +.010 on `iggy` and `galaxy`) can be zero on the next.
- Open: 250 of the 3,000 results in the top 5 of the four held-out sets were never judged (040/unjudged.jsonl), so their numbers are a lower bound. All four sets have had the run of this recipe.
- Details: experiments/040-symbol-repair/README.md
## 041-blind-judging-2 — MEASURED: what 040 returned unjudged was judged blind, 7 of 250 are accepted and no outcome changes; `gravitino` and `velox` stay ties
- **Held out: do not open the pool or the verdicts of `041-blind-judging-2/`.** New labels have `by: pool-041` in the four `queries-fair.jsonl`, no earlier verdict changed.
- Pool: the 250 results among 651 that 025, 034 or 036 had judged, whole definitions, brief of 036, rules committed before the judging. 0 of 901 sources recognised. 99.2% of the hidden verdicts repeated, kappa .93; a second judge agrees on 99.3% of 300.
- Result, `ng` (040) minus the best other tool (zvec-grep unless named), before -> after. File: `gravitino` +.027 [-.003, +.059] -> +.029 [-.002, +.060] tie; `gravitino` + `velox` +.022 -> +.023 [-.003, +.048] tie; `velox` -.008 [-.048, +.032] (semble all content) tie;
  `iggy` + `galaxy` +.074 [+.043, +.107] won; all four, 600 queries, +.048 [+.028, +.069] won. Span: +.017 [-.020, +.055] tie; +.022 [-.007, +.051] tie; `velox` +.027 [-.017, +.071] tie; +.077 [+.046, +.110] won; +.050 [+.028, +.071] won.
- None of 98 comparisons (sets, pairs, classes, two levels) changes its outcome. All six new labels are ones their judge was unsure of (2 of grade 2); without them the numbers are those of 040.
- `velox` docs at span level stays lost, -.160 [-.287, -.043]. `velox` config-error at file level, -.082 [-.172, -.000], is lost with two seeds of the bootstrap and a tie with the third: do not quote it as a loss.
- Lesson: unjudged results of a new recipe are nearly all wrong (034 2.6%, here 2.8%), and the few right ones sit at rank 3 to 5. The lower bound can be read as the value; a tie needs more queries, not more labels.
- Next recipe: find its unjudged results with the pools of 025, 034, 036 and 041.
- Details: experiments/041-blind-judging-2/README.md
## 032-resident-speed — ADOPTED (`ng mcp` beats a resident semble on galaxy too; `ng search` as a process ties it there)
- Question: where do the 4.5 ms of an `ng mcp` search and the 9.5 ms of an `ng search` process go, and can both fall below a resident semble 0.9.1?
- Result, median of 150 calls, t3code / juju / galaxy, the binary of 030 in the same blocks: `ng mcp` 5.0 / 4.3 / 4.3 -> 2.8 / 2.3 / 2.3 ms, semble 18.6 / 13.7 / 5.0. galaxy -2.6 ms [-3.5, -2.1], 30 of 30 queries. `ng search` 8.7 / 8.0 / 7.1 -> 7.0 / 6.1 / 5.1 ms:
  ahead of semble on t3code and juju, a tie on galaxy (+0.2 ms [-0.7, +0.8]). CPU per call and memory are about the same. 540 queries, 0 different; golden queries of 028 19 of 19.
- What did it: the server remembers how the disk differed from the text index and builds no list of files when that is the same; outline, names and texts of a candidate are one job of one parallel pass; a name is stemmed only if it can still win.
- Calls of child processes run on threads, four at once: a search behind a 0.7 s `ast` is answered after 3.8 ms, before 711. The last three directories are kept: two in turns cost 2.3 ms, before 6.1.
- Rejected: more threads for `stat` or for the candidates, a second thread for the lists of the query in the server, varints without a branch, a fixed set of threads for child processes (2 MB each while idle), settings of glibc's heap.
- Lesson: a thread costs about as much as each stage of the ranking. Splitting one stage gained nothing (030); one pass that does three stages per file more than halved them.
- Lesson: look at what a call waits for after every step. The ranking and the freshness check took turns at that.
- Lesson: scripts in `/tmp` are shared by all agents of the machine: one was overwritten during a run, and another agent's script ran instead. Keep them in the directory of the experiment.
- Details: experiments/032-resident-speed/README.md

## 033 follow-up: finding 7 closed — ADOPTED
- After 032 made the child calls concurrent, a `grep` on a pipe without a writer still kept one of the four places for ever, and the server could not exit while it ran. Now `notifications/cancelled` ends the child of that request and the call gets no answer; a call cancelled while it waits for a place never starts; at the end of the input every running child is ended.
- Test: six calls on a FIFO (more than run at once), all cancelled, then a `grep` is answered and the server exits. Finding 6 (lenient to requests of 2026-07-28 without `clientCapabilities`) stays as decided.
- Merge of 032 with recipe 040: `best_name` returns the name too, sorted without the second key so that of two names that are as good the first definition wins, as before. 540 queries (t3code, juju, otp) against the binary before the merge: 0 different.
- Details: experiments/033-astra-review-mcp/README.md, experiments/032-resident-speed/README.md
## 039-ast-cpp — ADOPTED
- Question: why does `ng ast` lose to ast-grep on C++ (velox: wall on 6 of 15 checks, CPU on 8), when it won every row in other languages?
- Result: ten grammars (bash, c, cpp, c-sharp, css, elixir, kotlin, ruby, scala, swift) turn the optimizer off with `#pragma GCC optimize ("O0")`. gcc 15 then makes no jump table, and the lexer compares its state with up to 659 numbers for every character; the gcc 5.4 of ast-grep's release still makes the table. With `-D__clang__` in `CFLAGS` gcc does not see the pragma: C++ parses 2.9 times faster, C# 2.1 times, the others as before.
- velox, ast-grep / before / after: wall 4,752 / 5,292 / 2,290 ms, CPU 28,272 / 32,047 / 12,976 ms. `ng ast` is below ast-grep in wall, CPU and peak RSS on all 107 checks (velox, t3code, juju, otp, iggy, galaxy, gravitino) with the same output. On 20 more C and C++ patterns: CPU 20, wall 19 and a tie on an invalid pattern, RSS 19.
- A defect in the output too: `Cargo.lock` had tree-sitter 0.27.3 and ast-grep 0.51.3 has 0.27.2, which repairs some syntax errors differently (2,253 instead of 2,256 matches on velox). Pinned; the scores of `ng search` did not change.
- Rejected: `-fjump-tables` alone (C++ 1.4 times slower than with the optimizer), `-O2`, no stack protector, `->` `++` `==` as literals (4 to 9% fewer bytes). Not the cause: allocator, huge pages, threads, order of files.
- Lesson: compare the CPU time of both tools with `-j1` first, then `objdump` the hot function. The same source at the same -O level can be 3 times slower with a newer compiler. Pin the runtime of a parser like its grammars.
- Open: a query that prints whole namespaces takes 40.1 against 39.8 MiB, the output waits for its order. Two data headers of 4 to 5 MB in one query are parsed one after the other to save memory.
- Details: experiments/039-ast-cpp/README.md

## 039 follow-up: the JSON of `ng ast` byte for byte — ADOPTED
- Found while checking the merge of 039 by hand: "the same output" was measured on the ranges of the matches. As bytes, `--json=stream` differed in two ways. The keys came in alphabetical order (serde_json without `preserve_order`), and `ng ast scan` left out `note` and `labels`; the test dropped both fields before it compared.
- Now: the keys in ast-grep's order, `note` and `labels` printed, and the test compares them too. A rule with one metavariable and one label gives the same bytes as ast-grep 0.51 (`a_rule_prints_the_json_of_ast_grep`, and `std::optional<$X>` as a rule on velox).
- ast-grep itself is not stable: with two or more metavariables or labels in a match, three runs gave three different outputs (order of a hash map). `ng ast` orders metavariables by name and labels by position; the comparison sorts both sides.
- Not a defect, now in the README: without `--json`, `ng ast` prints `path:line:column: text of the match`, ast-grep `path:line:` and the whole line.
- Lesson: say what "the same output" compares. Ranges, parsed records and bytes are three different claims.
## 042-heldout-sets-3 — MEASURED: `orchard` (C#) and `flow` (PHP), 210 queries each, judged blind from the start; `ng` (040) wins both, `orchard` firmly, `flow` only with the labels of the pool
- **Held out: do not open the queries, the pools or the verdicts of `042-heldout-sets-3/`.** One run per frozen recipe: `t3.py run neo-grep --scope orchard` and `flow`. Labels of the pool have `by: pool-042`.
- Result against the best other tool (semble with all content unless named), 200,000 draws. File NDCG@10: `orchard` +.051 [+.022, +.082], `flow` +.038 [+.006, +.070], both, 420 queries, +.045 [+.023, +.067]. Span: +.112 [+.073, +.153], +.048 [+.005, +.092] (zvec-grep), +.092 [+.065, +.120]. All won.
- `flow` is a tie with the first labels only (file +.015, span +.027) and without the tests that some judges accepted for the bare name of a class (+.026, +.044). `orchard` and the pair stay won with every set of labels.
- The lead is in queries with a name: `nl-ident` +.089, `symbol` +.080 file, both won. `docs`, `cross-lang-misc` and `nl-code` tie with semble with all content. `config-error` at file level (+.057) and the loss of `orchard` `nl-code` (-.025 [-.056, -.001]) hang on single queries.
- Judges: 52 runs, 5,229 candidates, 0 sources recognised, 250 of 256 first labels of grade 2 accepted, kappa .70 (the first labels were less complete than in 036: 205 new ones). A second judge on 865: 97.8%, kappa .91.
- zvec-grep 0.3.1 reads C# as plain text, without symbols, so its gap on `orchard` is not a result about a language it parses.
- Exact and structural: 90 of 90 the same output, wall time halved. `ng ast` is slower than ast-grep on a C# call that is in most files (399 against 308 ms, under load).
- Lesson: 210 queries know a set to ±.03 and a pair to ±.022 at file level. Complete the first labels before the pool, and tell the judge whether a test answers the bare name of a class.
- Next recipe: find its unjudged results with `042-heldout-sets-3/pooled_<set>.jsonl`.
- Details: experiments/042-heldout-sets-3/README.md
## 043-tune-gravitino-velox — ADOPTED (C++ headers with the grammar of C++, the member in a sentence, messages in string literals, documents read deeper); `docs` and `nl-code` stay ties
- Question: `gravitino` and `velox` are tuning sets from now on. Why does `ng` only tie there, above all on docs, config-error, nl-ident and C++ symbols, and which general fix helps without more time, index or lines?
- Result, frozen as `f0a6ac4`, then one run. Held out, `iggy` + `galaxy`, against 040: file .492 -> .500, **+.008 [+.003, +.015]**, span .441 -> .450, **+.009 [+.004, +.016]**; minus the best other tool +.082 [+.050, +.116] / +.087 [+.055, +.120]. config-error is won at both levels now (file +.106 [+.012, +.199], was a tie).
  t3code test half +.003 / +.005, ties. Tuning sets `gravitino` + `velox` +.020 / +.028, and +.043 / +.050 over the best other tool, won in-sample.
- **New loss**: semble's benchmark .8873 -> .8853, -.002 [-.005, +.000], a tie, but its classes semantic (-.003 [-.005, -.000]) and architecture (-.003 [-.007, -.001]) are lower, proven. Still +.030 [+.013, +.048] over semble. Not repaired, the recipe was frozen.
- Not won: held out docs (+.031 [-.057, +.126] file) and nl-code (-.007 [-.060, +.034]) are ties with no change at all; symbols at file level a tie near the ceiling. `velox` docs at span level is still lost to semble with all content, -.160 -> -.117 [-.231, -.016].
- Causes (88 of 300 queries behind): other files before 19, no target among the candidates 18, ranked below 10 12, `.h` read as C 10, documents whose text was not read 9, the member named behind its type 7, a message word for word 6, other lines 5, only a whole entity 2. Every target file is in the index.
- Cost: warm query +.03 ms (noise .03), CPU +.2 ms (1%), RSS, t3code index and lines the same; the index of `velox` +4%. The format is new, every index is rebuilt once.
- Closed for nl-code on 119 labelled queries: the inherited score (nl-ident -.034 / -.038, five sets -.007 / -.011), files by vector, by chunk vector or by Shimmer as candidates (+.010 to +.014 file on nl-code, span .000 to +.005, twice as many other lists get worse). Also rejected: all weights fitted (semble -.002 to -.009), a weight for documentation,
  the section of a document by Shimmer, more documents by BM25F.
- Parked: 16 more documents by the vector of the file, docs +.017 / +.009 on top, .000 over all; needs these vectors in one place of the index.
- Lesson: a signal that semble pays for may only be too wide. The word for word share that 037 rejected works when only string literals count.
- Lesson: ask which input a strong feature got before adding candidates. Documents were among the candidates, only their text was never scored.
- Lesson: the gain for docs on 117 tuning queries (+.03) is zero on the held-out pair.
- Lesson: the rarity of a stopword costs as much as it is useless: its list is the longest. Take the count from the dictionary.
- Open: 31 of the 1,500 results in the held-out top 5 were never judged (043/unjudged.jsonl). The sets of 042 were not opened and not run.
- Details: experiments/043-tune-gravitino-velox/README.md

## 044-recipe-043-heldout-3 — BASELINE
- Question: does recipe 043, frozen without sight of them, hold on the 420 held-out queries of 042 (`orchard`, C#, and `flow`, PHP)? One run.
- Result, NDCG@10, 043 minus the best other tool: both sets file +.055 [+.033, +.077], span +.109 [+.080, +.139]; `orchard` +.067 / +.124, `flow` +.043 [+.011, +.076] / +.069 [+.028, +.112]. All six won. Against 040: file +.010 [+.005, +.016], span +.017 [+.008, +.027], with 86.7 lines in the top 5 instead of 87.6.
- By class: nl-ident and symbol won at both levels, config-error won at file level; docs, nl-code and cross-lang-misc are ties. No class of either set is lost (040 lost nl-code on `orchard` at file level).
- Limit: the new results of 043 were not judged and count as wrong, so this is a lower bound.
- Details: experiments/044-recipe-043-heldout-3/README.md
## 038-exact-memory — ADOPTED
- Question: is `ng grep` below ripgrep in peak memory also in ripgrep's best case, without huge pages, can `-u` and a path in a hidden directory use an index, and is anything left to gain in the walk?
- Result: the 79 queries of 003, output identical, and wall, CPU and peak RSS below the competitor on 79 of 79, with huge pages off for it (results/038-no-huge-pages; 42 of 62 `rg` rows before) and on (results/038). `--hidden --files` 17.0 to 7.2 MiB against 13.4. Ties in memory: the two `-C2` rows. `-u`, `-uu`, `--no-ignore`: wall 0.48 to 0.72 of ripgrep (before 1.00 to 1.07), a path in a hidden directory 0.36 to 0.48. `-uuu`: 0.90 to 1.02, a tie. Without an index `import` 1.04 to 0.67, `--files` 1.85 to 1.04; a search with nothing to print stays a tie (1.07 [0.98, 1.13]).
- What did it: the file table is read 256 rows at a time; `--files` prints while the parts are merged; packed relocations (0.7 MiB on every query, needs glibc 2.36); a buffer for a long line is made once in its size and held until the line is printed; `-o` and `--count-matches` in pieces; the walk prints in batches and not once per file. `ng ast`: two threads start with the largest files (sg09 0.90 of before, memory lower).
- Price: format 008 rebuilds every index once. Wall time of queries that match lines of megabytes 0 to 18% above before (rg19 33.5 to 39.6 ms, ripgrep 55.4). `*.ignored`, built at the first `-u`: +6.4 MB and +0.24 s of CPU on t3code.
- Lesson: one `-u` in a repository with data sets started a build of 180 s of CPU and 674 MB. An index that is built unasked needs a limit: 100,000 files or 1 GB, then it walks.
- Rejected: a static glibc (0.9 MiB less, but the binary moves out of target/release), no position independence, a search for the literal with all threads before `-uuu` reads a git pack.
- Details: experiments/038-exact-memory/README.md

## 038 follow-up: the linker flag only where glibc has it — ADOPTED
- 038 packed the relocations of the grammars (`-z pack-relative-relocs`, 677 KB less at every start) for every Linux build. Such a binary needs glibc 2.36, so a build on Ubuntu 22.04 or RHEL 9 would not start there. `build.rs` now asks `getconf GNU_LIBC_VERSION` and sets the flag from 2.36 on.
- Without the flag two rows of the suite lose their lead over ripgrep's best case (no huge pages): rg24 7.8 against 8.3 MiB and rgh27 40.9 against 41.2.
- Merge of 038 with 032: the freshness check reads the file table in blocks (038) and checks directories and files at the same time (032). 540 search queries against the binary before the merge: 0 different.

## 046-astra-review-2 — REVIEW, 16 findings; 7 to 10 and 15 FIXED here
- Question: what is wrong in `c977967..5967817` (index formats up to 008, `-u` from the index, concurrent and cancellable `ng mcp`, recipes 031 to 043, the JSON of `ng ast`)? Second review by Astra, a reproduction for each finding (`repro.py N`).
- Fixed in src/mcp.rs and src/ast.rs, each reproduction now gives the expected answer: (7) every call that waited for one of the four places had a thread of its own, also after it was cancelled (29 threads after 20 cancelled calls): the calls wait in a queue now and at most four threads exist;
  (8) when an answer could not be written (the client is gone), the server returned before it ended the running children and waited for them for ever; (9) a `search` without an index was still cut at 1 MB; (10) the JSON of a rule with `fix` lacked `replacement` and `replacementOffsets`: printed now, byte for byte as ast-grep; (15) one comment.
- In work by two agents: 1, 2, 3, 11, 12, 13, 14, 16 (exact path: an excluded file from an absolute search with a relative Git directory, a deleted named directory, a start anchor in a piece of a file, permissions of a reused temporary file, a damaged dictionary kept after the rebuild, an allocation of a declared gigabyte, the 1 GB limit, a named pipe) and 4, 5, 6 (search: a symlink at the start of a remembered walk, `.claude/worktrees` through the file table, a FIFO in place of a hit).
- Not found: wrong results after ordinary changes of ignore rules, in overlapping or disjoint paths of one and two repositories, with Unicode classes, binary data, context; zombies; differences of the server from a fresh process in 24 calls over four directories.
- Lesson: a thread per waiting request is a queue that the client controls. Keep the queue as data.
- Details: experiments/046-astra-review-2/README.md
## 046 follow-up: findings 4, 5 and 6 closed — FIXED
- Question: how can the indexed and the resident search leave the tree, search other files than a fresh walk, or block? Each `repro.py N` now gives the expected side.
- (4) A walk starts at the hidden directories that the index remembers, and the walker follows a link at its start without asking the filter. Every start must now be a directory itself (`walk_from`), so what became a link or anything else is gone.
- (5) `.claude/worktrees` was a rule of the walk only, and `!.claude/` in an ignore file puts that directory into the text index. `Rules::enters` alone now decides on directories: for the walk, the file table, added files and new hidden directories. The other default rules (hidden directories, version control, lock files and other output, 1 MB) were shared already and have a test with ignore rules that show them.
- (6) The text of a chunk and a changed file were opened before anything looked at what is there. One function opens the files of the tree now (`encode::open`): it checks the kind, opens without blocking and without following a link, and checks again what it got. New direct dependency `libc` for the two flags; it was in the binary already.
- Not found in 23,910 comparisons with a search without an index (11,955 of the server, 11,955 of a new `ng search`; 100 seeds of `compare.py`: edits, renames, ignore rules, links, pipes, files and directories in place of each other, rebuilds, five directories in turns): any difference. The binary before: 323 different and 5 of 10 seeds blocked, in 1,671.
- Results: 540 queries (t3code, juju, otp) against the binary before, 0 different, with scores, and from the server. Time on t3code, 600 pairs: `ng mcp` 2.92 -> 2.92 ms, +.02 [+.00, +.04]; `ng search` 6.08 -> 6.04, +.03 [-.07, +.09]; CPU the same.
- Open: a pipe named `.gitignore` still blocks every walk, as it blocks ripgrep: the `ignore` crate opens it.
- Lesson: a rule that exists as a filter of the walk and as a filter of a table is two rules. Let the walk call the one of the table.
- Details: experiments/046-astra-review-2/README.md, compare.py
## 046-astra-review-2 — REVIEW, the 9 findings in the exact path FIXED (1, 2, 3, 11 to 16; 4 to 10 are handled apart)
- Question: what is wrong in the indexed search (`c977967..5967817`)? Review by Astra with a reproduction for every finding (`repro.py N`). Each of these now gives the expected answer, and each but 15 has a test `review_2_finding_NN` that fails with the code of before.
- Fixed: (1) the index remembered that the `info/exclude` behind a relative `gitdir:` depends on the directory of the caller only when it had rules at the build; now a query compares the rules found from the root with the ones found from its own directory, and walks when they differ;
  (2) a named directory that is gone was taken for one that has been emptied; now it goes to the walk, which reports it; (3) a piece of a file has a start and an end of its own, so `\A`, `\z`, `(?-m)^` and `(?-m)$` matched there; a pattern with one of them is searched in whole files.
  The same held for a named file of 256 MB or more, which ripgrep maps and `ng` read through a buffer; (11) a temporary file that was there kept its mode, or led elsewhere as a symlink; now it is removed and created exclusively;
  (12) a rebuild kept an index with a sound file table; now it reads the dictionary and the postings of all parts first, and replaces a damaged part; (13) the lengths in the header were believed before any checksum; now the header has its own (format 009), every read is bounded by its part, and a lack of memory is an error that leads to the walk;
  (14) the limit of 1 GB for ignored directories counted 4 MiB per file at most, now it counts sizes, as the README says; (15) the comment is gone; (16) a pipe has no position, and asking for it was reported as an error.
- Checks: 125,998 fuzzed comparisons with ripgrep in all modes and a new one, `ends` (patterns of finding 3, a `.git` file with a relative path), 19,004 from the index, 0 different. Seeds 700000 to 830000 in steps of 10000, 150 rounds each. The code of before fails in `ends` at seed 620034. About 650 damaged files of all four kinds in the test: the answer of a walk each time, under a limit of 768 MB of address space.
- Cost: rg01, rg04, rg14, rg20, rg31 and an absolute path against ripgrep and the binary of before, 60 rounds, twice: the same within the noise (rg01 20.4 ms ripgrep, 8.8 before, 8.8 after). A background build that keeps the text index takes .15 to .19 s more on t3code. Format 009 rebuilds every text index once.
- Not a defect of `ng` alone: ripgrep 16 panics on `-m 1 -C 2 -v` in a file larger than its buffer (`start <= end` in grep-matcher), and `ng` with it, also before. Open.
- Lesson: a fact that depends on the caller cannot be stored in an index. Store what to look at, and look at query time.
- Lesson: a checksum over lengths and data together comes too late, the lengths are used to read the data.
- Details: experiments/046-astra-review-2/README.md

## 047-final-measurement — MEASURED: one binary (`baf3cd1`) on a quiet machine; every ground is won in the main, and 11 points are not
- Question: where does `ng` win, tie and lose against ripgrep 16, ast-grep 0.51, semble 0.9.1 and zvec-grep 0.3.1, with one binary, one machine without other jobs, and an interval for every verdict?
- Exact, with an index, 315 checks (t3code, eight other trees, `-u`, absolute paths): same output on all (sorted lines, and bytes with `--sort path`), 162,000 fuzzed comparisons 0 different. Won / tie / lost: wall 310 / 1 / 4, CPU 312 / 0 / 3, memory 312 / 1 / 2. Structural, 157 checks: wall and CPU 156 / 1 / 0, memory 157 / 0 / 0.
- **Memory against ripgrep without huge pages: 234 / 25 / 56.** 038's "below ripgrep in its best case" holds on t3code only; on the eight other trees 55 of 240 are lost, by 0.3 MiB in the median and 2.1 at most.
- Semantic, one process per query, t3code / juju / galaxy: 6.4 / 6.1 / 5.8 ms against 741 ms and more, 33 MB against 454 and more, builds and index size won too. `ng mcp` 2.9 / 2.7 / 2.5 ms against a resident semble's 18.3 / 7.1 / 4.8: won on all three, also after a pause, and against the daemon of zvec-grep.
- **`ng search` as a process against a resident semble: t3code won, juju a tie, galaxy lost, +2.6 ms [+1.8, +3.2]** (032 had a win and a tie there). Also lost: a search in one named file (11 to 21%, 0.3 to 0.4 ms), `-uuu -F Effect.gen` (1.07 [1.02, 1.12]). Ties: the walk without an index when little is printed.
- Accuracy: semble's benchmark (1,251 queries) and t3code (240) give the stored rows of 043, 0 different. The held-out sets were not run again: 043 and 044 stand, with `docs` and `nl-code` as ties and `velox` `docs` at span level as a loss.
- Found: the `labels` of two rules (sg16, sg17) come in another order than in ast-grep, whose order was the same in 10 of 10 runs. 033 case 6 stays open by decision; all other cases of 033 and 046 give the expected side.
- Decision: quote these numbers and the list of what is not won. Claims about memory need "as ripgrep runs by default".
- Lesson: a claim about the best case of a competitor must be measured on every tree, not on the one it was tuned on.
- Lesson: the peak RSS of `ng search` moved between 16 and 53 MB with the same index. The cause is not known, so do not compare two runs of it at the level of megabytes.
- Details: experiments/047-final-measurement/README.md

## 047 follow-up: the order of labels, and one named file — ADOPTED, one limit stays
- 047 found the `labels` of sg16 and sg17 in another order than ast-grep's, which was the same in 10 of 10 runs. Cause: the follow-up of 039 sorted all labels by position, but only those of a rule's own `labels` come from a hash map; without them ast-grep has the node first and then what `inside` and `has` found. Sorted only in the first case now: both rules give ast-grep's bytes.
- 047 lost three checks of one named file (11 to 21%, 0.3 to 0.4 ms). The search of one file started a walker thread; it runs on the main thread now. 1,000 runs, three rounds, a one-line file: 1.2 to 1.4 ms, before 1.3 to 1.5, ripgrep 1.1 to 1.2. Still behind by about 0.1 ms.
- The rest is the start of the process: `ng --version` 0.63 ms, `rg --version` 0.43 ms. The binary is 66 MB (models and 25 grammars) against 4 MB. A build without position-independent code would have no relocations to apply, but it gives up the random load address of a program that parses untrusted files with C code: rejected, not measured.
- Limit: a search of one small named file is about 0.1 to 0.2 ms slower than ripgrep.

## 048-named-paths — ADOPTED
- Question: can `ng grep` win what 047 left open in the exact path: memory on the eight trees against ripgrep without huge pages, one named file, `-uuu` over a git pack, the walk without an index?
- Result: yes, but for the walk. Eight trees: 240 of 240 won in wall, CPU and memory, also without huge pages (047: 161 / 24 / 55 there, medians now 5.4 against 6.9 MiB). t3code 62 of 62, `-u` and paths 13 of 13. One named file 1.11-1.21 to 0.74-0.84 of ripgrep in wall time, `-uuu -F Effect.gen` 1.07 to 0.40, orchard-ex-27 1.02 to 0.87. Output identical, 183,600 fuzzed comparisons 0 different.
- What did it: a static glibc (1.3 MiB and 0.2 ms of every run), which 038 had rejected only because the binary moved: a wrapper gives the flag to our own crate. Pieces of 60 KB, one searcher per thread, threads by the bytes to search, `(a)` compiled as `(?:a)` unless `-r` is there (a group costs 1.3 MB of automaton), named files and big binary files searched in pieces on all cores.
- Price: the load address stays random, but with 9 bits and not 13, because the kernel puts a static executable of this size at a multiple of 2 MB. With the shared glibc the same code loses 87 of the 240 memory checks and ties on 15.
- Not won: the walk without an index when little is printed, against ripgrep with huge pages (`-F zvec_never` 1.13 [1.03, 1.20], with 200 rounds 1.03 to 1.04; `--files` and `--hidden --files` ties). CPU time of a named file of more than a few MB (20 MB: 2.2 times ripgrep, which maps it), and a named file that is one line of 13 MB (wall 1.5 to 2.8).
- Rejected: cold code in one place by section order (LLVM merges equal functions across crates), `opt-level = "s"` for cold crates, nine threads in the walk, small files read as a slice.
- Lesson: 047 measured three named files, all small. At 20 MB `ng` had been 3.3 times slower than ripgrep, and nobody knew.
- Lesson: an unused buffer is not free: glibc clears it inside of an arena, so every thread pays for it.
- Lesson: a fuzzer must count how often the index answered: the first 6,000 comparisons of the new one never used it.
- Details: experiments/048-named-paths/README.md

## State after 048 — what is not won
- Decision of 048, taken: the static glibc stays (9 bits of the load address instead of 13 for 1.3 MiB and 0.2 ms of every run); two lines of `[build]` in `.cargo/config.toml` take it back.
- Merge of 048 checked: 540 search queries against the binary before, 0 different; the 15 cases of 046 give the expected side; 110 tests pass.
- Not won, and why it stays: (1) `docs`, `nl-code`, `cross-lang-misc` by class on held-out sets: every method of 035, 037, 040 and 043 for them is tried, the next step is more labelled queries; (2) `ng search` as a process against a resident semble: a process cannot start in the time a resident tool answers, `ng mcp` is that mode;
  (3) the walk without an index when nothing is printed: the same walker as ripgrep's; (4) CPU time of a named file of many MB and one line of 13 MB: ripgrep maps the file, and mmap needs `unsafe`.
- Not verified on any machine: a build with Clang, on glibc below 2.36, on musl, macOS or x86-64.

## 049-final-measurement-2 — MEASURED: one binary after 048 (`4cf4f87`); every check with an index is won, and named binary files are a new loss
- Question: do the verdicts of 047 and 048 hold with one binary, the static one of `main`, for exact, structural, semantic cost, the resident mode and accuracy?
- Exact with an index: 315 of 315 won in wall, CPU and memory, also against ripgrep without huge pages (047: 310, 312, 312, 234). Structural: 157 of 157 won in all three, all fields of all records equal, the order of `labels` too, and byte for byte at the level at which ast-grep agrees with itself. 048 is confirmed.
- **New, and lost: a binary file that the user names.** 4 / 20 / 67 MB: wall 1.7 / 2.0 to 5.5 / 5.0 times ripgrep, memory up to 4.6 times when ripgrep stops at the first match. `ng` reads a named file with a NUL byte whole. It was so in 047. 048 closed only the pack that `-uuu` finds in a tree.
- Named text: wall won up to 200 MB, CPU lost from 20 MB on (1.6 to 3.5), one line of 13 MB lost (wall 1.7 and 3.2). The walk without an index: 3 wall ties of 5, as in 047.
- Semantic, one process per query, t3code / juju / galaxy: 6.0 / 5.5 / 5.9 ms against 723 ms and more; builds, index size and memory won. `ng mcp` 2.7 / 2.5 / 2.6 ms against a resident semble's 11.6 / 8.1 / 6.9: won on all 18 comparisons with and without a pause, CPU too.
- `ng search` as a process against a resident semble: t3code won, juju and galaxy ties. 047 had galaxy as lost; galaxy was asked juju's queries here, because its own are held out, so this is no progress of `ng`.
- Accuracy: semble's benchmark and t3code give the stored rows of 043, 0 different. 183,600 fuzzed comparisons, 2,000,000 rounds of the fuzzer of `ng ast`, 110 tests: 0 different. The reviews 033 and 046 as before, 033 case 6 open by decision.
- Decision: quote the table of 049, and its list of what is not won, instead of those of 047 and 048.
- Lesson: the scripts of 029 and 030 read galaxy's held-out queries for a timing. Give a cost benchmark queries of its own.
- Details: experiments/049-final-measurement-2/README.md

## 050-named-files — ADOPTED (wall and memory of named files won); their CPU time stays lost, and the floor is measured
- Question: can `ng grep` win a named binary file, a named text file of 20 MB and more, and one line of 13 MB without mmap, and what is left in the walk?
- Result, the 17 cases of 049: wall 9 to 17 won, memory 11 to 17, CPU 4 won before and now (12 lost, 1 tie). Binary files 1.77-6.12 to 0.69-0.90 of ripgrep in wall time, memory at most 4.62 to 0.92; one line of 13 MB 1.68 / 3.31 to 0.80 / 0.68. CPU, no match: 20 MB 2.21 to 1.56, 200 MB 3.46 to 2.40. The 315 checks with an index are still won in all metrics.
- What did it: with a NUL byte in the first 64 KB any match prints one line, so pieces can decide in any order; a long line is searched in parts when a match has a bounded length, and printed by the kernel from file to stdout; a sink that looks for NUL bytes where ripgrep does lets every other flag stream; no search for NUL bytes in the pieces, a faster count of lines, three threads for a literal.
- The floor: `pread` costs 0.5 ms at 20 MB and 5 to 6 ms at 200 MB more CPU time than the map, with nothing else done. ripgrep takes 2.1 and 9.7 in total. CPU cannot be won at 200 MB without mmap.
- Equal: 142,415 fuzzed comparisons of named files (49,775 in pieces, 38,578 as a stream), 183,600 of the old fuzzers, 0 different. Fixed on the way: `-v` with `-m` in a named file differed from ripgrep, also before.
- Not won: CPU from 4 MB on; `-C2` on a named 20 MB file (1.06 and 1.38, before 1.46 and 1.93, in no list until now); `-U` over a line break, `--json` of a binary file; a long line with `-o`, `-v` or an unbounded pattern; the walk (ties: ripgrep's heap is in huge pages, `madvise` needs `unsafe`).
- Lesson: 049 named 17 files and no flag that agents use most. `-C2` read the file twice, and nobody knew.
- Lesson: a field in a result that waits in a queue costs memory for every piece of every file. Box what few of them have.
- Details: experiments/050-named-files/README.md

## The baseline is written down — BASELINE
- `BENCHMARKS.md` at the root is the report to compare a later build with: the tools and versions, the machine, the trees and suites, the method for speed, memory and accuracy, every result against ripgrep, ast-grep, semble and zvec-grep, why `ng` is faster with less memory, what it pays, where it is worse, its known defects, and how to measure again.
- Its numbers are those of 049 (one binary, `4cf4f87`), with the named files from 050 and the held-out accuracy quoted from 043 and 044. Merge of 050 checked: 540 search queries against the binary before, 0 different; the cases of 046 give the same text; 112 tests pass.
- `ARCHITECTURE.md` describes the path of a query through `ng grep`, `ng ast`, `ng search` and `ng mcp`.
- The work stops here by decision of the owner. Not won, and not planned: CPU time of a named large file (the copy out of the page cache; mmap needs `unsafe`), context flags, `-U` and one very long line on such a file, the walk without an index when little is printed, `ng search` as a process against a resident semble,
  the classes `docs` and `nl-code`. Not verified: any build but aarch64 Linux with GCC 15 and glibc 2.43.

## 051-agent-names — ADOPTED (`ng search --names`, argument `names` of the MCP tool): the caller guesses names, and `nl-code` leaves the floor
- Question: `nl-code` fails because the question has no word of the code. Does it help when the calling agent adds 5 to 10 probable names, APIs and error texts, seeing only the question and the language?
- Result, frozen, then one run on 720 closed queries: `nl-code` file .054 -> .350, **+.297 [+.236, +.359]**, span .032 -> .285, **+.254 [+.196, +.315]**; all classes +.126 / +.109. docs, config-error and cross-lang-misc gain at both levels, nl-ident and symbol are ties. Open sets, 119 `nl-code`: +.277 [+.215, +.341] / +.238 [+.180, +.298].
- Recipe: words of the names at half weight in BM25F, Shimmer and the vector of the query, everything else (gate, quoted messages, names of definitions) reads the question alone. Dropped when the question has an identifier; words in more than 8% of the chunks do not count.
- **Names in the question itself lose**: nl-ident, config-error, symbols and semble's benchmark, all proven, with the same gain on `nl-code`.
- **Half of the gain is any second wording**: a paraphrase without names, the control, brings +.157 [+.105, +.212]. Names add +.12 to +.15 to that, proven.
- **The model remembers public code**: definitions in files younger than its training gain +.238 [+.173, +.306], older ones +.448 [+.370, +.526]. Expect the first number at most on private code.
- **The rivals gain as much** from the same names: on closed `nl-code` a tie with zvec-grep, +.016 [-.030, +.061]. With names `ng` wins every other class at both levels.
- By caller, `nl-code`: Opus 5.6 +.277, Sonnet 5.6 +.176, Haiku 5.5 +.112. Names of another query cost .10 to .28 in the classes without an identifier. Spelling correction of names: no effect, off.
- Cost: wall time -3% to +3%, CPU up to +1.5%, index, memory and binary the same, about 90 more tokens for the caller. Two earlier forms took +12% and +16% wall time on `velox` and were cut before the closed run.
- Rejected: fusion of two result lists (loses three classes), guesses for the names of definitions and functions as features.
- Lesson: give an expansion a control of the same length, and test memory with files younger than the model.
- Open: a paraphrase next to the names; `iggy`, `galaxy`, `orchard`, `flow` have had the run of this recipe, and its new results were not judged, so the numbers are a lower bound.
- Found: `a_big_binary_file` in `tests/grep_split.rs` fails under load on `main` too, because ripgrep loses a line in 9 of 250 runs. `ng` gave the same output in 250 of 250. Not changed.
- Details: experiments/051-agent-names/README.md
## 053-model-choice — REJECTED (no model is replaced): blink-code-16M-int8 and Shimmer stay; blink in four bits failed on the closed sets
- Question: 009 chose the static models inside semble. Are they still right inside recipe 043, where blink gives one vector per file and Shimmer scores 64 texts? Would another published model, or a smaller form, do it?
- Result, 1,524 open queries, NDCG@10 at file level, semble's dev half / five large trees. Without blink -.025 [-.039, -.012] / -.021 [-.029, -.015], without Shimmer +.003 / -.019 [-.027, -.011], without both -.044 / -.048. `docs` pays most.
  27 dense tables of Hugging Face, up to 410 MB and 15 of them from July 2026 or later, in the place of blink: none has an interval above zero, also when every model gets its own fitted weights. The nearest are `miru-codev3-distill-fuse` -.002 / -.002 and `potion-code-16M-v2` -.005 / -.002. `shimmer-multilingual` is level with Shimmer and 30 times larger; tables made from code models with Shimmer's method are no better.
- **Four bits per value for blink**: binary 67.5 -> 59.5 MB, RSS of a query -1%, of a build -4 to -5%, time the same. Open: +.0002 [-.0033, +.0037] / -.0004 [-.0016, +.0008], no class loses. Closed, one run: four trees -.0006 [-.0026, +.0011], but semble's test half -.0009 [-.0069, +.0048] against a limit of -.005, and `cross-lang-misc` span -.0021 [-.0050, -.0000]. Failed by the rule, so no code changed. `053-model-choice/four-bits.patch` has it.
- Smaller still is measurably worse: 3 bits, 128 or fewer axes, 2 and 1 bits, blink-8M, potion-base 2M to 8M.
- `iggy`, `galaxy`, `orchard`, `flow` and the test halves had one more run of a frozen recipe. No query was read.
- Lesson: weights fitted on 1,524 queries are worse on the set left out than those of today (trees -.004), for the models of today too. Compare fitted with fitted, or today with today.
- Lesson: 22 repositories know a difference to +-.006. A limit of -.005 there fails often when nothing is lost. Size the closed set for the limit before the run.
- Lesson: ripgrep drops the output of a file in 2 of 400 runs of `rg -uuu -C1` on a large file with a late NUL byte, so `a_big_binary_file` can fail without a fault of `ng`.
- Details: experiments/053-model-choice/README.md

## 052-model-ceiling — MEASURED: no code change. The queries are sound, a 149M model finds what `ng` misses, and the law keeps it out
- Question: does `nl-code` need a large model? Is the loss in size, context, ranking, or in the queries and labels? 119 open queries, all of five trees encoded with LateOn-Code-edge (17M) and LateOn-Code (149M), denserepr-code (48M) and Qwen3-Embedding-0.6B on a declared sample of 17,231 chunks, Qwen3-Reranker-0.6B on one pool.
- **Queries and labels are not to blame**: blind judges called 39 of 40 targets a full answer, and 4 of 563 unlabelled results.
- **Retrieval is**: `ng` has the target file among its candidates for 29 of 119. File in the first 64 of the tree: BM25F .235, blink per chunk .319, 17M .261, **149M .504**. Ranking is second: with every target in the pool `ng` .152, 149M .377, Qwen3 .356, **reranker .507** file NDCG@10, best possible .922.
- Context alone gives nothing: 17M with context is level with static vectors (file @64 +.067 [-.017, +.151] over MaxSim). Size does inside one family, 149M over 17M +.244 [+.151, +.336]. As embeddings 596M and 48M are level, +.015 [-.015, +.047] on the same pool.
- `ng` + 149M, whole trees, weight chosen on the other trees: `nl-code` **+.084 [+.043, +.127] / +.047 [+.012, +.084]**, docs +.104 / +.100, cross-lang-misc +.095 / +.100, no class loses. The reranker alone on a pool of 54 chunks: +.071 [+.040, +.106] / +.031 [+.005, +.059]. `ng` + 17M: +.016 [-.002, +.035], not enough.
- Price on t3code: 4.7 h of encoding and 4.5 GB of vectors for 149M, 15 min and 1.8 GB for 17M, 2.1 h and 114 MB for 48M, 17 s per query for the reranker. `ng`: 2.7 s, 52 MB, 6.6 ms.
- Decision: the accuracy passes the threshold, the law on `tiny` does not, so nothing was built and the held-out sets were not run. An optional index with a larger model is a decision for the owner. The names of 051 bring three times as much on the same queries for free.
- Lesson: a sample whose hard neighbours come from other signals flatters a new model by .08 to .10 at 10. Read one whole tree before believing it.
- Lesson: a pool cannot judge the signals that chose it once the missed targets are put in.
- Lesson: `ru_maxrss` of a child starts with the memory of its parent, and semble obeys the `.gitignore` of the current directory: from the root it finds no file and reports zero without an error.
- Open: a model on top of the names; the 48M model on whole trees; 4B and 8B models.
- Details: experiments/052-model-ceiling/README.md
