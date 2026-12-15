# 016-semantic-index: `ng search` reads its index from disk

Code: `src/search/store.rs` (format, build), `src/search/walk.rs` (list of files), `src/search/index.rs` (what a query
sees). Tests: `tests/search_index.rs`. The ranking is the one of [011](../011-rust-semble-port/README.md).

## Result

Shared machine, 9 cores, load average 12-16. Every row was measured back to back. min / median of 40 runs, of 3 for the
in-memory runs and the builds. "t3code" is the real checkout with the vendored `.repos/`, "fair" the one without it.

| | t3code | t3code fair | zig `lib/std` | laravel `src/Illuminate` | fastapi |
| --- | ---: | ---: | ---: | ---: | ---: |
| files searched / chunks | 30,260 / 380,184 | 9,200 / 168,657 | 550 / 26,017 | 1,607 / 11,681 | 48 / 1,188 |
| **warm query, wall ms** | **18.7 / 23.5** | **8.0 / 9.7** | 8.7 / 11.5 | 5.1 / 6.5 | 3.6 / 4.1 |
| warm query, CPU ms | 66 / 70 | 24 / 26 | 26 / 28 | 9 / 10 | 7 / 8 |
| warm query, peak RSS MB | 55 | 41 | 32 | 29 | 27 |
| warm symbol query, wall ms | 25.5 / 28.8 | 10.5 / 12.3 | 10.0 / 12.9 | 5.8 / 7.5 | 4.2 / 4.9 |
| in memory, before: wall ms | 4,715 / 8,259 | 4,746 / 5,165 | 428 / 763 | 132 / 179 | 21 / 22 |
| in memory, before: CPU s, RSS MB | 38.3, 2,016 | 15.7, 925 | 2.2, 200 | 0.8, 85 | 0.06, 41 |
| **cold `ng index`, wall s** (both indexes) | **7.5 / 7.6** | 6.4 / 7.2 | 0.8 / 0.8 | 0.3 / 0.4 | 0.2 / 0.2 |
| cold `ng index`, CPU s | 37 | 18 | 3.7 | 1.0 | 0.4 |
| cold `ng index`, peak RSS MB | 379 | 328 | 189 | 86 | 76 |

Targets for t3code: cold build under 10 s and 1 GB: met (7.5-8.1 s here; 12 and 15 s in two runs at a load of 30).
Warm query under 60 MB: met. Warm query under 15 ms: **met on the 10k files of the fair checkout, missed on the 30k files
of the real one**. One edit under 30 ms: met on the fair checkout; on the real one 29 ms was the minimum and 43 the median.

- **What dominates the miss:** the freshness check is about 36 of 66 ms of CPU: one `lstat` for each of 35,009 files and
  5,004 directories, 0.9 us each. Nothing cheaper was found: a `stat` relative to an open directory costs the same, and
  leaving out the 4,700 files that are not code would save 4 ms of CPU. Reading tables takes about 9 ms, scoring 15 ms,
  the rest 5 ms, mostly at the same time as the `stat`s.
- `ng grep` costs the same as before: 11.4 and 11.8 ms of CPU, 5.6 and 5.7 ms wall.
- Every searched directory has a constant cost of 0.7 MB for the term table.

### After an edit

On a clone of t3code, `ng search` right after one line was added:

| edited file | fair: before -> after, wall ms (min / median) | with `.repos/` |
| --- | --- | --- |
| 14.6 KB (90% of the TypeScript files are smaller) | 7.9 / 9.5 -> 10.0 / 11.4 | 28.4 / 35.5 -> 29.3 / 42.6 |
| 750 KB, the largest one that is searched outside of `.repos/` | | 33 / 61 -> 122 / 250 |

Parsing is the cost of the large one (111 ms). More than 256 KB of changed text starts a rebuild in the background, so
this does not last. An incremental build of one changed file takes 0.5 + 0.3 s of CPU on fair (0.8 s wall), 1.2 + 0.4 s
with `.repos/` (3.5 s wall at a load of 15): it copies the rows and rewrites all postings.

