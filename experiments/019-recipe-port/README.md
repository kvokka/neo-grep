# 019: `ng search` is the recipe of 017, on disk

`ng search` now ranks as [017](../017-consolidation/README.md) specifies, from an index of 52 MB instead of 552 MB on
t3code. Over the same files it gives the reference's numbers to .001 NDCG. The port of semble is deleted.

| NDCG@10, full sets, through the binary and its index | semble's benchmark | t3code file | t3code span | lines in top 5 |
| --- | ---: | ---: | ---: | ---: |
| **`ng search` now, default scope** | **.8493** | **.787** | **.696** | 57 |
| reference, recipe.py ([recipe-top10.json](#files)) | .8480 | .8024 | .7096 | 57 |
| `ng search` before: port of semble | .8562 | .526 | .438 | 79 |
| semble 0.9.1, default (code only) | .8556 | .527 | .438 | 79 |
| semble 0.9.1, all content | .8502 | .647 | .549 | 74 |

1. **t3code: -.015 file against the reference, and none of it is the ranking.** .0115 is the default scope: 5 of the 392
   labeled spans, in 4 queries, are in `.agents/`, `.macroscope/` and `.well-known/`, which the default does not search.
   .003 is the query `--log-ws-events`, which the argument parser rejects. With all hidden directories (`--hidden`) and
   that query the difference is -.0010 file, -.0009 span.
2. **On semble's benchmark it is a tie with semble, not a win**, as 017 found.
3. The full sets contain the halves that the weights were fitted on. Held out: semble .8286, t3code .762 / .657 in the
   default scope (reference .8282, .784 / .677).

## Cost

t3code, 5 cold builds and 120 queries (every fourth of the set, twice), binaries in turns, load average 3 to 6, 9 cores.
Median; minimum and 95th percentile in brackets.

| | before (`main`) | now | target |
| --- | ---: | ---: | --- |
| files / chunks | 30,260 / 380,184 with `.repos/` | 10,046 / 296,853 | |
| **cold `ng index`**, both indexes, wall | 4.8 s | **3.3 s** | 8 s, met |
| cold `ng index`, CPU | 33.1 s | 21.1 s | |
| cold `ng index`, peak RSS | 365 MB | **351 MB** | 400 MB, met |
| **index of `ng search`** | 552 MB | **52.0 MB** | 60 MB, met |
| **warm query, wall** | 19.2 ms (16.1, 26.1) | **8.7 ms (7.4, 12.1)** | 10 ms, met by the median |
| warm query, CPU | 70 ms | 23 ms (20, 28) | |
| warm query, peak RSS | 52 MB | 36 MB (31, 43) | 40 MB, met by the median |
| **query after one edited file** | 21.8 ms (19.9, 27.5) | **16.1 ms (12.8, 23.3)** | 20 ms, met by the median |
| binary | 66.9 MB | 67.0 MB; 49.9 MB without the file vector | |

The same on the checkout without `.repos/`, where `main` covers 9,200 files of code and this covers 10,046 files of everything:
query 8.8 -> 8.4 ms, 26 -> 22 ms of CPU; **cold build 2.4 -> 3.0 s, 15.6 -> 20.5 s of CPU: slower**, for 1.8 times the chunks.

- **Build:** of 18 s of thread time, parsing is 52%, the file vector 18% (nearly all of it tokenization), terms and weights 15%,
  chunks and definitions 11%, sorting 4%; joining the segments takes another 0.47 s on one thread.
- **Query:** the freshness check of the text index, one `lstat` per file, is the largest part: `ng grep` without a match, which is
  little more than that, takes 13 ms of CPU. Ranking takes 5 to 8 ms at the same time, mostly on one thread. A word that no file
  has adds 1 to 2 ms: the typo rule reads every term with its first letter.
- **After an edit** the ranking runs twice: it starts before the freshness check ends, and that check then says that a file has changed.
- **RSS:** 20 MB is the binary itself (`ng --version`), mostly relocated grammar tables.

| section | MB | bytes per chunk |
| --- | ---: | ---: |
| lists: chunk numbers as gaps, weights in one byte, longer than 64 bytes | 28.0 | 94 |
| terms: the dictionary in blocks of 4 KB, with the short lists in them | 11.8 | 40 |
| outlines: lines, headers and definitions of every file (8.3), vectors (2.5) | 10.8 | 36 |
| files: path, stamp, place | 1.3 | 4 |
| first term of every block | 0.1 | |

`--hidden` on t3code (34,000 files): index 111 MB, warm query 19 ms, build 5 s more, 566 MB peak for both scopes together.

## The file vector stays

Same code path, each variant with the weights that 017's `fit.py` gives for its features on the dev halves:

| NDCG@10, default scope | without | with | difference [95%] | held-out half only |
| --- | ---: | ---: | --- | --- |
| semble's benchmark | .8417 | .8493 | **+.0076** [-.003, +.018] | -.006 [-.022, +.009] |
| t3code file | .7758 | .7899 | **+.0141** [+.000, +.028] | +.008 [-.006, +.022] |
| t3code span | .6879 | .6984 | **+.0105** [-.001, +.022] | +.004 [-.004, +.013] |

The rule was +.005 on both full sets, and both are above it, so it is in. The evidence is thin: the full sets include the halves
that chose the feature, and on the held-out half of semble's set it loses. It costs 17.1 MB of binary, 2.5 MB of index and
3.5 s of CPU per cold build of t3code; a query does not notice it. To take it out: `vector.rs`, the field in
`Outline`, `Features` and `Weights`, two lines of build.rs, and the 6 weights
`bm 1.24, dens 4.53, shimmer 4.23, def_name 2.53, lang 2.59, is_test -4.01`.

## Phase by phase

### A. Chunks, definitions, scope

`cargo test --release -- --ignored --nocapture benchmark_trees`, 64 trees, 21,107 files, 556,942 chunks:

| | same as the reference |
| --- | --- |
| stems | 121,052 of 121,052 different words of the trees; all entries of both golden.json files |
| chunks with their headers | 20,801 files of 21,107 |
| definitions | 20,844 files of 21,107 |

| files that differ in their chunks | why |
| --- | --- |
| Kotlin 196 of 414, Scala 16 of 429, Swift 4 of 397, PHP 22 of 1,765 (templates) | other versions of the grammar |
| 56: rst, astro, graphql, sql, cmake, erb, gradle and others | no grammar in `ng`: cut by indentation |
| C++ 8 of 1,330 | the tree-sitter runtime, in its error recovery (seen before in 013) |
| 3 lists of versions in nvm, `langref.html.in` in zls | the depth limit, see below |

- **Depth.** `indented` gives up after 100 levels and cuts the file by size, as the reference does after its stack overflow. On
  `zls/tools/langref.html.in` both give 501 chunks. The three nvm files are three levels deep: the reference opens
  them one row at a time because of a mistake in `chunk_indent` (a block that starts above the lowest indent contains its own
  first row again), which makes 1,126 chunks, most of them one line, and is not worth a copy.
- **Scope.** 46 tracked files of t3code and 4 of fastapi are in the reference and not in the default scope: hidden directories that
  are not on the list, and tracked files that an ignore rule matches (`.vscode/`). On fastapi the missing `.agents/skills/` *raises*
  the score: the benchmark labels only code.
- `.sembleignore` and semble's list of ignored directories (`build/`, `dist/`) have no effect any more: the rules are ripgrep's.

### B. Order of BM25F alone

| NDCG@10, all | ours, same files | reference | difference | ours, default scope |
| --- | ---: | ---: | ---: | ---: |
| semble's benchmark | .7535 | .7531 | +.0004 | .7557 |
| t3code file | .7337 | .7339 | -.0002 | .7222 |
| t3code span | .6605 | .6604 | +.0001 | .6502 |

### C. The ranker

| NDCG@10, all | ours, same files | reference | difference | ours, default scope |
| --- | ---: | ---: | ---: | ---: |
| semble's benchmark | .8480 | .8480 | .0000 | .8493 |
| t3code file | .8014 | .8024 | -.0010 | .7899 |
| t3code span | .7087 | .7096 | -.0009 | .6984 |

(The last column includes `--log-ws-events`, which the test asks without a command line.)

| first result, default scope | same chunk | same file | the others |
| --- | ---: | ---: | --- |
| semble's benchmark, 1,251 queries | 99.0% | 99.7% | 9 other lines in Kotlin and Scala (grammars), 4 fastapi files out of scope |
| t3code, 240 queries | 97.5% | 97.9% | 3 files out of scope, 2 near ties in another order, 1 other border in a `.cmake` file |

On the fixture tree every stage is equal to the reference (terms, BM25F, all seven features): `src/search/parity.rs`, part of `mise run check`.

### D. On disk

- Output from the index and from memory is byte for byte equal for 1,251 of 1,251 benchmark queries (`016/parity.py`), and has the
  same 10 chunks for 239 of 239 t3code queries. `tests/search_index.rs` compares 14 queries in three scopes after edits,
  deletions, additions, renames, changed ignore rules and rebuilds, and flips bits in, or cuts, every part of the file.
- There is one format for memory and disk (`segment.rs`). A build makes a segment per 131,072 postings on every thread, in memory,
  and joins them term by term. A changed file is one more segment for that query. The old index is one more source for a rebuild.
- Everything depends on live files only: document frequencies, definers, the dictionary for typos. So a file that has changed
  leaves no trace, at the price of reading the outline of its old state.
- The file list is made from the text index by path. It used to be a list of places in it, which a new text index made useless.

## Choices that the specification leaves open

| | |
| --- | --- |
| `--hidden` | an index of its own. The first such search asks for it with an empty file, and `ng index` then builds it too: `spawn_build` has no way to say so |
| non-ASCII digits like `²` | not part of a word; `\w` of Python has them |
| `[PAD]`, `[CLS]`, `[SEP]` in a text | read as text by the dense tokenizer |
| lock files | also `pnpm-lock.yaml`, which the reference indexes when it is under 1 MB |
| minified files | `*.min.js` is out everywhere; the reference keeps it outside of `dist/` and `build/` |

## Wanted in src/index.rs

1. `spawn_build(root, search)` should take the arguments for `ng index`, so that `--hidden` needs no empty file.
2. Only `ng search --hidden` still needs the table of the hidden directories. It is built with every text index and has 24,000
   entries on t3code; not reading it any more saved 4 ms of CPU per query. It could be built on request.
3. `delta` checks the files that an ignore rule skips too. The search does not need them.

## Not done

- A query that starts with `-` needs `--` before it. clap's `allow_hyphen_values` would take it, but then `-k9` is no longer read.
- CPU of the build: the dense tokenizer could share the table of words that the terms have, about 3 s of CPU on t3code.
- A path that is not UTF-8 is not searched. It was before, on every query anew.
- `ng index` with `--hidden` in use peaks above 400 MB.
- The weak spots that 017 lists are unchanged: Go .823, Rust .768, PHP .808, Java .805 on semble's benchmark, and `nl-code` .439 on t3code.

## Files

From `experiments/bench`, with `BENCH_REPOS` at the benchmark repositories and `experiments/_data` in place:

| command | what |
| --- | --- |
| `HF_HUB_OFFLINE=1 mise x -- uv run --with snowballstemmer python ../019-recipe-port/reference.py bench` | every stage of recipe.py for all queries, and the stems, in `_cache/019` (3 min, under the heavy lock). `fixture ../../tests/recipe` rewrites the expected values of the fixture |
| `cargo test --release -- --ignored --nocapture benchmark_trees` (in the root) | phase A against that |
| `cargo test --release -- --ignored benchmark_queries`, then `mise x -- uv run python ../019-recipe-port/compare.py [ours\|ours-hidden]` | phases B and C |
| `mise x -- python ../019-recipe-port/interval.py A B` | intervals between two directories of `benchmark_queries` |
| `python3 ../019-recipe-port/cost.py OLD NEW DIR [FILE]` | the cost table |

The reference top 10 of 017 is `_cache/017/recipe-top10.json`. The new run of recipe.py that the tables use gives the same NDCG to four
digits on every set; 13 of its 1,491 lists differ in the order of equal scores.

## Verify a revision

Keep a separate checkout and a fresh `experiments/_cache/019` for each revision. Start with
`c93e7fdf9491347fe32efb14839bcf9887e5e2a6` and repeat on the candidate. Record `git rev-parse HEAD`.
Use the same pinned repositories and fair t3code tree on both sides. Generate the reference once with the
command above under `flock ../_cache/heavy.lock`. Copy `reference/` and `stems.txt` unchanged into the
second cache. Check that the absolute roots in the reference still point at those same input trees.

From each checkout root, with the four model files installed, run each selection under the heavy lock.
Stop on failure. The two selections each need one passing test.

```sh
mise x -- flock experiments/_cache/heavy.lock cargo test --locked --release --bin ng benchmark_trees -- --ignored --nocapture
mise x -- flock experiments/_cache/heavy.lock cargo test --locked --release --bin ng benchmark_queries -- --ignored --nocapture
```

Run the following only in a checkout whose exporter writes checksums.

```sh
cd experiments/bench
mise x -- python ../019-recipe-port/compare.py ours
mise x -- python ../019-recipe-port/compare.py ours-hidden
```

Check all 63 semble names from `bench/data/repos.json` plus t3code. For each mode require 1,251 semble
queries and 240 t3code queries, in annotation order including duplicates. Compare the tree diagnostics,
stem counts, and per-extension tables. Compare the JSON arrays in each mode by repository, query position,
and stage against the base. Keep any differences from the historical recipe visible in a separate table.
The base lacks the completeness check. Use empty output directories there, verify the two sets of 64 files
and the query lists before comparing, and discard a partial run.

On the candidate, starting the export invalidates `queries.sha256`. The exporter replaces individual
results and publishes the checksums after both modes finish. Both scorer commands verify both modes and
the references. A missing or stale file, an interrupted export, or a changed input requires a fresh export.
Leave unrelated files in place. Fix missing references at the source before retrying.

## Pair two verified exports

From `experiments/bench`, set `A` and `B` to the absolute paths of two complete export roots.
Each needs its own `queries.sha256`, `reference`, `ours` and `ours-hidden`. Pass the mode directories.

```sh
mise x -- python ../019-recipe-port/interval.py "$A/ours" "$B/ours"
mise x -- python ../019-recipe-port/interval.py "$A/ours" "$B/ours-hidden"
```

The table gives B minus A on dev, test and all. Both commands check every stage and query position,
including repeated questions, in both modes and the references at each root. Wait for writers to finish.
After a failure, regenerate the affected export and retry. Never copy or invent checksums.
The exporter at `c93e7fd` wrote none, so use only the fresh files, counts and order checks above
for that separate base comparison. Neither scorer accepts its exports.

The paired bootstrap still takes 5,000 draws with replacement, sampling semble repositories and then
their queries, or t3code queries directly. It uses Python’s standard library so the required checks can
run without NumPy. Seed 0 gives a different sequence from NumPy’s `default_rng(0)`. The point estimates
use the same differences, but interval endpoints can change. Keep archived intervals with their original run.
