# Benchmarks

Use these results as the baseline for comparing `ng` with ripgrep, ast-grep, semble, and zvec-grep.
The tables cover output, retrieval accuracy, time, and memory.

- [Verdict](#verdict)
- [Comparison setup](#comparison-setup)
- [Method](#method)
- [Results for exact search](#results-for-exact-search)
- [Results for structural search](#results-for-structural-search)
- [Results for accuracy of semantic search](#results-for-accuracy-of-semantic-search)
- [Results for cost of semantic search](#results-for-cost-of-semantic-search)
- [Where time and memory go](#where-time-and-memory-go)
- [What `ng` pays](#what-ng-pays)
- [Losses and ties](#losses-and-ties)
- [Known defects and limits](#known-defects-and-limits)
- [How far to trust these numbers](#how-far-to-trust-these-numbers)
- [Measure again](#measure-again)

[Experiment 049](experiments/049-final-measurement-2/README.md) measured `main` at `4cf4f87` on 2026-12-16.
The binary had `SHA-256` prefix `f630d5e2f992…`. Its samples live in `results/`.

- [Experiment 050](experiments/050-named-files/README.md) measured explicit file paths after another change to `src/grep.rs`.
  It repeated the 320 ripgrep checks from 049. Counts matched and totals differed by at most 3%.
  It kept the earlier structural and semantic measurements because neither path changed.
- Held-out accuracy comes from one run on each set in
  [043](experiments/043-tune-gravitino-velox/README.md) and [044](experiments/044-recipe-043-heldout-3/README.md).
- [Experiment 051](experiments/051-agent-names/README.md) added [guessed names](#guessed-names-from-the-caller) on 2026-12-26.
  Searches without names return the same results as before.

## Verdict

A win requires a 95% interval that excludes a tie in favor of `ng`. Count intervals that include equality as ties.

| Ground | Versus | Metric | Verdict | Numbers |
| --- | --- | --- | --- | --- |
| Exact search, with the index | `ripgrep` 16.0 | Same output | Equal | 315 of 315 checks. 183,600 fuzzed comparisons, 0 different |
| | | Wall time | Won, 315 of 315 | `t3code` 4,572 to 1,422 ms in total. Across eight other trees, 3,146 to 823 ms |
| | | CPU time | Won, 315 of 315 | `t3code` 18,108 to 5,627 ms. Eight trees 8,975 to 2,313 ms |
| | | Peak memory | Won, 315 of 315 | Median on the eight trees 25.2 versus 5.3 MiB. 6.9 versus 5.3 MiB when ripgrep runs without large memory pages |
| Exact search, no index yet | `ripgrep` | Wall time | 2 won, 3 ties | CPU and memory won on 5 of 5 |
| Exact search, one named file | `ripgrep` | Wall time, memory | Won on 17 of 17 with plain output. **Lost** with context, `-U`, and on one long line with `-o` or `-v` | 0.20 to 0.90 of ripgrep. The lost cases 1.06 to 2.8 times |
| | | CPU time | **Lost** on 12 of 17, from 4 MB on | 1.05 to 2.40 times ripgrep because reads copy bytes from the cache |
| Structural search | `ast-grep` 0.51.3 | Same matches and JSON | Equal | 157 of 157 checks, every field of every record |
| | | Wall, CPU, memory | Won, 157 of 157 | `t3code` 17.8 to 5.6 s. Eight trees 22.6 to 8.7 s. C and C++ 19.8 to 9.7 s |
| Semantic search, accuracy | `semble` 0.9.1, zvec-grep 0.3.1 | `NDCG@10`, semble's benchmark | Won | .8853 versus .8556 (semble) and .7922 (zvec-grep) |
| | | `NDCG@10`, 720 held-out queries | Won on each pair of sets | +.055 to +.082 at file level, +.087 to +.109 at span level |
| | | Classes `docs`, `nl-code` | **Tie** | On every held-out set |
| | | `nl-code` with guessed names | Better than `ng` without them | .054 to .350 at file level on 120 held-out queries |
| Semantic search, one process per query | `semble`, zvec-grep | Wall, CPU, memory, build, index size | Won | 5.5 to 6.0 ms versus 723 ms and more. 31 to 32 MB versus 454 MB and more |
| Semantic search, server (`ng mcp`) | Resident semble, zvec-grep daemon | Wall, CPU, memory, freshness | Won | 2.5 to 2.7 ms versus 6.9 to 11.6 ms. 25 to 39 MB versus 440 MB and more |
| `ng search` as a process versus a semble that stays in memory | `semble` | Wall time | 1 won, **2 ties** | Process startup cost |

See [losses and ties](#losses-and-ties) for the exceptions.

## Comparison setup

### Tools

| Tool | Version | Purpose | Invocation |
| --- | --- | --- | --- |
| `ng` | `main` at `4cf4f87` | This project, one static Rust binary of 67 MB | `ng grep`, `ng ast`, `ng search`, `ng mcp` |
| `ripgrep` | 16.0.0 | Regular-expression search | `rg -n` with the same flags |
| `ast-grep` | 0.51.3 | Search by syntax tree | `ast-grep run`, `ast-grep scan`, `--json=stream` |
| `semble` | 0.9.1 | Semantic code search in Python: two static models, fused ranks | CLI and resident `SembleIndex`. All-content mode includes documentation. |
| `zvec-grep` | 0.3.1 | Semantic code search with a vector database | CLI and daemon. Entities cover whole results. Printed lines cover the visible subset. |

### Machine

The benchmark ran alone on an Arm64 Linux virtual machine with nine cores, 11 GB of memory, no GPU,
GCC 15.2, glibc 2.43, and a warm page cache. The results don't cover x86-64, macOS, musl, or older glibc versions.

### Trees

| Tree | Language | Tracked files | Role |
| --- | --- | ---: | --- |
| `t3code` | TypeScript, with vendored repositories | 35,074 | Main corpus for speed. 240 labelled queries, half for tuning, half for testing |
| `semble`'s benchmark | 63 repositories across languages | N/A | Public benchmark of semble: 1,251 queries. 41 repositories for tuning, 22 for testing |
| `juju` | Go | 9,670 | 150 queries. A tuning set since experiment 037 |
| `otp` (OpenTripPlanner) | Java | 5,534 | 150 queries. A tuning set since 037 |
| `iggy` | Rust | 5,296 | 150 queries, **held out** |
| `galaxy` | Python | 9,630 | 150 queries, **held out** |
| `gravitino` | Java | 10,562 | 150 queries. A tuning set since 043 |
| `velox` | C++ | 7,170 | 150 queries. A tuning set since 043 |
| `orchard` (OrchardCore) | C# | 13,482 | 210 queries, **held out** |
| `flow` (flow-php) | PHP | 8,858 | 210 queries, **held out** |

The benchmark defined 30 exact and 15 structural checks for each of the eight other trees
before running `ng` on them.

### Query suites

| Suite | Size | Where |
| --- | --- | --- |
| Exact search on t3code | 62 rows: 31 queries, each with and without `--hidden` | [003](experiments/003-exact-structural-baselines/README.md), `queries.tsv` |
| Structural search on t3code | 17 rows: patterns and rules | The same file |
| Exact and structural checks on eight trees | 240 and 120 | [023](experiments/023-heldout-exact/README.md), [025](experiments/025-fair-labels/README.md), [036](experiments/036-heldout-sets-2/README.md), [042](experiments/042-heldout-sets-3/README.md) |
| C and C++ patterns on velox | 20 | [039](experiments/039-ast-cpp/README.md) |
| Extended index coverage for `-u`, `-uu`, `-uuu`, `--no-ignore`, hidden and absolute paths | 13 | [038](experiments/038-exact-memory/README.md) |
| The walk without an index | 5 | [047](experiments/047-final-measurement/README.md) |
| One named file, 5 bytes to 200 MB, text and binary | 17, and 16 more with other flags | [049](experiments/049-final-measurement-2/README.md), `named.py`. [050](experiments/050-named-files/README.md), `flags.py` |
| Semantic queries for cost | 30 per tree on t3code, juju, galaxy | [029](experiments/029-search-cost/README.md) |
| Semantic queries for accuracy | 1,251 + 240 + 1,320 | [Benchmark harness](experiments/bench/README.md) |

The exact suite covers common and rare literals, regular expressions, Unicode classes, and case sensitivity.
It tests word and line flags, context, counts, file lists, types, globs, multiline patterns, and sorting.

## Method

### Speed and memory

1. Build fresh indexes before timing. Use the same binary across stages.
2. Wait for processor use under 10% and take the shared benchmark lock.
   Record the load and other processes using over a fifth of a core.
3. Randomize tool order in each round to distribute interference.
4. Start each process from a 1 MB parent. A child inherits the parent's initial peak memory.
5. Take medians across rounds for wall time, CPU time (user plus system), and peak resident memory.
6. Divide the median for `ng` by the competitor's median. Compute a 95% bootstrap interval with 2,000 draws.
   An interval under 1 means a win, over 1 a loss, and crossing or touching 1 a tie.
7. For an upper bound over 0.95 on any metric, repeat the check for 30 more rounds and use the second run.
   Repeat close wins too.
8. Measure memory with default settings and again with transparent 2 MB pages (`THP`) off for the competitor.
   The kernel can back each glibc thread heap with a 2 MB page. The same ripgrep search can peak at 14 or 30 MiB.
   Disabling large memory pages favors ripgrep. The `ng` binary already disables them.
9. Compare exit codes and output. For ripgrep, compare sorted lines and require byte equality with `--sort path`.
   Otherwise file order can vary. For ast-grep, compare all JSON fields and require byte equality at the strictest
   level where five reference runs agree. The tools use different plain text formats by design.

### Accuracy

Use normalized discounted cumulative gain at rank 10 (`NDCG@10`). File credit requires the correct file.
Span credit also requires overlap with the labeled lines. Give a direct answer grade 2 and a related location grade 1.
Each set contains equal numbers of queries from each class.

| Class | Target |
| --- | --- |
| `symbol` | Definition of a function, class, type, or constant by name |
| `nl-ident` | Plain language with one identifier |
| `nl-code` | Behavior in words that avoid the target terms |
| `docs` | Documentation or a long comment |
| `config-error` | Definition of an error message, option, flag, or key |
| `cross-lang-misc` | Another file type, such as YAML, SQL, shell scripts, or build files |

- Tune on the training repositories from semble, half the t3code queries, and later on juju, otp, gravitino, and velox.
  Commit the recipe before its single held-out run. Keep held-out queries and failures out of feature design.
- Mix the top five results from each tool and give judges the same rendering with the query and text alone.
  Include hidden calibration examples. Judges repeated 97 to 99% of past verdicts.
- Count unjudged results as misses. Blind follow-ups accepted 2.6% and 2.8% of new results in successive rounds.
  The reported accuracy for `ng` gives a close lower bound.
- Subtract the highest competitor mean from the mean for `ng`. Compare both modes of semble and both forms of zvec-grep.
  Use a paired bootstrap over queries with 200,000 draws and a 95% interval.

## Results for exact search

Divide the `ng` measurement by ripgrep's. Ratios under 1 favor `ng`.

### Indexed queries

| Group | Checks | Same output | Wall, total ms | CPU, total ms | Wall wins | CPU wins | Memory wins | Memory wins without large memory pages |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `t3code` | 62 | 62 | 4,572 to 1,422 | 18,108 to 5,627 | 62 | 62 | 62 | 62 |
| `juju` | 30 | 30 | 384 to 102 | 1,005 to 280 | 30 | 30 | 30 | 30 |
| `otp` | 30 | 30 | 307 to 83 | 643 to 165 | 30 | 30 | 30 | 30 |
| `iggy` | 30 | 30 | 339 to 90 | 776 to 219 | 30 | 30 | 30 | 30 |
| `galaxy` | 30 | 30 | 381 to 85 | 1,014 to 224 | 30 | 30 | 30 | 30 |
| `gravitino` | 30 | 30 | 400 to 110 | 1,265 to 345 | 30 | 30 | 30 | 30 |
| `velox` | 30 | 30 | 358 to 82 | 873 to 200 | 30 | 30 | 30 | 30 |
| `orchard` | 30 | 30 | 605 to 179 | 2,277 to 631 | 30 | 30 | 30 | 30 |
| `flow` | 30 | 30 | 373 to 92 | 1,121 to 249 | 30 | 30 | 30 | 30 |
| `-u`, `-uu`, `-uuu`, `--no-ignore`, hidden and absolute paths | 13 | 13 | 761 to 309 | 3,002 to 1,491 | 13 | 13 | 13 | 13 |

In total, `ng grep` used about 30% of ripgrep's wall and CPU time.
Without large memory pages, `-F Effect.gen .repos` gave the closest memory win at 0.98 [0.91, 0.99].

Selected ratios with intervals follow.

| Query | Wall | CPU | Memory | Memory, no large memory pages |
| --- | --- | --- | --- | --- |
| `-u import` | 0.66 [0.62, 0.72] | 0.79 | 0.47 | 0.70 |
| `-u -F Effect.gen` | 0.44 [0.43, 0.47] | 0.43 | 0.20 | 0.44 |
| `-uuu -F Effect.gen` | 0.40 [0.38, 0.41] | 0.49 | 0.66 | 0.86 |
| `-F Effect.gen /abs/path/t3code` | 0.35 [0.34, 0.36] | 0.38 | 0.21 | 0.45 |
| `--files /abs/path/t3code` | 0.28 [0.28, 0.30] | 0.12 | 0.19 | 0.62 |

### Without an index

The first query in a repository uses ripgrep's walker, as do queries outside repositories without an index
and queries with `NG_NO_INDEX=1`.

| Query | Wall | CPU | Memory | Memory, no large memory pages |
| --- | --- | --- | --- | --- |
| `import` | 0.74 [0.69, 0.77] | 0.92 | 0.66 | 0.98 |
| `--hidden -F Effect.gen` | 0.86 [0.83, 0.90] | 0.94 | 0.61 | **1.00 [0.85, 1.01] tie** |
| `-F zvec_never` (no match) | **1.05 [0.99, 1.10] tie** | 0.96 | 0.40 | 0.87 |
| `--files` | **1.02 [0.95, 1.06] tie** | 0.86 | 0.24 | 0.81 |
| `--hidden --files` | **0.99 [0.96, 1.04] tie** | 0.77 | 0.35 | 0.65 |

Large outputs favor `ng` because its threads can keep working while another thread writes.
For small outputs, the tools do similar work.

### One explicit file path

[Experiment 050](experiments/050-named-files/README.md) ran `ng grep PATTERN FILE` for 60 rounds.
Ripgrep maps the file into memory. Rust requires `unsafe` for mapping, so `ng` reads it.

| File | Wall | CPU | Memory | Wall ms: `rg`, `ng` | CPU ms: `rg`, `ng` |
| --- | --- | --- | --- | --- | --- |
| 5 bytes | 0.60 [0.58, 0.61] | 0.58 | 0.87 | 1.0, 0.6 | 1.0, 0.6 |
| Group of three small files | 0.20 [0.18, 0.23] | 0.40 | 0.19 | 6.4, 1.3 | 3.2, 1.3 |
| Text, 2 MB, no match | 0.70 [0.69, 0.72] | 0.95 | 0.72 | 1.1, 0.8 | 1.1, 1.0 |
| Text, 20 MB, no match | 0.78 [0.77, 0.80] | **1.56 [1.54, 1.58] lost** | 0.21 | 2.0, 1.6 | 1.9, 3.0 |
| Text, 20 MB, some matches | 0.64 [0.63, 0.65] | **1.29 [1.28, 1.30] lost** | 0.21 | 2.7, 1.7 | 2.6, 3.3 |
| Text, 20 MB, `-c`, frequent matches | 0.34 [0.34, 0.35] | 0.81 | 0.21 | 8.1, 2.8 | 8.0, 6.4 |
| Text, 20 MB, frequent matches | 0.57 [0.54, 0.60] | **1.40 [1.36, 1.46] lost** | 0.41 | 13.7, 7.9 | 13.6, 19.0 |
| Text, 200 MB, no match | 0.87 [0.86, 0.87] | **2.40 [2.38, 2.41] lost** | 0.03 | 9.4, 8.2 | 9.4, 22.4 |
| One line of 13 MB, no match | 0.80 [0.77, 0.83] | **1.52 [1.48, 1.57] lost** | 0.28 | 2.0, 1.6 | 2.0, 3.0 |
| One line of 13 MB, printed | 0.68 [0.67, 0.70] | **1.27 [1.26, 1.29] lost** | 0.28 | 2.4, 1.7 | 2.4, 3.0 |
| Binary, 4 MB, no match | 0.76 [0.74, 0.79] | **1.21 [1.16, 1.25] lost** | 0.54 | 1.4, 1.1 | 1.4, 1.6 |
| Binary, 4 MB, match | 0.69 [0.66, 0.71] | **1.05 [1.01, 1.08] lost** | 0.61 | 1.4, 1.0 | 1.3, 1.4 |
| Binary, 20 MB, no match | 0.79 [0.76, 0.82] | **1.60 [1.56, 1.68] lost** | 0.21 | 2.5, 1.9 | 2.4, 3.8 |
| Binary, 20 MB, regular expression, no match | 0.90 [0.88, 0.92] | **1.26 [1.24, 1.29] lost** | 0.22 | 5.4, 4.9 | 5.3, 6.7 |
| Binary, 20 MB, match | 0.86 [0.80, 0.90] | 0.98 [0.93, 1.04], tie | 0.92 | 1.2, 1.0 | 1.1, 1.1 |
| Binary, 20 MB, `-a -c` | 0.62 [0.58, 0.65] | **1.24 [1.16, 1.30] lost** | 0.21 | 3.0, 1.9 | 3.0, 3.7 |
| Binary, 67 MB, no match | 0.86 [0.84, 0.88] | **2.16 [2.09, 2.21] lost** | 0.07 | 4.9, 4.2 | 4.8, 10.3 |
| Won / tie / lost | 17 / 0 / 0 | 4 / 1 / 12 | 17 / 0 / 0 | | |

- With plain output, `ng` won on wall time and memory in all 17 cases.
  It searches pieces in parallel and keeps 64 KB per thread.
- Starting at 4 MB, ripgrep won on CPU time. Reading copies bytes from the page cache. Mapping avoids the copy.
  In a 40-line C comparison, reading pieces cost an extra 0.5 ms at 20 MB and five to six milliseconds at 200 MB.
  At 200 MB ripgrep took 9.7 ms for the entire search. The copy cost remains without memory mapping.

The next table covers flags that prevent this parallel search on the same files.

| File and flags | Wall | CPU | Memory |
| --- | --- | --- | --- |
| Text, 20 MB, `-m1` | 0.61 [0.60, 0.63] | 0.60 | 0.91 |
| Text, 20 MB, regular expression, no match | 0.24 [0.24, 0.25] | **1.08 lost** | 0.24 |
| Text, 20 MB, `--json`, frequent matches | 0.51 [0.50, 0.51] | 0.51 | **1.40 lost** |
| Text, 20 MB, `-b`, frequent matches | 1.01 [0.96, 1.04], tie | 1.01, tie | 0.86 |
| Text, 20 MB, `-C2`, some matches | **1.06 [1.03, 1.08] lost** | **1.06 lost** | 0.21 |
| Text, 20 MB, `-C2`, no match | **1.38 [1.36, 1.39] lost** | **1.39 lost** | 0.20 |
| Text, 20 MB, `-U` with a pattern over a line break | **2.60 [2.54, 2.65] lost** | **2.64 lost** | 0.98 |
| Binary, 4 MB, `-C2`, no match | 1.03 [1.00, 1.06], tie | **1.04 lost** | 0.55 |
| Binary, 4 MB, `--json`, match | **1.36 [1.33, 1.39] lost** | **1.37 lost** | 0.96 |
| Binary, 4 MB, `-U` | **1.56 [1.51, 1.59] lost** | **1.57 lost** | **1.10 lost** |
| One line of 13 MB, `-c` | 0.70 [0.69, 0.72] | **1.37 lost** | 0.28 |
| One line of 13 MB, `-o` | **2.64 [2.56, 2.78] lost** | **3.30 lost** | 1.00, lost |
| One line of 13 MB, `-v` | **2.74 [2.67, 2.82] lost** | **3.46 lost** | 0.99 |
| One line of 13 MB, a pattern without a bound on its length | **2.82 [2.74, 2.91] lost** | **3.53 lost** | 1.00, lost |

The losses amounted to 0.2 to five milliseconds.

### The same output

| Check | Comparisons | Different |
| --- | ---: | ---: |
| The timed checks, sorted lines and exit code | 320 | 0 |
| The same with `--sort path` on both sides, byte for byte | 320 | 0 |
| Fuzzer with random paths and flags. Compare patterns with `rg -n` before and after edits. | 162,000 (24,916 with the index) | 0 |
| Fuzzer: files of 1 to 3 MB | 21,600 | 0 |
| Fuzzer: named files with `NUL` bytes and long lines (050) | 142,415 | 0 |

## Results for structural search

| Group | Checks | Same records | Wall, total ms | CPU, total ms | Wall wins | CPU wins | Memory wins |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `t3code` | 17 | 17 | 17,839 to 5,561 | 148,858 to 41,531 | 17 | 17 | 17 |
| `juju` | 15 | 15 | 5,477 to 1,965 | 45,700 to 14,640 | 15 | 15 | 15 |
| `otp` | 15 | 15 | 1,170 to 292 | 8,797 to 1,828 | 15 | 15 | 15 |
| `iggy` | 15 | 15 | 2,945 to 1,274 | 23,813 to 9,144 | 15 | 15 | 15 |
| `galaxy` | 15 | 15 | 1,943 to 914 | 14,626 to 5,706 | 15 | 15 | 15 |
| `gravitino` | 15 | 15 | 2,280 to 844 | 18,427 to 5,963 | 15 | 15 | 15 |
| `velox` | 15 | 15 | 3,546 to 1,655 | 27,781 to 11,831 | 15 | 15 | 15 |
| `orchard` | 15 | 15 | 3,395 to 765 | 24,033 to 4,562 | 15 | 15 | 15 |
| `flow` | 15 | 15 | 1,863 to 957 | 9,960 to 3,504 | 15 | 15 | 15 |
| C and C++ patterns on velox | 20 | 20 | 19,798 to 9,743 | 120,475 to 37,822 | 20 | 20 | 20 |

Across the suite, `ng ast` took about 35% of ast-grep's wall time and 30% of its CPU time.
The largest upper bounds reached 0.86 for wall time and 0.92 for memory without large memory pages.

The byte comparison used five runs per tool with `--json=stream`.
Thread scheduling in ast-grep changes file order. Hash maps can change metavariable order within one match.

| Strictest level at which five runs of ast-grep agree | Checks | `ng` equal |
| --- | ---: | ---: |
| The whole output | 8 | 8 |
| The lines of every file, in their order | 88 | 88 |
| The same with keys sorted | 61 | 61 |

The 1,268 argument lists in `tests/ast.rs` produced 0 differences from the ast-grep binary.

## Results for accuracy of semantic search

The tables report `NDCG@10`. The best competitor has the highest mean for the comparison.

### Whole sets

| Set | Status | Queries | `ng` file / span | `ng` minus the best other, file | Span | |
| --- | --- | ---: | --- | --- | --- | --- |
| `semble`'s benchmark, all 63 repositories | Public | 1,251 | .8853 | +.030 [+.013, +.048] semble (.8556) | N/A | Won |
| The same, the 22 test repositories | Test | N/A | .8725 | +.036 [+.005, +.070] semble | N/A | Won |
| `t3code`, test half | Test | 133 | .793 / .706 | +.146 [+.100, +.193] | +.135 [+.078, +.194] | Won |
| `iggy` + galaxy | **Held out** | 300 | .500 / .450 | +.082 [+.050, +.116] zvec-grep | +.087 [+.055, +.120] | Won |
| `orchard` + flow | **Held out** | 420 | .518 / .463 | +.055 [+.033, +.077] semble, all content | +.109 [+.080, +.139] | Won |
| `gravitino` + velox | Tuning | 300 | .480 / .427 | +.043 [+.018, +.068] | +.050 [+.023, +.077] | Won, training data |
| `juju` | Tuning | 150 | N/A | +.111 [+.068, +.156] | +.138 [+.096, +.184] | Won, training data |
| `otp` | Tuning | 150 | N/A | +.049 [+.015, +.083] | +.035 [-.001, +.072] | File won, span a tie |
| `velox` alone | Tuning | 150 | N/A | +.020 [-.017, +.056] | +.056 [+.012, +.100] | File a tie, span won |

On semble's benchmark, zvec-grep scored .7922 for whole entities and .7858 for printed lines.
Using ripgrep as a ranker gave .5926.

Training results measure the fit to familiar repositories. Use held-out rows to estimate performance on new ones.

### Individual held-out sets

| Set | `ng` file | Best other, file | Difference | `ng` span | Best other, span | Difference |
| --- | ---: | --- | --- | ---: | --- | --- |
| `iggy` (Rust) | .477 | .423 zvec-grep | +.054 [+.016, +.095] | .434 | .376 zvec-grep | +.058 [+.019, +.100] |
| `galaxy` (Python) | .523 | .412 zvec-grep | +.111 [+.060, +.163] | .466 | .351 zvec-grep | +.115 [+.066, +.167] |
| `orchard` (C#) | .523 | .457 semble, all content | +.067 [+.038, +.097] | .464 | .340 semble, all content | +.124 [+.083, +.167] |
| `flow` (PHP) | .512 | .469 semble, all content | +.043 [+.011, +.076] | .463 | .393 zvec-grep | +.069 [+.028, +.112] |

### By class, held out

`ng` minus the best other tool.

| Class | `iggy` + galaxy, file / span | `orchard` + flow, file / span |
| --- | --- | --- |
| `symbol` | +.050 [+.000, +.111] **tie** / won | +.080 [+.031, +.136] won / +.125 [+.060, +.195] won |
| `nl-ident` | Won / won | +.089 [+.029, +.153] won / +.256 [+.158, +.356] won |
| `config-error` | +.106 [+.012, +.199] won / +.133 [+.047, +.223] won | +.103 [+.051, +.157] won / +.048 [-.018, +.116] **tie** |
| `cross-lang-misc` | Won / won | +.035 [-.020, +.091] **tie** / +.037 [-.018, +.095] **tie** |
| `docs` | +.031 [-.057, +.126] **tie** / +.030 [-.051, +.117] **tie** | -.003 [-.060, +.050] **tie** / +.046 [-.022, +.119] **tie** |
| `nl-code` | -.007 [-.060, +.034] **tie** / -.004 [-.045, +.028] **tie** | -.003 [-.029, +.020] **tie** / -.005 [-.046, +.030] **tie** |

- No held-out class met the threshold for a loss.
- All tools struggled with `nl-code`. On iggy + galaxy, `ng` scored .037 at file level.
  These queries avoid words from the target.
  All tools missed the labeled file in their first ten results for about a quarter of held-out queries.
- The loss by class came from `docs` on velox, a training set. The span score difference from semble
  with all content reached −.117 [−.231, −.016].

### Guessed names from the caller

The caller of `ng search` can add 5 to 10 names that the answer might contain. In
[experiment 051](experiments/051-agent-names/README.md), Claude Opus 5.6 wrote them from the question and the programming language alone.
The recipe ran once on the 720 held-out queries, after a commit fixed it.

| Class | Without names, file / span | With names, file / span | Difference, file | Span |
| --- | --- | --- | --- | --- |
| All | .510 / .458 | .636 / .567 | +.126 [+.105, +.148] | +.109 [+.089, +.130] |
| `nl-code` | .054 / .032 | .350 / .285 | +.297 [+.236, +.359] | +.254 [+.196, +.315] |
| `cross-lang-misc` | .190 / .187 | .396 / .379 | +.206 [+.144, +.272] | +.192 [+.129, +.257] |
| `docs` | .373 / .263 | .513 / .400 | +.141 [+.080, +.203] | +.137 [+.075, +.201] |
| `config-error` | .565 / .466 | .664 / .526 | +.100 [+.050, +.152] | +.060 [+.014, +.109] |
| `nl-ident` | .900 / .823 | .912 / .836 | +.012 [+.000, +.029] | +.012 [+.000, +.029] |
| `symbol` | .981 / .976 | .981 / .976 | .000 | .000 |

- **The model remembers public code.** For definitions in files added after its training, the score at file level rose by
  .238 [.173, .306]. For older files it rose by .448 [.370, .526]. Expect the smaller gain on private code.
- **Model of the caller.** On 119 training queries of `nl-code`, names from Opus 5.6 added +.277, Sonnet 5.6 +.176, and Haiku 5.5 +.112.
- **Wrong names.** Names that belong to another question cost .10 to .28 in the classes without an identifier.
- **Names help the other tools too.** With the names in the question, semble and zvec-grep gained +.27 to +.28 on held-out `nl-code`.
  On the held-out sets with names, `ng` stayed ahead over all classes by +.101 [+.079, +.123] at file level.
  On `nl-code` it tied zvec-grep, +.016 [-.030, +.061].
- **Cost.** On five training trees, names changed wall time by −3% to +3% and CPU time by up to 1.5%. Two of the trees had load from other jobs. The index and memory stay the same.
  The caller writes about 90 more tokens.

## Results for cost of semantic search

The cost suite ran 30 queries in random order over five rounds on t3code, juju, and galaxy.

### One process per query

| | `ng search` | `semble` | `semble`, all content | `zvec-grep` |
| --- | --- | --- | --- | --- |
| Cold build of the index, wall | 1.4 to 2.7 s | 6.4 to 12.1 s | 6.9 to 12.1 s | 76 to 133 s |
| Cold build, CPU | 9.1 to 18.9 s | 13.7 to 27.0 s | 15.9 to 27.0 s | 168 to 312 s |
| Cold build, peak memory | 205 to 340 MB | 1,195 to 2,603 MB | 1,451 to 2,659 MB | 1,778 to 2,082 MB |
| Index on disk | 45 to 72 MB | 225 to 535 MB | 278 to 546 MB | 614 to 1,053 MB |
| Warm query, wall, median | 5.5 to 6.0 ms | 1.31 to 1.88 s | 1.39 to 1.88 s | 723 to 821 ms |
| Warm query, wall, p95 | 7.6 to 11.7 ms | 1.44 to 2.05 s | 1.54 to 2.07 s | 797 to 905 ms |
| Warm query, CPU | 20 to 22 ms | 2.67 to 3.26 s | 2.76 to 3.26 s | 813 to 914 ms |
| Warm query, peak memory | 31 to 32 MB | 454 to 926 MB | 532 to 944 MB | 577 to 633 MB |

The process comparison gave `ng` 27 wins. It ran faster on 30 of 30 queries in each case.

### A tool that stays in memory

The `ng mcp` server kept its index open. A Python process kept the semble object in memory.
The zvec-grep daemon stayed in memory.

| | `ng mcp` | `ng search`, one process each | Resident semble | `zvec-grep` daemon |
| --- | --- | --- | --- | --- |
| Call, wall, median | 2.5 to 2.7 ms | 7.1 to 7.8 ms | 6.9 to 11.6 ms | 21.6 to 35.3 ms |
| Call, wall, p95 | 4.1 to 6.4 ms | 17.7 to 24.2 ms | 76 to 104 ms | 42 to 454 ms |
| Call after one second without work, median | 14.8 to 16.8 ms | 24.4 to 28.6 ms | 21.1 to 36.8 ms | 59.6 to 160 ms |
| CPU per call | 15 to 16 ms | 27 to 30 ms | 168 to 345 ms | 29 to 146 ms |
| Memory between calls | 25 to 39 MB | 0 | 440 to 759 MB | 744 to 1,137 MB |
| First answer that shows an edit of a file | 24 to 29 ms | 31 to 41 ms | 1.9 to 3.1 s, after it loads its index again | 7.5 to 10.4 s |

- Paired differences for `ng mcp` versus resident semble reached −8.9 ms [−59.6, −6.5] on t3code.
  Juju gave −5.6 [−11.1, −4.0] and galaxy gave −4.2 [−6.4, −3.1].
  It won all 18 wall time and 18 CPU comparisons.
- Idle cores slowed each tool severalfold after a pause. The pause reflects an agent's time between calls.
- Starting `ng search` per query still beat resident semble on t3code (−3.8 ms).
  The results tied on juju (−1.0 [−6.6, +0.6]) and galaxy (+0.9 [−1.3, +2.3]).
- Each `ng` call checked the disk. Resident semble needed a reload to show edits.
- After 1,100 calls, `ng mcp` used 45 to 48 MB.

## Where time and memory go

The [architecture guide](ARCHITECTURE.md) traces the work that `ng` moves to indexing and build time.

### Exact search

A rare literal can narrow 35,000 files to a short list of candidates through trigram postings.
Ripgrep opens each file. The index supplies the list of paths without another walk or another pass over ignore rules.
A `stat` call checks size, times, and inode. Changed directories reveal new files. Changed files get a fresh search.

The byte count determines the number of threads, up to eight. Each uses one searcher and small buffers.
The query reads index tables in blocks. Workers group up to 16 small files and split large files at line ends.
Passing a token to the writer avoids holding a lock during output, which helps when most files match.
Static linking saves the loader's 0.2 ms and 1.3 MiB per run. The heap avoids 2 MB pages.

### Structural search

A pattern such as `useEffect($$$)` requires `useEffect`. The index and a byte check rule out files before parsing.
The reference tool parses each file of the language. Fewer active threads reduce the number of live syntax trees,
and workers release output buffers.

The source of ten large grammars includes a pragma that disables optimization. With that pragma, the lexers compare a state
with hundreds of numbers per character. The build prevents the pragma from taking effect.
C++ parsing ran 2.9 times faster.

### Semantic search

Starting Python and loading NumPy and models cost semble 1.3 to 1.9 s per process.
The binary embeds static tables for token lookup without running a neural network.
Queries read term blocks and about a hundred file outlines. Competitors load hundreds of megabytes of index data.

The dense model reranks lexical candidates with one vector per file. Storing vectors per file
cut index size by a factor of 5 to 15. Encoding edits at query time makes them visible on the next call.

The ranker splits identifiers into words and scores 14 file features.
Definition names outweigh comments and comments outweigh code.
Chunks follow definitions. Symbol queries favor definitions and match names across naming styles.

## What `ng` pays

- **Storage and build time.** On t3code the text index took 20 MB and 1.0 s to build (5.4 s CPU, 121 MB peak).
  Hidden directories added 37 MB. The semantic index took 72 MB and 2.7 s (18.9 s CPU, 340 MB peak).
  Ripgrep and ast-grep don't need a disk index.
- **Startup and freshness.** The first query walks the tree and starts a background build.
  A large batch of edits or a format change triggers more work.
  Each query calls `stat` on the files in scope. Measurements cover a warm local disk.
- **Binary size.** The binary includes two models and 25 grammars and takes 67 MB versus 4 MB for ripgrep.
- **Build requirements.** With `libc.a`, static linking leaves 9 random bits for the load address instead of 13.
  The build requires `-D__clang__` for grammar optimization under GCC and `-fno-strict-aliasing`.
  The build script rejects missing flags. Avoiding `unsafe` rules out mapping large files and costs CPU time.
- **Answer length.** Search gives the first hit up to 40 lines of context and the second up to 20.
  The top 5 average about 87 lines. Extra context can answer more of the question at a higher token cost.
- **Model size.** The small models struggle with `nl-code` queries that avoid words from the code.
  Names from the caller close part of the gap.
- **Maintenance.** The measured version had about 11,750 lines. Indexing, freshness checks, and prefilters must preserve
  the reference results. Reviews [014](experiments/014-exact-path-review/README.md),
  [033](experiments/033-astra-review-mcp/README.md), and [046](experiments/046-astra-review-2/README.md)
  found 47 defects in these guarantees.

## Losses and ties

### Measured

1. On explicit file paths from 4 MB up, `ng` took 1.05 to 2.40 times ripgrep's CPU time for text or binary.
   Plain output still won on wall time and memory.
2. Large files with `-C2` took 1.06 to 1.38 times ripgrep's wall time.
   With `-U` across a line break the ratio reached 1.56 to 2.60. A binary match with `--json` took 1.36 times as long.
   Text with frequent matches and `--json` took 1.40 times the memory.
3. A 13 MB line took 2.6 to 2.8 times the wall time with `-o`, `-v`, or an unbounded pattern.
4. A walk with little output tied ripgrep.
5. Starting `ng search` per query tied resident semble on two of three trees.
   After a pause it also tied the all-content mode on the third. CPU time tied the zvec-grep daemon on juju.
6. Held-out results tied for `docs` and `nl-code`. On orchard + flow, `cross-lang-misc` tied, as did `config-error`
   at span level. The `symbol` file score tied on iggy + galaxy and on semble's benchmark near .99.
7. On velox, the `docs` span difference from all-content semble reached −.117 [−.231, −.016].
8. Training sets tied on velox at file level and otp at span level.


[The accuracy breakdown](experiments/047-final-measurement/results/accuracy-not-won.txt).

### By design

- The `ng ast` command rejects `--rewrite` and `-U`. It ignores `sgconfig.yml` and uses a different plain text format.
  Use ast-grep for refactoring.
- The `ng grep` command never reads standard input. It prints line numbers by default and uses path order with an index.
  It rejects unknown flags such as `--binary`. The flags `--no-ignore-vcs`, `--no-ignore-parent`, `-L`, `-d`,
  and `--max-filesize` force a walk.
- The `ng search` command lacks a library interface like semble's Python API.
  It returns chunks targeting 750 bytes plus context. The zvec-grep tool returns whole definitions,
  which can help an agent that needs an entire class.

## Known defects and limits

- Builds and measurements cover Arm64 Linux with GCC 15 and glibc 2.43.
  Testing hasn't covered Clang, glibc before 2.36, musl, macOS, or x86-64.
- Both search binaries panic with `-m 1 -C 2 -v` on a file larger than the buffer due to ripgrep 16's search library.
  A named pipe called `.gitignore` blocks traversal in both tools.
- The Model Context Protocol (MCP) server accepts requests without some fields the 2026-07-28 protocol requires.
- Semantic search skips non-UTF-8 paths, files over 1 MB, and lock files.
- Experiment 019 has two ignored tests that fail without its cache.
- On orchard, `ng search` took 20 ms in an initial run and 8.6 ms later.
  Peak memory varied from 14 to 53 MB across stages in one measurement. The causes remain unknown.
- The exact search benchmarks also informed the choice of piece size and thread count.

## How far to trust these numbers

1. The measurements cover one machine and architecture with a warm page cache.
2. Outside semble's public benchmark, one model wrote queries, initial labels, and verdicts without human review.
   Judge agreement measures repeatability. It can't establish correctness.
3. Tuning started on juju and otp in 037 and on gravitino and velox in 043.
   While held out, gravitino + velox tied at file level with +.023 [−.003, +.048].
   Use iggy, galaxy, orchard, and flow as held-out evidence. Each frozen recipe gets one run.
4. Sets of 150 or 210 queries give about ±.04 or ±.03. Classes of 25 or 35 give about ±.1.
   A tie by class can reflect limited evidence.
5. About 1,900 intervals lack a correction for the number of comparisons. Chance can change close verdicts in either direction.
   Treat a margin of 1 or 2% as a tie.
6. The final accuracy table reuses stored competitor runs.
7. To protect held-out queries, the galaxy cost run used juju queries.
   Compare tools within that run. Avoid comparisons with earlier galaxy runs.
8. The zvec-grep tool reads C# as plain text. Its gap on orchard needn't apply to languages it parses.
9. Judges saw the top 5 while `NDCG` scores 10. Unlabeled results at ranks 6 to 10 count as misses for all tools.
10. The explicit file suite samples a limited range of sizes and patterns.

## Measure again

Run `mise install` for ripgrep and ast-grep.
The [harness](experiments/bench/README.md) and experiment scripts install semble and zvec-grep and download the trees.
Git ignores their directories, `experiments/_data` and `experiments/_cache`.
The script expects the binary at `experiments/_cache/049/ng`.
The [text generator](experiments/048-named-paths/named_text.py) reads `src/grep.rs` from Git history.
Use a clone with commit `4cf4f87` for 048 and 049, and `a4abdfb` for 050.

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

| What | Where |
| --- | --- |
| The measuring tools: quiet machine, random order, intervals | [047](experiments/047-final-measurement/README.md): `stage.sh`, `measure.py`, `spawn.c` |
| Baseline measurements | `experiments/049-final-measurement-2/results/` |
| Accuracy harness, sets and rules for held-out data | [Benchmark harness](experiments/bench/README.md) |
| Building and judging a held-out set | [042](experiments/042-heldout-sets-3/README.md), [041](experiments/041-blind-judging-2/README.md) |
| Ranking recipe and tuning | [043](experiments/043-tune-gravitino-velox/README.md), `src/search/recipe.rs` |
| Methods and decisions | [experiments/JOURNAL.md](experiments/JOURNAL.md) |
| Reviews and reproductions | [033](experiments/033-astra-review-mcp/README.md), [046](experiments/046-astra-review-2/README.md) |

Replace the binary and keep the rest unchanged. Repeat the stages and compare the tables in `results/` with those from 049.
Read [the benchmark rules](experiments/bench/README.md) before using a held-out set. Run each frozen recipe once.