### Size, MB

| section | t3code | fair | zig | laravel | fastapi | bytes per chunk |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| postings: gaps as varints, weights f32 | 319.2 | 143.4 | 18.9 | 8.2 | 0.8 | 840 |
| rows: 256 x i16 and a checksum | 196.1 | 87.0 | 13.4 | 6.0 | 0.6 | 516 |
| codes: 2 bits per dimension and a factor | 25.8 | 11.4 | 1.7 | 0.7 | 0.0 | 68 |
| chunks: byte and line span | 6.0 | 2.6 | 0.4 | 0.1 | 0.0 | 16 |
| files: path, stamp, chunk range | 4.0 | 1.0 | 0.0 | 0.1 | 0.0 | |
| terms | 0.7 | 0.7 | 0.7 | 0.7 | 0.7 | |
| **total** | **552** | **246** | **35** | **16** | **2.3** | |

### Where the build time goes

Time of the 9 build threads, in seconds. On fair it includes as much waiting for a core, so only the shares count.

| | parsing | cutting | tokenizing | vectors | postings of a run | merge and write (one thread) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| t3code | 26.0 (64%) | 2.6 (6%) | 5.8 (14%) | 5.0 (12%) | 1.4 (3%) | about 1.1 |
| fair | 25.4 (64%) | 2.4 (6%) | 5.4 (14%) | 4.8 (12%) | 1.4 (4%) | about 0.5 |
| zig | 1.43 (58%) | 0.19 (8%) | 0.33 (13%) | 0.29 (12%) | 0.20 (8%) | |

`NG_TRACE=1 ng index` prints this split, the number of reused files and the size of every section.

## Same results as in memory

Byte for byte the same `--json` output, scores included, with `-k 10`:

| | default | `NG_EXACT=1` |
| --- | ---: | ---: |
| 63 benchmark repos, 1251 queries | 1251 | 1251 |
| t3code fair, 240 queries | 239, and the same chunks in the same order for 240 | reference |
| t3code fair, `-k 5` | 240 | reference |
| t3code with `.repos/`, 240 queries | 240 | reference |

On t3code the reference is `NG_EXACT=1`, checked against the in-memory pipeline on 5 queries per checkout: one
in-memory run takes 5 s. Benchmark gate through the index: **NDCG@10 0.8551**, recall@10 0.9653, MRR@10 0.8364, equal to 011.
t3code fair: file 0.526, span 0.438 (semble: 0.527, 0.438).

`tests/search_index.rs` compares 12 queries from three places after edits, deletions, additions, renames, changed ignore
files and rebuilds, and flips bits in, or cuts, every part of the file.

### The scan by sign bits was not good enough

009 measured sign bits with the top 512 rescored as "no loss" in NDCG. That is true, but the results are not the same. The
share of queries whose output equals the exact one, with exact rows:

| rescored | benchmark (1251) | t3code fair (240) | t3code (240) |
| --- | ---: | ---: | ---: |
| sign bits, top 512 | 1091 | 46 | 42 |
| sign bits, top 2048 | 1237 | 104 | 91 |
| sign bits, top 4096 | 1251 | 148 | 132 |
| sign bits, top 8192 | | 191 | 176 |
| **2 bits against the exact query, top 1024** | **1251** | **239** | **240** |

How often the top 50 of the exact dense ranking is inside the rescored set, 239 queries on the fair checkout:

| | bytes | 512 | 1024 | 2048 | 4096 |
| --- | ---: | ---: | ---: | ---: | ---: |
| sign bits, Hamming distance | 32 | 0.16 | 0.23 | 0.36 | 0.51 |
| sign bits against the exact query | 32 | 0.45 | 0.69 | 0.87 | 0.96 |
| same, scaled by row | 36 | 0.47 | 0.71 | 0.86 | 0.96 |
| **2 bits against the exact query, scaled by row** | 68 | 0.979 | **0.996** | 1 | 1 |
| 4 bits | 132 | 1 | 1 | 1 | 1 |

