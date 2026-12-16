# Benchmarks

How `ng` compares with ripgrep, ast-grep, semble and zvec-grep: what was measured, how, who won, why, and what `ng`
pays for it. This page is the baseline. A later measurement is compared with the numbers here.

- [Verdict](#verdict)
- [What was compared](#what-was-compared)
- [Method](#method)
- [Results: exact search](#results-exact-search)
- [Results: structural search](#results-structural-search)
- [Results: accuracy of semantic search](#results-accuracy-of-semantic-search)
- [Results: cost of semantic search](#results-cost-of-semantic-search)
- [Why `ng` is faster with less memory](#why-ng-is-faster-with-less-memory)
- [What `ng` pays](#what-ng-pays)
- [Where `ng` is worse than the tools it is compared with](#where-ng-is-worse-than-the-tools-it-is-compared-with)
- [Known defects and limits](#known-defects-and-limits)
- [How far to trust these numbers](#how-far-to-trust-these-numbers)
- [Measure again](#measure-again)

The numbers come from one build of `ng` (`main` at `4cf4f87`, sha256 `f630d5e2f992…`), measured on 2026-12-16 in
[experiments/049-final-measurement-2](experiments/049-final-measurement-2/README.md). Each sample is in its
`results/`. Two parts have another source:

- **Files that the user names** were measured after one more change to `src/grep.rs`, in
  [050](experiments/050-named-files/README.md). 050 also ran the 320 ripgrep checks of 049 again with its binary: the
  same counts, and totals within 3% of those below. Structural and semantic search were not measured again; their
  code did not change.
- **The accuracy on held-out sets** is quoted from the one run that each set had:
  [043](experiments/043-tune-gravitino-velox/README.md) and [044](experiments/044-recipe-043-heldout-3/README.md).

## Verdict

A result is **won** only if the 95% interval over repeats excludes a tie. Otherwise it is a tie.

| ground | against | metric | verdict | numbers |
| --- | --- | --- | --- | --- |
| exact search, answered by the index | ripgrep 16.0 | same output | equal | 315 of 315 checks; 183,600 fuzzed comparisons, 0 different |
| | | wall time | won, 315 of 315 | t3code 4,572 to 1,422 ms in total; eight other trees 3,146 to 823 ms |
| | | CPU time | won, 315 of 315 | t3code 18,108 to 5,627 ms; eight trees 8,975 to 2,313 ms |
| | | peak memory | won, 315 of 315 | median on the eight trees 25.2 against 5.3 MiB; 6.9 against 5.3 MiB when ripgrep runs without huge pages |
| exact search, no index yet | ripgrep | wall time | 2 won, 3 ties | CPU and memory won on 5 of 5 |
| exact search, one named file | ripgrep | wall time, memory | won on 17 of 17 with plain output; **lost** with context, `-U`, and on one very long line with `-o` or `-v` | 0.20 to 0.90 of ripgrep; the lost cases 1.06 to 2.8 times |
| | | CPU time | **lost** on 12 of 17, from 4 MB on | 1.05 to 2.40 times ripgrep: the bytes are copied, ripgrep maps the file |
| structural search | ast-grep 0.51.3 | same matches and JSON | equal | 157 of 157 checks, every field of every record |
| | | wall, CPU, memory | won, 157 of 157 | t3code 17.8 to 5.6 s; eight trees 22.6 to 8.7 s; C and C++ 19.8 to 9.7 s |
| semantic search, accuracy | semble 0.9.1, zvec-grep 0.3.1 | NDCG@10, semble's benchmark | won | .8853 against .8556 (semble) and .7922 (zvec-grep) |
| | | NDCG@10, 720 held-out queries | won on each pair of sets | +.055 to +.082 at file level, +.087 to +.109 at span level |
| | | classes `docs`, `nl-code` | **tie** | on every held-out set |
| semantic search, one process per query | semble, zvec-grep | wall, CPU, memory, build, index size | won | 5.5 to 6.0 ms against 723 ms and more; 31 to 32 MB against 454 MB and more |
| semantic search, server (`ng mcp`) | resident semble, zvec-grep daemon | wall, CPU, memory, freshness | won | 2.5 to 2.7 ms against 6.9 to 11.6 ms; 25 to 39 MB against 440 MB and more |
| `ng search` as a process against a semble that stays in memory | semble | wall time | 1 won, **2 ties** | a process cannot start in the time a resident tool answers |

Everything that is not won is listed in
[Where `ng` is worse](#where-ng-is-worse-than-the-tools-it-is-compared-with).

## What was compared

### Tools

| tool | version | what it is | how it was run |
| --- | --- | --- | --- |
| `ng` | `main` at `4cf4f87` | this project, one static Rust binary of 67 MB | `ng grep`, `ng ast`, `ng search`, `ng mcp` |
| ripgrep | 16.0.0 | regular-expression search | `rg -n` with the same flags |
| ast-grep | 0.51.3 | search by syntax tree | `ast-grep run`, `ast-grep scan`, `--json=stream` |
| semble | 0.9.1 | semantic code search in Python: two static models, fused ranks | its CLI, and its `SembleIndex` kept in a process ("resident"). "All content" is its mode that also indexes documentation |
| zvec-grep | 0.3.1 | semantic code search with a vector database | its CLI, and its daemon. "Entities" are its whole results, "printed lines" what it shows |

### Machine

One aarch64 Linux VM with 9 cores and 11 GB, no GPU, GCC 15.2, glibc 2.43, warm page cache. No other job ran during the
measurement. Nothing was measured on x86-64, macOS, musl or an older glibc.

### Trees

| tree | language | tracked files | role |
| --- | --- | ---: | --- |
| t3code | TypeScript, with vendored repositories | 35,074 | main corpus for speed; 240 labelled queries, half for tuning, half for testing |
| semble's benchmark | 63 repositories, many languages | – | public benchmark of semble: 1,251 queries; 41 repositories for tuning, 22 for testing |
| juju | Go | 9,670 | 150 queries; a tuning set since experiment 037 |
| otp (OpenTripPlanner) | Java | 5,534 | 150 queries; a tuning set since 037 |
| iggy | Rust | 5,296 | 150 queries, **held out** |
| galaxy | Python | 9,630 | 150 queries, **held out** |
| gravitino | Java | 10,562 | 150 queries; a tuning set since 043 |
| velox | C++ | 7,170 | 150 queries; a tuning set since 043 |
| orchard (OrchardCore) | C# | 13,482 | 210 queries, **held out** |
| flow (flow-php) | PHP | 8,858 | 210 queries, **held out** |

Each of the eight trees below t3code also has 30 checks for exact search and 15 for structural search, written before
`ng` ran on that tree.

### Query suites

| suite | size | where |
| --- | --- | --- |
| exact search on t3code | 62 rows: 31 queries, each with and without `--hidden` | [003](experiments/003-exact-structural-baselines/README.md), `queries.tsv` |
| structural search on t3code | 17 rows: patterns and rules | the same file |
| exact and structural checks on eight trees | 240 and 120 | [023](experiments/023-heldout-exact/README.md), [025](experiments/025-fair-labels/README.md), [036](experiments/036-heldout-sets-2/README.md), [042](experiments/042-heldout-sets-3/README.md) |
| C and C++ patterns on velox | 20 | [039](experiments/039-ast-cpp/README.md) |
| queries that only lately use an index: `-u`, `-uu`, `-uuu`, `--no-ignore`, hidden and absolute paths | 13 | [038](experiments/038-exact-memory/README.md) |
| the walk without an index | 5 | [047](experiments/047-final-measurement/README.md) |
| one named file, 5 bytes to 200 MB, text and binary | 17, and 16 more with other flags | [049](experiments/049-final-measurement-2/README.md), `named.py`; [050](experiments/050-named-files/README.md), `flags.py` |
| semantic queries for cost | 30 per tree on t3code, juju, galaxy | [029](experiments/029-search-cost/README.md) |
| semantic queries for accuracy | 1,251 + 240 + 1,320 | [experiments/bench](experiments/bench/README.md) |

The exact suite covers rare and frequent literals, regular expressions, Unicode classes, case flags, word and line
flags, context, counts, file lists, type and glob filters, multi-line patterns and sorted output.

## Method

### Speed and memory

1. **One binary for everything.** Every index is built new before timing.
2. **A quiet machine.** A stage starts when less than 10% of the processor is busy, and takes a lock that every other
   benchmark of this repository takes too. The load and every foreign process above a fifth of a core are logged.
3. **Random order.** In every round the tools run in a new random order, so a disturbance hits all of them alike.
4. **Each process starts from a parent of 1 MB**, because the peak memory of a child begins with that of its parent.
5. **Metrics per check:** wall time, CPU time (user plus system) and peak resident memory, as medians over the rounds.
6. **Verdict:** the bootstrap interval (2,000 draws, 95%) of the ratio of the medians, `ng` over the competitor.
   Won: the whole interval is below 1. Lost: above 1. Otherwise a tie.
7. **Near results run again.** A check whose upper bound is above 0.95 in any metric runs 30 more rounds, and only
   the second run counts. This rule is applied to near wins too, so it does not favour `ng`.
8. **Memory is measured twice:** against the competitor as it runs, and against the competitor with transparent huge
   pages turned off. glibc gives each thread a heap that the kernel may back with a 2 MB page; ripgrep then peaks at 14
   or at 30 MiB for the same search. Without huge pages is ripgrep's best case, and `ng` runs without them by itself.
9. **"The same output" is stated per ground.** For ripgrep: the sorted lines and the exit code, and byte for byte when
   both sides run with `--sort path` (ripgrep's order of files is otherwise not defined). For ast-grep: every field of
   every JSON record and the exit code, and byte for byte at the strictest level at which five runs of ast-grep agree
   with each other. The text format of `ng ast` differs by design and is not compared.

### Accuracy

1. **Metric:** NDCG@10. At **file level** a result counts if it is in a labelled file. At **span level** it counts
   only if its lines overlap a labelled span, so a tool cannot win by naming the right file with the wrong lines.
2. **Labels have grades:** 2 for the place that answers the query, 1 for a related place.
3. **Six classes of queries**, the same number of each per set:

   | class | what it asks |
   | --- | --- |
   | `symbol` | the definition of a named function, class, type or constant |
   | `nl-ident` | plain words plus one identifier, as agents write them |
   | `nl-code` | behaviour in plain words that avoid every word of the target |
   | `docs` | an answer in documentation or in a long comment |
   | `config-error` | where an error message, option, flag or key is defined |
   | `cross-lang-misc` | an answer in a file of another kind: yaml, SQL, shell, build files |

4. **Tuning and testing are separate.** The ranking was tuned on the tuning repositories of semble's benchmark, on
   half of the t3code queries and, later, on juju, otp, gravitino and velox. A held-out set gets one run of a recipe
   that was frozen by a commit before, and nobody reads its queries or failures to design a feature.
5. **Blind pool.** For each held-out query the top 5 of every tool are mixed, rendered alike and judged by a step that
   sees only the text and the query. Candidates with a known verdict are mixed in, hidden, to calibrate: the judges
   repeat 97 to 99% of the earlier verdicts.
6. **An unjudged result counts as wrong.** A new recipe returns places that no judge has seen. Two rounds of blind
   judging accepted 2.6 and 2.8% of them, so the numbers of `ng` are a lower bound, and a close one.
7. **Verdict:** the paired bootstrap over queries (200,000 draws, 95%) of `ng` minus the best other tool. The best
   other is the best mean of semble, semble with all content, and zvec-grep in both forms.

## Results: exact search

Ratios are `ng` over ripgrep: below 1 is better for `ng`.

### Answered by the index

| group | checks | same output | wall, total ms | CPU, total ms | won in wall, CPU, memory, memory without huge pages |
| --- | ---: | ---: | --- | --- | --- |
| t3code | 62 | 62 | 4,572 to 1,422 | 18,108 to 5,627 | 62, 62, 62, 62 |
| juju | 30 | 30 | 384 to 102 | 1,005 to 280 | 30, 30, 30, 30 |
| otp | 30 | 30 | 307 to 83 | 643 to 165 | 30, 30, 30, 30 |
| iggy | 30 | 30 | 339 to 90 | 776 to 219 | 30, 30, 30, 30 |
| galaxy | 30 | 30 | 381 to 85 | 1,014 to 224 | 30, 30, 30, 30 |
| gravitino | 30 | 30 | 400 to 110 | 1,265 to 345 | 30, 30, 30, 30 |
| velox | 30 | 30 | 358 to 82 | 873 to 200 | 30, 30, 30, 30 |
| orchard | 30 | 30 | 605 to 179 | 2,277 to 631 | 30, 30, 30, 30 |
| flow | 30 | 30 | 373 to 92 | 1,121 to 249 | 30, 30, 30, 30 |
| `-u`, `-uu`, `-uuu`, `--no-ignore`, hidden and absolute paths | 13 | 13 | 761 to 309 | 3,002 to 1,491 | 13, 13, 13, 13 |

In total `ng grep` takes about 30% of ripgrep's wall time and CPU time. The closest win is `-F Effect.gen .repos` in
memory without huge pages: 0.98 [0.91, 0.99].

Some single rows, as ratio with interval:

| query | wall | CPU | memory | memory, no huge pages |
| --- | --- | --- | --- | --- |
| `-u import` | 0.66 [0.62, 0.72] | 0.79 | 0.47 | 0.70 |
| `-u -F Effect.gen` | 0.44 [0.43, 0.47] | 0.43 | 0.20 | 0.44 |
| `-uuu -F Effect.gen` | 0.40 [0.38, 0.41] | 0.49 | 0.66 | 0.86 |
| `-F Effect.gen /abs/path/t3code` | 0.35 [0.34, 0.36] | 0.38 | 0.21 | 0.45 |
| `--files /abs/path/t3code` | 0.28 [0.28, 0.30] | 0.12 | 0.19 | 0.62 |

### Without an index

The first query in a repository, a directory that is not a repository, or `NG_NO_INDEX=1`. `ng` then walks the tree
with the walker that ripgrep uses.

| query | wall | CPU | memory | memory, no huge pages |
| --- | --- | --- | --- | --- |
| `import` | 0.74 [0.69, 0.77] | 0.92 | 0.66 | 0.98 |
| `--hidden -F Effect.gen` | 0.86 [0.83, 0.90] | 0.94 | 0.61 | **1.00 [0.85, 1.01] tie** |
| `-F zvec_never` (no match) | **1.05 [0.99, 1.10] tie** | 0.96 | 0.40 | 0.87 |
| `--files` | **1.02 [0.95, 1.06] tie** | 0.86 | 0.24 | 0.81 |
| `--hidden --files` | **0.99 [0.96, 1.04] tie** | 0.77 | 0.35 | 0.65 |

When there is much to print, `ng` wins, because its threads do not wait for each other to write. When there is little
to print, both tools do the same work.

### One named file

`ng grep PATTERN FILE`. ripgrep maps such a file into memory. `ng` reads it, because a memory map needs `unsafe`.
Measured in [050](experiments/050-named-files/README.md), 60 rounds.

| file | wall | CPU | memory | wall ms: `rg`, `ng` | CPU ms: `rg`, `ng` |
| --- | --- | --- | --- | --- | --- |
| 5 bytes | 0.60 [0.58, 0.61] | 0.58 | 0.87 | 1.0, 0.6 | 1.0, 0.6 |
| three small files | 0.20 [0.18, 0.23] | 0.40 | 0.19 | 6.4, 1.3 | 3.2, 1.3 |
| text, 2 MB, no match | 0.70 [0.69, 0.72] | 0.95 | 0.72 | 1.1, 0.8 | 1.1, 1.0 |
| text, 20 MB, no match | 0.78 [0.77, 0.80] | **1.56 [1.54, 1.58] lost** | 0.21 | 2.0, 1.6 | 1.9, 3.0 |
| text, 20 MB, some matches | 0.64 [0.63, 0.65] | **1.29 [1.28, 1.30] lost** | 0.21 | 2.7, 1.7 | 2.6, 3.3 |
| text, 20 MB, `-c`, many matches | 0.34 [0.34, 0.35] | 0.81 | 0.21 | 8.1, 2.8 | 8.0, 6.4 |
| text, 20 MB, many matches | 0.57 [0.54, 0.60] | **1.40 [1.36, 1.46] lost** | 0.41 | 13.7, 7.9 | 13.6, 19.0 |
| text, 200 MB, no match | 0.87 [0.86, 0.87] | **2.40 [2.38, 2.41] lost** | 0.03 | 9.4, 8.2 | 9.4, 22.4 |
| one line of 13 MB, no match | 0.80 [0.77, 0.83] | **1.52 [1.48, 1.57] lost** | 0.28 | 2.0, 1.6 | 2.0, 3.0 |
| one line of 13 MB, printed | 0.68 [0.67, 0.70] | **1.27 [1.26, 1.29] lost** | 0.28 | 2.4, 1.7 | 2.4, 3.0 |
| binary, 4 MB, no match | 0.76 [0.74, 0.79] | **1.21 [1.16, 1.25] lost** | 0.54 | 1.4, 1.1 | 1.4, 1.6 |
| binary, 4 MB, match | 0.69 [0.66, 0.71] | **1.05 [1.01, 1.08] lost** | 0.61 | 1.4, 1.0 | 1.3, 1.4 |
| binary, 20 MB, no match | 0.79 [0.76, 0.82] | **1.60 [1.56, 1.68] lost** | 0.21 | 2.5, 1.9 | 2.4, 3.8 |
| binary, 20 MB, regular expression, no match | 0.90 [0.88, 0.92] | **1.26 [1.24, 1.29] lost** | 0.22 | 5.4, 4.9 | 5.3, 6.7 |
| binary, 20 MB, match | 0.86 [0.80, 0.90] | 0.98 [0.93, 1.04], tie | 0.92 | 1.2, 1.0 | 1.1, 1.1 |
| binary, 20 MB, `-a -c` | 0.62 [0.58, 0.65] | **1.24 [1.16, 1.30] lost** | 0.21 | 3.0, 1.9 | 3.0, 3.7 |
| binary, 67 MB, no match | 0.86 [0.84, 0.88] | **2.16 [2.09, 2.21] lost** | 0.07 | 4.9, 4.2 | 4.8, 10.3 |
| won / tie / lost | 17 / 0 / 0 | 4 / 1 / 12 | 17 / 0 / 0 | | |

- **Wall time and memory are won on all 17**, because `ng` searches the pieces of a file on several cores and holds
  64 KB per thread instead of the file.
- **CPU time is lost from 4 MB on.** The bytes are copied out of the page cache, and ripgrep's are not. A program of
  40 lines of C that only reads a file in pieces takes 0.5 ms more than one that maps it at 20 MB, and 5 to 6 ms more
  at 200 MB, where ripgrep's whole search takes 9.7 ms. That loss cannot be closed without a memory map.

The same files with flags that do not give plain output, where the pieces cannot be used:

| file and flags | wall | CPU | memory |
| --- | --- | --- | --- |
| text, 20 MB, `-m1` | 0.61 [0.60, 0.63] | 0.60 | 0.91 |
| text, 20 MB, regular expression, no match | 0.24 [0.24, 0.25] | **1.08 lost** | 0.24 |
| text, 20 MB, `--json`, many matches | 0.51 [0.50, 0.51] | 0.51 | **1.40 lost** |
| text, 20 MB, `-b`, many matches | 1.01 [0.96, 1.04], tie | 1.01, tie | 0.86 |
| text, 20 MB, `-C2`, some matches | **1.06 [1.03, 1.08] lost** | **1.06 lost** | 0.21 |
| text, 20 MB, `-C2`, no match | **1.38 [1.36, 1.39] lost** | **1.39 lost** | 0.20 |
| text, 20 MB, `-U` with a pattern over a line break | **2.60 [2.54, 2.65] lost** | **2.64 lost** | 0.98 |
| binary, 4 MB, `-C2`, no match | 1.03 [1.00, 1.06], tie | **1.04 lost** | 0.55 |
| binary, 4 MB, `--json`, match | **1.36 [1.33, 1.39] lost** | **1.37 lost** | 0.96 |
| binary, 4 MB, `-U` | **1.56 [1.51, 1.59] lost** | **1.57 lost** | **1.10 lost** |
| one line of 13 MB, `-c` | 0.70 [0.69, 0.72] | **1.37 lost** | 0.28 |
| one line of 13 MB, `-o` | **2.64 [2.56, 2.78] lost** | **3.30 lost** | 1.00, lost |
| one line of 13 MB, `-v` | **2.74 [2.67, 2.82] lost** | **3.46 lost** | 0.99 |
| one line of 13 MB, a pattern without a bound on its length | **2.82 [2.74, 2.91] lost** | **3.53 lost** | 1.00, lost |

In absolute terms the lost cases are 0.2 to 5 ms.

### The same output

| check | comparisons | different |
| --- | ---: | ---: |
| the timed checks, sorted lines and exit code | 320 | 0 |
| the same with `--sort path` on both sides, byte for byte | 320 | 0 |
| fuzzer: random flags, patterns and paths against `rg -n`, also after edits of the tree | 162,000 (24,916 answered by the index) | 0 |
| fuzzer: files of 1 to 3 MB | 21,600 | 0 |
| fuzzer: named files with NUL bytes and very long lines (050) | 142,415 | 0 |

## Results: structural search

| group | checks | same records | wall, total ms | CPU, total ms | won in wall, CPU, memory |
| --- | ---: | ---: | --- | --- | --- |
| t3code | 17 | 17 | 17,839 to 5,561 | 148,858 to 41,531 | 17, 17, 17 |
| juju | 15 | 15 | 5,477 to 1,965 | 45,700 to 14,640 | 15, 15, 15 |
| otp | 15 | 15 | 1,170 to 292 | 8,797 to 1,828 | 15, 15, 15 |
| iggy | 15 | 15 | 2,945 to 1,274 | 23,813 to 9,144 | 15, 15, 15 |
| galaxy | 15 | 15 | 1,943 to 914 | 14,626 to 5,706 | 15, 15, 15 |
| gravitino | 15 | 15 | 2,280 to 844 | 18,427 to 5,963 | 15, 15, 15 |
| velox | 15 | 15 | 3,546 to 1,655 | 27,781 to 11,831 | 15, 15, 15 |
| orchard | 15 | 15 | 3,395 to 765 | 24,033 to 4,562 | 15, 15, 15 |
| flow | 15 | 15 | 1,863 to 957 | 9,960 to 3,504 | 15, 15, 15 |
| C and C++ patterns on velox | 20 | 20 | 19,798 to 9,743 | 120,475 to 37,822 | 20, 20, 20 |

`ng ast` takes about 35% of ast-grep's wall time and 30% of its CPU time. No check is near a tie: the highest upper
bound is 0.86 in wall time and 0.92 in memory without huge pages.

Byte for byte, `--json=stream`, five runs of each side. ast-grep does not print the same bytes twice: its threads
decide the order of the files, and a hash map the order of several metavariables of one match.

| strictest level at which five runs of ast-grep agree | checks | `ng` equal |
| --- | ---: | ---: |
| the whole output | 8 | 8 |
| the lines of every file, in their order | 88 | 88 |
| the same with keys sorted | 61 | 61 |

Also: 1,268 argument lists in `tests/ast.rs` against the ast-grep binary, 0 different.

## Results: accuracy of semantic search

NDCG@10. "Best other" is named in the last column.

### Whole sets

| set | status | queries | `ng` file / span | `ng` minus the best other, file | span | |
| --- | --- | ---: | --- | --- | --- | --- |
| semble's benchmark, all 63 repositories | public | 1,251 | .8853 | +.030 [+.013, +.048] semble (.8556) | – | won |
| the same, the 22 test repositories | not tuned on | – | .8725 | +.036 [+.005, +.070] semble | – | won |
| t3code, test half | not tuned on | 133 | .793 / .706 | +.146 [+.100, +.193] | +.135 [+.078, +.194] | won |
| iggy + galaxy | **held out** | 300 | .500 / .450 | +.082 [+.050, +.116] zvec-grep | +.087 [+.055, +.120] | won |
| orchard + flow | **held out** | 420 | .518 / .463 | +.055 [+.033, +.077] semble, all content | +.109 [+.080, +.139] | won |
| gravitino + velox | tuning | 300 | .480 / .427 | +.043 [+.018, +.068] | +.050 [+.023, +.077] | won, in-sample |
| juju | tuning | 150 | – | +.111 [+.068, +.156] | +.138 [+.096, +.184] | won, in-sample |
| otp | tuning | 150 | – | +.049 [+.015, +.083] | +.035 [-.001, +.072] | file won, span a tie |
| velox alone | tuning | 150 | – | +.020 [-.017, +.056] | +.056 [+.012, +.100] | file a tie, span won |

On semble's benchmark zvec-grep has .7922 with whole entities and .7858 with its printed lines, and ripgrep used as a
ranker has .5926.

A result on a tuning set says how far the tuning went. It is not evidence for a new repository. The held-out rows are.

### The four held-out sets, one by one

| set | `ng` file | best other, file | difference | `ng` span | best other, span | difference |
| --- | ---: | --- | --- | ---: | --- | --- |
| iggy (Rust) | .477 | .423 zvec-grep | +.054 [+.016, +.095] | .434 | .376 zvec-grep | +.058 [+.019, +.100] |
| galaxy (Python) | .523 | .412 zvec-grep | +.111 [+.060, +.163] | .466 | .351 zvec-grep | +.115 [+.066, +.167] |
| orchard (C#) | .523 | .457 semble, all content | +.067 [+.038, +.097] | .464 | .340 semble, all content | +.124 [+.083, +.167] |
| flow (PHP) | .512 | .469 semble, all content | +.043 [+.011, +.076] | .463 | .393 zvec-grep | +.069 [+.028, +.112] |

### By class, held out

`ng` minus the best other tool.

| class | iggy + galaxy, file / span | orchard + flow, file / span |
| --- | --- | --- |
| `symbol` | +.050 [+.000, +.111] **tie** / won | +.080 [+.031, +.136] won / +.125 [+.060, +.195] won |
| `nl-ident` | won / won | +.089 [+.029, +.153] won / +.256 [+.158, +.356] won |
| `config-error` | +.106 [+.012, +.199] won / +.133 [+.047, +.223] won | +.103 [+.051, +.157] won / +.048 [-.018, +.116] **tie** |
| `cross-lang-misc` | won / won | +.035 [-.020, +.091] **tie** / +.037 [-.018, +.095] **tie** |
| `docs` | +.031 [-.057, +.126] **tie** / +.030 [-.051, +.117] **tie** | -.003 [-.060, +.050] **tie** / +.046 [-.022, +.119] **tie** |
| `nl-code` | -.007 [-.060, +.034] **tie** / -.004 [-.045, +.028] **tie** | -.003 [-.029, +.020] **tie** / -.005 [-.046, +.030] **tie** |

- No class is lost on a held-out set.
- `nl-code` is near the floor for every tool: `ng` has .037 at file level on iggy + galaxy. These queries avoid every
  word of the target on purpose. For about a quarter of all held-out queries no tool finds the labelled file in its
  first ten results.
- The one loss anywhere: `docs` on velox at span level, -.117 [-.231, -.016] against semble with all content. velox is
  a tuning set.

## Results: cost of semantic search

t3code, juju and galaxy. 30 queries, 5 rounds, random order.

### One process per query

| | `ng search` | semble | semble, all content | zvec-grep |
| --- | --- | --- | --- | --- |
| cold build of the index, wall | 1.4 to 2.7 s | 6.4 to 12.1 s | 6.9 to 12.1 s | 76 to 133 s |
| cold build, CPU | 9.1 to 18.9 s | 13.7 to 27.0 s | 15.9 to 27.0 s | 168 to 312 s |
| cold build, peak memory | 205 to 340 MB | 1,195 to 2,603 MB | 1,451 to 2,659 MB | 1,778 to 2,082 MB |
| index on disk | 45 to 72 MB | 225 to 535 MB | 278 to 546 MB | 614 to 1,053 MB |
| warm query, wall, median | 5.5 to 6.0 ms | 1.31 to 1.88 s | 1.39 to 1.88 s | 723 to 821 ms |
| warm query, wall, p95 | 7.6 to 11.7 ms | 1.44 to 2.05 s | 1.54 to 2.07 s | 797 to 905 ms |
| warm query, CPU | 20 to 22 ms | 2.67 to 3.26 s | 2.76 to 3.26 s | 813 to 914 ms |
| warm query, peak memory | 31 to 32 MB | 454 to 926 MB | 532 to 944 MB | 577 to 633 MB |

All 27 differences are won, and `ng` is faster on 30 of 30 queries each time.

### A tool that stays in memory

`ng mcp` is a server that keeps the index open. semble is kept as an object in a Python process, zvec-grep as its
daemon.

| | `ng mcp` | `ng search`, one process each | resident semble | zvec-grep daemon |
| --- | --- | --- | --- | --- |
| call, wall, median | 2.5 to 2.7 ms | 7.1 to 7.8 ms | 6.9 to 11.6 ms | 21.6 to 35.3 ms |
| call, wall, p95 | 4.1 to 6.4 ms | 17.7 to 24.2 ms | 76 to 104 ms | 42 to 454 ms |
| call after one second without work, median | 14.8 to 16.8 ms | 24.4 to 28.6 ms | 21.1 to 36.8 ms | 59.6 to 160 ms |
| CPU per call | 15 to 16 ms | 27 to 30 ms | 168 to 345 ms | 29 to 146 ms |
| memory between calls | 25 to 39 MB | 0 | 440 to 759 MB | 744 to 1,137 MB |
| first answer that shows an edit of a file | 24 to 29 ms | 31 to 41 ms | 1.9 to 3.1 s, after it loads its index again | 7.5 to 10.4 s |

- `ng mcp` against resident semble: -8.9 ms [-59.6, -6.5] on t3code, -5.6 [-11.1, -4.0] on juju, -4.2 [-6.4, -3.1] on
  galaxy. Won on all 18 comparisons of wall time and all 18 of CPU time.
- After a pause every tool is several times slower, because the cores of the VM sleep. An agent pauses between calls,
  so this row is the realistic one.
- `ng search` as a process against resident semble: won on t3code (-3.8 ms), ties on juju (-1.0 [-6.6, +0.6]) and
  galaxy (+0.9 [-1.3, +2.3]).
- Every answer of `ng` was compared with the disk. A resident semble answers from the index it loaded, and does not
  show an edit until it loads again.
- After 1,100 calls `ng mcp` has 45 to 48 MB.

## Why `ng` is faster with less memory

The tools it is compared with do more work per query than the query needs. `ng` moves that work to an index and to
build time. [ARCHITECTURE.md](ARCHITECTURE.md) has each path step by step.

### Exact search

1. **An index of trigrams says which files can match.** A regular expression is turned into a condition on three-byte
   pieces that every matching file meets. `ng` opens only those files. ripgrep opens and reads every file. For a rare
   word that is a handful of files instead of 35,000.
2. **The index holds the list of files**, so there is no walk of the tree: no directory is listed and no ignore file
   is parsed again.
3. **The index is checked with `stat` only.** For every file the size, times and inode are compared with the disk.
   A changed file is searched directly, a new one is found through its directory. Nothing is read to learn that
   nothing changed.
4. **Less memory, because less is open at a time:** eight threads at most, small buffers, one searcher per thread, the
   number of threads chosen by the bytes to search, and the tables of the index read in blocks instead of whole.
5. **Threads do not wait to print.** A thread hands over a token instead of holding a lock while it writes, and
   sixteen small files are one task. That is what wins the queries that match in nearly every file.
6. **Large files are searched in pieces on all cores**, cut at line ends.
7. **Start-up:** a static binary needs no dynamic loader (0.2 ms and 1.3 MiB of every run), and the heap gets no 2 MB
   pages.

### Structural search

1. **Most files are never parsed.** A pattern such as `useEffect($$$)` can only match a file that contains
   `useEffect`. `ng` derives that condition from the pattern or rule, asks the index for the files, and checks the
   bytes of a file before it parses it. ast-grep parses every file of the language.
2. **Faster parsers.** Ten of the largest grammars turn the optimizer off with a pragma. With the compiler here their
   lexer then compares a state with hundreds of numbers per character. `ng` is built so that the pragma does not
   apply: C++ parses 2.9 times faster.
3. **Less memory:** fewer threads hold fewer syntax trees at a time, and output buffers are returned.

### Semantic search

1. **No interpreter and no model runtime.** semble starts Python, imports numpy and loads its models for every
   process: 1.3 to 1.9 s. `ng` has both models in its binary as flat tables that are used in place, so a query starts
   in the time a small program starts.
2. **The models are static.** No neural network runs at query time. A token is looked up in a table.
3. **The index is read in pieces.** A query reads the blocks of its own terms and the outlines of about a hundred
   candidate files. The competitors load an index of hundreds of megabytes into memory.
4. **One small vector per file, not one per chunk.** The dense model orders candidates that the lexical ranking
   brought. That is why the index is 5 to 15 times smaller.
5. **Changed files are laid over the index**, encoded at query time, instead of a rebuild. That is why an edit shows
   in the next call.
6. **Accuracy comes from knowing code, not from a larger model:** identifiers are split into words, a name weighs
   more than a comment and a comment more than code, a symbol query shows the definition first, a name written in
   another style still matches, and a file is ranked by fourteen properties. Chunks follow definitions.

## What `ng` pays

1. **An index on disk and the time to build it.** On t3code the text index is 20 MB and takes 1.0 s (5.4 s of CPU,
   121 MB), the index of hidden directories 37 MB more, the semantic index 72 MB and 2.7 s (18.9 s of CPU, 340 MB).
   ripgrep and ast-grep need nothing on disk.
2. **The first query in a repository is not faster.** It walks as ripgrep does and starts the build in the
   background. The gain begins with the second query.
3. **A background process** that takes processor time once per repository and again after many changes, and after
   every change of the index format.
4. **Every query calls `stat` on every file it covers.** That is cheap on a local disk with a warm cache. It was not
   measured on a network file system or a cold cache.
5. **A binary of 67 MB** against 4 MB for ripgrep: two models and 25 grammars are inside.
6. **A build with conditions:** a static glibc where the build has `libc.a` (the load address then has 9 random bits
   instead of 13), the macro `-D__clang__` under GCC so that the grammars are optimized, and `-fno-strict-aliasing`.
   `build.rs` stops a build without these flags.
7. **No memory map**, because the code has no `unsafe`. This is the cause of the lost CPU time on a named large file.
8. **Longer answers.** The first result of `ng search` shows up to 40 lines around the chunk that matched, the second
   up to 20. The top 5 has about 87 lines. That raises the share of the answer that the agent gets in one call, and it
   costs tokens.
9. **Tiny models only.** No larger model was used anywhere. For questions that share no word with the code this is
   the limit: `nl-code` stays near the floor.
10. **More code to keep right.** About 11,750 lines, with an index format, a freshness check and a prefilter that all
    must give exactly the answer of a tool that has none of them. Three reviews found 47 defects of this kind
    ([014](experiments/014-exact-path-review/README.md), [033](experiments/033-astra-review-mcp/README.md),
    [046](experiments/046-astra-review-2/README.md)).

## Where `ng` is worse than the tools it is compared with

### Measured

1. **CPU time of a named file from 4 MB on:** 1.05 to 2.40 times ripgrep's, text or binary. Wall time and memory are
   won.
2. **A large named file with context flags, `-U` or `--json`:** `-C2` 1.06 to 1.38 times ripgrep's wall time, `-U`
   with a pattern over a line break 1.56 to 2.60, `--json` on a binary file with a match 1.36. `--json` on text with
   many matches takes 1.40 times the memory.
3. **A named file with one line of 13 MB, with `-o`, `-v` or a pattern without a bound on its length:** 2.6 to 2.8
   times the wall time.
4. **The walk without an index when little is printed:** a tie with ripgrep.
5. **`ng search` as one process per query against a semble that stays in memory:** ties on two of three trees. After a
   pause also a tie on the third against semble with all content. Against the daemon of zvec-grep the CPU time is a
   tie on juju.
6. **Classes `docs` and `nl-code`:** ties on every held-out set. `cross-lang-misc`: a tie on orchard + flow.
   `config-error` at span level: a tie on orchard + flow. `symbol` at file level: a tie on iggy + galaxy and on
   semble's benchmark, near the ceiling of .99.
7. **`docs` on velox at span level:** lost to semble with all content, -.117 [-.231, -.016].
8. **Whole tuning sets that are only ties:** velox at file level, otp at span level.

The list by class for every single set is in
[accuracy-not-won.txt](experiments/047-final-measurement/results/accuracy-not-won.txt).

### By design

1. **`ng ast` does not rewrite code.** `--rewrite` and `-U` are errors, and `sgconfig.yml` is not read. ast-grep is
   also a refactoring tool, `ng ast` only finds.
2. **`ng ast` prints another text format** without `--json`.
3. **`ng grep` never reads standard input**, prints line numbers by default, and with an index prints files in the
   order of their paths.
4. **`ng search` has no library interface.** semble can be imported in Python.
5. **zvec-grep returns whole definitions.** `ng search` returns chunks of at most 750 bytes plus context, which is
   less for an agent that wants a whole class.
6. **Several ripgrep flags do not use the index** and walk: `--no-ignore-vcs`, `--no-ignore-parent`, `-L`, `-d`,
   `--max-filesize`.
7. **`ng grep` does not accept every flag of ripgrep.** A flag that it does not know is an error, never a silent
   difference. `--binary` is one of them.

## Known defects and limits

1. **Not built or run anywhere but aarch64 Linux with GCC 15 and glibc 2.43.** Clang, glibc below 2.36, musl, macOS
   and x86-64 are unverified.
2. **`-m 1 -C 2 -v` on a file larger than the buffer panics.** The defect is in the search library of ripgrep 16, and
   ripgrep panics too.
3. **A FIFO named `.gitignore` blocks every walk**, ripgrep's too.
4. **`ng mcp` is lenient with the MCP revision of 2026-07-28:** it answers requests that lack required fields. Left on
   purpose.
5. **Paths that are not UTF-8 are not searched by `ng search`.**
6. **Files over 1 MB and lock files are not in the semantic index.**
7. **Two tests marked `ignored` fail when run:** they are tools of experiment 019 and need its cache.
8. **`ng search` on `orchard` took 20 ms** in one early run and 8.6 ms later. The cause was not looked for.
9. **Thresholds of the exact path** (sizes of pieces, number of threads) were chosen on the same checks that measure
   them.
10. **The peak memory of `ng search` varied from 14 to 53 MB between stages** of one measurement, without a known
    cause.

## How far to trust these numbers

1. **One machine, one architecture, warm page cache.**
2. **One model wrote the queries, the first labels and the verdicts** of every accuracy set but semble's benchmark. No
   person checked them. The agreement of the judges shows that a verdict can be repeated, not that it is right.
3. **Four of the eight sets are tuning sets now.** juju and otp were held out until 037, gravitino and velox until
   043. On the day they were held out, gravitino + velox was a tie: +.023 [-.003, +.048] at file level. Only iggy,
   galaxy, orchard and flow count as evidence, and each recipe may run on them once.
4. **150 or 210 queries per set** give about ±.04 or ±.03, and 25 or 35 per class about ±.1. A tie by class says that
   the set cannot tell, not that the tools are equal.
5. **About 1,900 intervals, no correction for their number.** A few verdicts at the edge are wrong by chance, in both
   directions. Read a verdict that hangs on 1 or 2% as a tie.
6. **The accuracy of the competitors was not measured again** for the final table. Their stored runs were used.
7. **galaxy was asked the queries of juju in the cost measurement**, because its own are held out. Comparisons
   between tools hold. Comparisons of galaxy with an earlier measurement do not.
8. **zvec-grep reads C# as plain text**, so its distance on orchard says nothing about a language that it parses.
9. **The judges saw the top 5, and NDCG looks at 10.** Unlabelled places at ranks 6 to 10 count as wrong for every
   tool.
10. **The named files are a choice of few** sizes and patterns.

## Measure again

`mise install` installs ripgrep and ast-grep. semble and zvec-grep are installed and the trees are downloaded by the
harness in [experiments/bench](experiments/bench/README.md) and by the experiments named below, into
`experiments/_data` and `experiments/_cache`, which git ignores. `all.sh` expects the binary to measure at
`experiments/_cache/049/ng`.

```bash
mise run fetch-models && mise x -- cargo build --release
mkdir -p experiments/_cache/049 && cp target/release/ng experiments/_cache/049/ng
cd experiments/049-final-measurement-2
./all.sh index       # build every index new
./all.sh exact       # exact and structural: suites, eight trees, C and C++, -u and paths, the walk, named files
./all.sh semantic    # cost as a process and resident
./all.sh accuracy    # semble's benchmark and t3code must give the stored rows of the recipe
./all.sh equality    # tests, fuzzers, both reviews
```

| what | where |
| --- | --- |
| the measuring tools: quiet machine, random order, intervals | [047](experiments/047-final-measurement/README.md): `stage.sh`, `measure.py`, `spawn.c` |
| every sample of the baseline | `experiments/049-final-measurement-2/results/` |
| accuracy harness, sets and rules for held-out data | [experiments/bench](experiments/bench/README.md) |
| how a held-out set is built and judged | [042](experiments/042-heldout-sets-3/README.md), [041](experiments/041-blind-judging-2/README.md) |
| the ranking recipe and how it was tuned | [043](experiments/043-tune-gravitino-velox/README.md), `src/search/recipe.rs` |
| every method that was tried, kept or rejected | [experiments/JOURNAL.md](experiments/JOURNAL.md) |
| the two reviews and their reproductions | [033](experiments/033-astra-review-mcp/README.md), [046](experiments/046-astra-review-2/README.md) |

To compare a new build with this baseline, change nothing but the binary, run the stages, and compare the tables of
`results/` with those of 049. A held-out set may be run once per frozen recipe: read
[experiments/bench](experiments/bench/README.md) first.
