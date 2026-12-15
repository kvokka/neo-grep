# 011-rust-semble-port: `ng search` reproduces semble 0.9.1 in Rust

> This is the state before `ng ast`. The grammars are now ast-grep's, so the chunks are no longer semble's byte for byte,
> and the test on the benchmark repos is deleted:
> [013, "One grammar set"](../013-structural-prefilter/README.md#one-grammar-set).

Code: `src/search/`, `build.rs`, `NOTICE`. Specification: [001-semble](../001-semble/README.md).

| stage | file | what it does |
| --- | --- | --- |
| walk | `walk.rs` | semble's file rules |
| chunk | `chunk.rs` | tree-sitter node packing to 750 bytes, or lines |
| encode | `model.rs`, `vocab.rs` | WordPiece tokenizer, dense and sparse vectors |
| build | `index.rs` | chunk table, postings and dense matrix as plain arrays, files in parallel |
| query | `query.rs` | dense and sparse candidates, rank fusion |
| rerank | `rank.rs` | boosts, penalties, file saturation |

## Quality

Full benchmark, 1251 queries, 63 repos, 0 errors. The gate was 0.003. Summary in [benchmark.json](benchmark.json).

| | ng | semble | difference |
| --- | ---: | ---: | ---: |
| **NDCG@10, mean over repos** | **0.8551** | **0.8556** | -0.0005 |
| recall@10 | 0.9653 | 0.9653 | 0 |
| MRR@10 | 0.8364 | 0.8374 | -0.0010 |
| NDCG@10, mean over queries | 0.8554 | 0.8558 | -0.0004 |
| architecture | 0.801 | 0.802 | -0.0009 |
| semantic | 0.853 | 0.853 | -0.0004 |
| symbol | 0.956 | 0.956 | 0 |
| python | 0.868 | 0.870 | -0.0012 |
| swift | 0.844 | 0.851 | -0.0078 |

The other 17 languages are equal to semble's: bash 0.867, c 0.761, cpp 0.840, csharp 0.845, elixir 0.924, go 0.920,
haskell 0.716, java 0.855, javascript 0.898, kotlin 0.823, lua 0.835, php 0.885, ruby 0.911, rust 0.856, scala 0.925,
typescript 0.738, zig 0.910. NDCG differs on 2 of the 1251 queries, both because of ties (below).

## What matches, stage by stage

`dump_semble.py` writes what semble computes at every stage, `src/search/parity.rs` compares. On 61 of the 63 repos:

- Chunk table: identical (path, lines, byte length).
- Token ids under both vocabularies, of every chunk with its path text: identical to the `tokenizers` crate.
- Sparse and dense scores of the top 50: within 1e-5 at every rank.
- Final scores, when our fusion gets semble's candidate order: within 1e-12 on all 1211 queries.

The other two repos, bash-it and curl, each have one file in a language whose grammar we do not bundle (`.bat`,
`.pl`), so their chunk tables differ and the test skips their later stages. The benchmark still covers them.

## Where `ng` knowingly differs

1. **Ties.** Chunks with equal text have equal scores. semble leaves their order to numpy's sort, we order them by
   chunk number. This changes the final scores of 53 of 1211 queries and the NDCG of 2: "response model serialization"
   (fastapi) and "how the snp property bridges UIView and NSView into the SnapKit DSL" (snapkit).
2. **Grammars.** 24 of semble's 77, at semble's versions: the 19 benchmark languages, tsx, css, erb, cmake, starlark.
   Other code files (Dart, Vue, SQL, Perl, ...) are indexed too, but cut by lines.
3. **Interface.** One local directory, code files only: no `--content`, git URLs, several paths or `find-related`. No
   `SEMBLE_*` variables. Files over 1 MB are skipped without a warning.
4. **Query.** Surrounding spaces are dropped, an empty query is an error, and there is no limit of 8192 tokens.
5. **gitignore** patterns go through the `ignore` crate, not `pathspec`.

Two corrections to 001: Shimmer does strip accents (`strip_accents: null` follows `lowercase`), so both models share one
normalizer. semble reads files in text mode, so `\r\n` and `\r` become `\n` before chunking.

## Speed and memory

The machine was shared, with a load average of 20-30 on 9 cores. Compare within a row, not with other experiments.
semble and `ng` ran back to back.

| | fastapi | laravel `src/Illuminate` | zig `lib/std` |
| --- | ---: | ---: | ---: |
| files / chunks | 46 / 1,188 | 1,607 / 11,681 | 550 / 26,017 |
| build in process, semble | 375 ms | 2,668 ms | 5,024 ms |
| build in process, ng (median of 5) | 39 ms | 240 ms | 603 ms |
| query in process, semble (p50) | 1.0 ms | 24.2 ms | 18.5 ms |
| query in process, ng (mean, median of 5 runs) | 0.8 ms | 0.8 ms | 1.5 ms |
| CLI, semble with a warm index on disk (median) | 1,689 ms | 1,683 ms | 1,487 ms |
| CLI, ng with no index at all (median) | 45 ms | 320 ms | 698 ms |
| CLI, ng (minimum) | 33 ms | 214 ms | 443 ms |
| CPU time of one ng call | 68 ms | 787 ms | 2,061 ms |
| peak RSS, semble first call / warm | 211 / 213 MB | 323 / 246 MB | 517 / 306 MB |
| peak RSS, ng | 47 MB | 89 MB | 201 MB |

001 measured semble on a quieter machine (fastapi / laravel / zig): in-process build 252 / 999 / 2,540 ms, in-process
query 0.7 / 4.8 / 10.5 ms, warm CLI query 617 / 697 / 763 ms. `ng` under today's load is below all the build and CLI
numbers; on fastapi the query times are equal.

- **Fixed overhead** (a directory with one 3-line file): 1.1 ms of CPU, wall 0.7 ms minimum and 5.3 ms median under that
  load, 12 MB RSS. `ng --version` takes 0.5 ms minimum, `rg` on the same directory 3.7 ms.
- **t3code**, no index: 5.4 s and 10.1 s in two runs, 37 s of CPU, 2.06 GB RSS. 001 has 31 s and 5.5 GB for semble's
  cold build.
- **Where the build time goes** (zig, one thread): tree-sitter parsing about 65%, cutting the tree 10%, tokenizing 15%,
  dense and sparse vectors 9%. A faster build needs a cheaper chunker, not a faster encoder.
- The binary is 60 MB: 18 MB of models, most of the rest is grammar tables.

## Decisions

- **Own tables instead of model2vec-rs.** It parses the tokenizer JSON on every start. `build.rs` converts both models
  into flat tables, and `include_bytes!` lets the OS page them in on demand. The vocabulary is a hash table of `u64`
  slots (48 bits of hash, 16 of token id) that does not store the text of the pieces.
- **Both models share one pass over the words**; only the vocabulary lookup runs twice.
- **The index is rebuilt on every call.** The query stage reads only the model rows of the query's own tokens, but that
  pays off only once an index is stored.

## Grammars corrupt memory without `-fno-strict-aliasing`

gcc 15 at `-O3` miscompiles the array code that the grammars' scanners use (`tree_sitter/array.h` accesses an array
through another struct type). tree-sitter-haskell corrupted the heap and aborted on aeson every time; with the flag it
never did. `.cargo/config.toml` sets the flag and `build.rs` refuses to build without it. Anyone who sets their own
`CFLAGS`, or builds outside this repository, must add it.

## Commands

```bash
mise run fetch-models                                   # once per checkout, before the first build
mise x -- cargo build --release
W=$PWD; cd <main checkout>/experiments/bench
NG_BIN=$W/target/release/ng mise x -- uv run bench.py run neo-grep

# Stage-by-stage comparison on the benchmark repos (prints build and query times too)
mise x -- uv run $W/experiments/011-rust-semble-port/dump_semble.py bench $W/experiments/_cache/semble-dump
cd $W; SEMBLE_DUMP=$W/experiments/_cache/semble-dump \
  mise x -- cargo test --release benchmark_repos -- --ignored --nocapture
```

The small fixture in `tests/search` runs with the normal tests. `dump_semble.py fixture` rewrites its expected values.

## Not done

Index on disk, incremental update, output design, semble's other grammars.