For the top 25 (the default `-k 5`), 2 bits and 512 rows already found everything. The price against sign bits is 1 ms wall and
5-8 ms of CPU.

## Format

One file per searched directory, `<hash>.sem` next to the text index `<hash>.idx`:

`magic | number of sections | directory (id, offset, length, checksum) | checksum | sections`

- A reader asks for a section by id and ignores ids it does not know. **To add one:** a new id in `NAMES`, a writer
  in `store::write`, a reader. **To drop one:** remove both. The magic changes when stored data gets another meaning for
  the same file (chunker, grammars, tokenizer, models).
- Small sections are verified as a whole. Codes have a checksum per 4096 chunks, rows one each, postings one per token
  (it covers the entry in the term table), the chunk table one per file. Any failure means: work in memory,
  say so on stderr, start a rebuild. A rebuild verifies what it copies and starts from nothing if that fails.
- A query reads `files` (4 MB), `codes` (26 MB), the postings of its tokens, 1024 rows, and the chunk table of the files it ranks. Text is
  not stored: it comes from the file, whose stamp is compared again after the read.
- The store has its own chunk numbers. An incremental build keeps the old chunks in order and appends the new ones, so
  posting lists are filtered and joined, never sorted. `Index` numbers the chunks in the order of the files, as the
  in-memory pipeline does, so ties resolve the same way.
- A cold build keeps at most 1M postings per thread in memory, then writes a run to a temporary file. The runs are
  joined token by token.

## List of files

- `ng search` reads hidden directories, which the text index skips: 24,000 files of t3code are in `.repos/`. They now have
  a table of their own, `<hash>.hidden`, in the format of the text index. `Index::delta` checks both. `ng grep` does not
  read it.
- The semantic index stores for each file its number in these tables. The stamps come from there, new and changed
  files go through the rules of `walk.rs`, and directories that only ripgrep's rules skip (`.ignore`, the global
  excludes) are walked.
- The walk is the fallback when a rule may have changed, when there is no text index, or when the text index was rebuilt
  and the semantic one was not. Stored files are still reused by stamp. On t3code such a query takes 110-140 ms.
- `ng index` builds both. `ng index DIR` builds the semantic index of `DIR` and keeps a text index that is still good: a
  new one unbinds the semantic indexes of all other directories. A background build started by `ng grep` builds the
  semantic index only if there is one already.

## Rejected

| | why |
| --- | --- |
| int8 rows | 203 of 240 fair queries keep their chunk order, 21 their output. i16 holds the sums exactly: +97 MB |
| weights in 8 bits (steps of 1/200) | 192 of 240 keep their chunk order, 13 their output |
| weights in 16 bits (steps of 1/50,000) | 240 keep their order, 234 their output. Would save 128 MB of 552: the next step if size matters more than the last digits |
| a scan of all int8 or i16 rows | reads 97-196 MB per query |
| blocks with skip data inside a posting list | every query adds up whole lists, so there is nothing to skip |
| `fsync` after the build | checksums find what a power loss leaves |
| a second freshness check with a directory table of the search's own | the text index has one |

## Not done

- Warm queries under 15 ms on 30k files.
- A searched subdirectory has its own index: the directory names that a chunk is found by start at the searched
  directory. Unused indexes are never deleted.
- A path that is not UTF-8 is chunked again on every query.

## Commands

```bash
NG_TRACE=1 ng index                         # sizes, reused files, split of the build time
python3 experiments/016-semantic-index/measure.py 40 DIR 'ng search --json "some query"' 'NG_NO_INDEX=1 ng search ...'
cd experiments/bench
NG_BIN=... BENCH_REPOS=... mise x -- uv run ../016-semantic-index/parity.py        # or: parity.py t3
NG_BIN=... NG_INDEX_DIR=... mise x -- uv run bench.py run neo-grep
```
