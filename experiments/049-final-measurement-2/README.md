# 049: the final measurement again, with the binary after 048

One binary of `ng`, built from `main` at `4cf4f87` (sha256 `f630d5e2f992…`), against ripgrep 16.0.0, ast-grep 0.51.3, semble 0.9.1 and zvec-grep 0.3.1.
It is the static build: `ldd` says `statically linked`, `readelf` shows a position-independent executable without an interpreter.
2026-12-16, 15:04 to 18:14, aarch64 Linux VM, 9 cores, 11 GB, no GPU. Every index was built new. Nothing under `src/` was changed and nothing was tuned.

**A result is won only if the 95% interval over repeats excludes a tie.** Everything that is not won is in [one list](#everything-that-is-not-won).

**Two things to know first:** every check with an index is won now, exact and structural, in all metrics. And there is a loss that nobody had listed: **a binary file that the user names takes 1.7 to 5.5 times ripgrep's time**.

## Summary

| ground | metric | verdict | numbers |
| --- | --- | --- | --- |
| **exact**, with an index | same output | **equal** | 315 of 315 checks, sorted lines and exit code, and byte for byte with `--sort path`; 183,600 fuzzed comparisons, 0 different |
| | wall | **won on 315 of 315** | t3code 4,572 to 1,422 ms in total, eight other trees 3,146 to 823 ms, `-u` and paths 761 to 309 ms |
| | CPU | **won on 315 of 315** | t3code 18,108 to 5,627 ms, eight trees 8,975 to 2,313 ms |
| | memory, as ripgrep runs | **won on 315 of 315** | median on the eight trees 25.2 against 5.3 MiB |
| | memory, ripgrep without huge pages | **won on 315 of 315** | medians on the eight trees 6.9 against 5.3 MiB |
| **exact**, without an index | same output | **equal** | 5 of 5 |
| | wall / CPU / memory | 2 won, **3 ties** / 5 won / 5 won | without huge pages the memory is 4 won, **1 tie** |
| **exact**, large named files, 17 cases | same output | **equal** | 17 of 17 |
| | text: wall / CPU / memory | 8 won, **2 lost** / 4 won, **6 lost** / 9 won, **1 lost** | the 2 are one line of 13 MB |
| | binary: wall / CPU / memory | 1 won, **6 lost** / **7 lost** / 2 won, **2 ties, 3 lost** | 1.7 to 5.5 times the wall time |
| **structural** | same output | **equal** | 157 of 157 checks, every field of every record, the order of `labels` too |
| | wall / CPU | **won on 157 of 157** | t3code 17,839 to 5,561 ms, eight trees 22,619 to 8,666, C and C++ 19,798 to 9,743 |
| | memory | **won on 157 of 157** | also without huge pages for ast-grep |
| **semantic accuracy** | semble's benchmark, NDCG@10 | **won** | .8853 against .8556, +.030 [+.013, +.048]; its class `symbol` is a tie. *`ng` run again with this binary, the rest quoted from 043* |
| | held out, 720 queries | **won** on each pair of sets | *quoted from 043 and 044:* `iggy` + `galaxy` file +.082 [+.050, +.116], span +.087 [+.055, +.120]; `orchard` + `flow` +.055 [+.033, +.077], +.109 [+.080, +.139] |
| | `docs`, `nl-code`, held out | **tie** | *quoted:* on both pairs of sets, at both levels; `cross-lang-misc` too on `orchard` + `flow`. No class is lost there |
| **semantic cost**, a process per query | wall | **won** | 5.5 to 6.0 ms against 1.3 to 1.9 s (semble) and 723 to 821 ms (zvec-grep) |
| | CPU / memory | **won** | 20 to 22 ms against 813 ms and more / 31 to 32 MB against 454 MB and more |
| | cold build: wall, CPU, memory; size of the index | **won** | 1.4 to 2.7 s against 6.4 s and more; 45 to 72 MB against 225 MB and more |
| **semantic cost, resident** | `ng mcp`, wall | **won** against all three | 2.5 to 2.7 ms against 6.9 to 11.6 ms (semble); after a pause 15 to 17 against 21 to 37 ms |
| | `ng mcp`, CPU / memory | **won** | 15 to 16 ms per call against 29 ms and more / 25 to 39 MB against 440 MB and more |
| | first answer that shows an edit | **won** | 24 to 29 ms, semble 1.9 to 3.1 s, the daemon of zvec-grep 7.5 to 10.4 s |
| | `ng search` as a process against a resident semble, wall | **not won** | t3code won, juju and galaxy **ties**: -1.0 ms [-6.6, +0.6], +0.9 ms [-1.3, +2.3] |

## What changed

| | 047 | 048 | 049 |
| --- | --- | --- | --- |
| exact with an index, 315 checks: wall | 310 / 1 / 4 | 315 / 0 / 0 | 315 / 0 / 0 |
| CPU | 312 / 0 / 3 | 315 / 0 / 0 | 315 / 0 / 0 |
| memory | 312 / 1 / 2 | 315 / 0 / 0 | 315 / 0 / 0 |
| memory, no huge pages | 234 / 25 / 56 | 315 / 0 / 0 | 315 / 0 / 0 |
| the same 62 rows in `run.sh`, memory without huge pages | 60 / 2 / 0 | 61 / 1 / 0 | 62 / 0 / 0 |
| walk without an index, 5 checks: wall | 2 / 3 / 0 | 2 / 2 / 1 | 2 / 3 / 0 |
| memory, no huge pages | 3 / 1 / 1 | 5 / 0 / 0 | 4 / 1 / 0 |
| structural, 157 checks: wall, CPU | 156 / 1 / 0 | 137 of 137, C and C++ not run | 157 / 0 / 0 |
| same records, the order of `labels` too | 155 | 137 of 137 | 157 |
| `ng search` as a process against a resident semble, t3code, juju, galaxy | won, tie, lost | – | won, tie, tie |

1. **048 is confirmed.** All its counts with an index come out the same. `-F zvec_never` without an index is a tie here (1.05 [0.99, 1.10]) and was lost there (1.13 [1.03, 1.20]): the same small disadvantage, at the edge of what 30 rounds can show.
   `--hidden -F Effect.gen` in the walk is a tie in memory without huge pages (1.00 [0.85, 1.01], won in 048): the peaks of `ng` fall around 17 and around 21 MiB there, and ripgrep's are at 21.
2. **Closed since 047:** the order of `labels` (sg16, sg17), the invalid pattern cpp-06 (0.79 [0.73, 0.81], a tie before; both print only an error message), one small named file, `-uuu -F Effect.gen`, `orchard-ex-27`, memory on the eight trees.
3. **galaxy, `ng search` against a resident semble: lost to a tie. Do not read this as progress of `ng`.** Its time is 7.8 ms, 7.5 before; semble's went from 4.8 to 6.9 ms with other queries (see below).
4. **New: named binary files.** See stage 2. Not a step back: the binary of 047 is as slow on three of four cases and slower on the fourth.

## How it was measured

- The tools of 047, by path and not as copies: its [stage.sh](../047-final-measurement/stage.sh) (waits for a quiet machine, takes `heavy.lock`, logs the load), [measure.py](../047-final-measurement/measure.py) and [spawn.c](../047-final-measurement/spawn.c). Every check with an upper bound above 0.95 in any metric ran again for 30 rounds, and only the second run counts.
  These were 33 checks, all of ripgrep, 152 in 047.
- **The repeat turned ties into wins, never the other way:** 12 of the 33 had a tie in the first run of 10 rounds, 11 of them in memory and `juju-ex-17` in CPU. 30 rounds give narrower intervals, and no first run had a loss.
- With about 1,900 intervals some are wrong by chance, in both directions. The closest win with an index is `-F Effect.gen .repos`, 0.98 [0.91, 0.99], in memory without huge pages.
- **galaxy was asked the 30 queries of juju in stages 3 and 4.** Its own queries are a held-out set, and the task forbade to open that file; the scripts of 029 and 030 read it. The tree is the same as in 047, the queries are not. Comparisons between tools hold, those with 047 for galaxy do not.

| stage | load (1 min) start, end | processor busy at the start |
| --- | --- | --- |
| indexes | 3.6, 4.1 | 2% |
| 1 and 2, t3code: `run.sh`; without huge pages; `measure.py` | 3.8, 10.2; 9.3, 9.2; 9.2, 9.9 | 4%, 7%, 1% |
| 1 and 2, eight trees: `run.py`; `measure.py` | 9.9, 7.5; 6.9, 5.9 | 5%, 2% |
| 1, C and C++ | 5.9, 3.4 | 3% |
| 2, `-u`, paths, walk | 3.6, 5.2 | 7% |
| 1, bytes (no timing) | 4.9, 4.3 | 1% |
| 2, named files | 2.6, 2.6 | 2% |
| 3 and 4, t3code | 0.6 to 5.3 | 1 to 3% |
| 3 and 4, juju | 0.6 to 4.9 | 1 to 4% |
| 3 and 4, galaxy | 0.3 to 4.3 | 1 to 9% |
| 5 and 6, no timing | – | – |

The load at the start is what the stage before has left: the processor was idle. No other job ran. Services of the machine (`sbh`, the T3 server) took up to 1.4 of the 9 cores for a few seconds at a time, [foreign.log](results/foreign.log); the random order spreads that over all tools.

## 1. Structural

Won / tie / lost. "Same output" is every field of every JSON record and the exit code.

| group | checks | same output | wall | CPU | RSS | RSS, competitor without huge pages | total wall ms | total CPU ms |
| --- | ---: | ---: | --- | --- | --- | --- | --- | --- |
| suite, sg | 17 | 17 | 17 / 0 / 0 | 17 / 0 / 0 | 17 / 0 / 0 | 17 / 0 / 0 | 17,839 to 5,561 | 148,858 to 41,531 |
| juju, sg | 15 | 15 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 5,477 to 1,965 | 45,700 to 14,640 |
| otp, sg | 15 | 15 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 1,170 to 292 | 8,797 to 1,828 |
| iggy, sg | 15 | 15 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 2,945 to 1,274 | 23,813 to 9,144 |
| galaxy, sg | 15 | 15 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 1,943 to 914 | 14,626 to 5,706 |
| gravitino, sg | 15 | 15 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 2,280 to 844 | 18,427 to 5,963 |
| velox, sg | 15 | 15 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 3,546 to 1,655 | 27,781 to 11,831 |
| orchard, sg | 15 | 15 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 3,395 to 765 | 24,033 to 4,562 |
| flow, sg | 15 | 15 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 1,863 to 957 | 9,960 to 3,504 |
| eight trees, sg | 120 | 120 | 120 / 0 / 0 | 120 / 0 / 0 | 120 / 0 / 0 | 120 / 0 / 0 | 22,619 to 8,666 | 173,137 to 57,178 |
| cpp, sg | 20 | 20 | 20 / 0 / 0 | 20 / 0 / 0 | 20 / 0 / 0 | 20 / 0 / 0 | 19,798 to 9,743 | 120,475 to 37,822 |

Nothing is near: the highest upper bound is 0.86 in wall time (cpp-14), 0.81 in CPU, 0.88 in memory and 0.92 without huge pages (flow-st-14, cpp-05). So no structural check needed the second run. `run.sh` of 003 gives 17 of 17 in both modes, `run.py` of 023 120 of 120.

**Byte for byte** ([stable.py](stable.py), 5 runs of each side, `--json=stream`). ast-grep does not print the same bytes every time: its threads decide the order of the files, and a hash map the order of the keys of `metaVariables`. Each check is compared at the strictest level at which 5 runs of ast-grep agree:

| level | checks | `ng` equal |
| --- | ---: | ---: |
| the whole output | 8 | 8 |
| the lines of every file, in their order | 88 | 88 |
| the same, keys sorted, lists in their order | 61 | 61 |

The text form is another one by design (`path:line:column: match`, ast-grep prints whole lines), and is not compared.

## 2. Exact, as a check of 048

Won / tie / lost. "Same output" is the sorted lines and the exit code; byte for byte with `--sort path` on both sides it is 320 of 320 too.

| group | checks | same output | wall | CPU | RSS | RSS, competitor without huge pages | total wall ms | total CPU ms |
| --- | ---: | ---: | --- | --- | --- | --- | --- | --- |
| suite, rg | 62 | 62 | 62 / 0 / 0 | 62 / 0 / 0 | 62 / 0 / 0 | 62 / 0 / 0 | 4,572 to 1,422 | 18,108 to 5,627 |
| juju, rg | 30 | 30 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 384 to 102 | 1,005 to 280 |
| otp, rg | 30 | 30 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 307 to 83 | 643 to 165 |
| iggy, rg | 30 | 30 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 339 to 90 | 776 to 219 |
| galaxy, rg | 30 | 30 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 381 to 85 | 1,014 to 224 |
| gravitino, rg | 30 | 30 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 400 to 110 | 1,265 to 345 |
| velox, rg | 30 | 30 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 358 to 82 | 873 to 200 |
| orchard, rg | 30 | 30 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 605 to 179 | 2,277 to 631 |
| flow, rg | 30 | 30 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 373 to 92 | 1,121 to 249 |
| eight trees, rg | 240 | 240 | 240 / 0 / 0 | 240 / 0 / 0 | 240 / 0 / 0 | 240 / 0 / 0 | 3,146 to 823 | 8,975 to 2,313 |
| moved, rg | 13 | 13 | 13 / 0 / 0 | 13 / 0 / 0 | 13 / 0 / 0 | 13 / 0 / 0 | 761 to 309 | 3,002 to 1,491 |
| walk, rg | 5 | 5 | 2 / 3 / 0 | 5 / 0 / 0 | 5 / 0 / 0 | 4 / 1 / 0 | 148 to 132 | 701 to 631 |

`run.sh` of 003: 62 of 62 in both modes, `rgh27` 0.92 [0.81, 0.97] in memory without huge pages. `run.py` of 023, the fastest of three runs and no interval: 240 of 240 the same, total wall 3,061 to 838 ms, lower on 239. The one is **`orchard-ex-27`, 31.5 against 29.9 ms**; `measure.py` has it as won, 0.89 [0.81, 0.93], over 30 rounds.

| check | arguments | wall | CPU | RSS | RSS, no huge pages | MiB: competitor, without huge pages, `ng` |
| --- | --- | --- | --- | --- | --- | --- |
| moved | `-u import` | 0.66 [0.62, 0.72] | 0.79 [0.77, 0.80] | 0.47 [0.45, 0.48] | 0.70 [0.66, 0.72] | 50.3, 34.1, 23.9 |
| moved | `-u -F Effect.gen` | 0.44 [0.43, 0.47] | 0.43 [0.43, 0.43] | 0.20 [0.20, 0.21] | 0.44 [0.43, 0.45] | 31.5, 14.7, 6.4 |
| moved | `--no-ignore -F Effect.gen` | 0.45 [0.43, 0.47] | 0.41 [0.41, 0.42] | 0.20 [0.19, 0.20] | 0.42 [0.41, 0.43] | 31.4, 14.7, 6.2 |
| moved | `-u --files` | 0.51 [0.50, 0.53] | 0.20 [0.19, 0.22] | 0.20 [0.20, 0.20] | 0.74 [0.72, 0.76] | 24.5, 6.6, 4.9 |
| moved | `-uu import` | 0.67 [0.65, 0.69] | 0.75 [0.73, 0.76] | 0.50 [0.47, 0.52] | 0.61 [0.57, 0.66] | 76.1, 62.5, 38.1 |
| moved | `-uu -F yield*` | 0.67 [0.65, 0.69] | 0.56 [0.55, 0.57] | 0.50 [0.47, 0.51] | 0.59 [0.55, 0.63] | 68.2, 57.8, 33.9 |
| moved | `-uuu -F Effect.gen` | 0.40 [0.38, 0.41] | 0.49 [0.49, 0.50] | 0.66 [0.62, 0.68] | 0.86 [0.83, 0.91] | 41.8, 31.9, 27.5 |
| moved | `-uuu -F zvec_never` | 0.21 [0.21, 0.22] | 0.40 [0.40, 0.41] | 0.17 [0.16, 0.18] | 0.25 [0.24, 0.25] | 42.3, 29.3, 7.2 |
| moved | `-F Effect.gen .repos` | 0.46 [0.44, 0.47] | 0.45 [0.44, 0.45] | 0.47 [0.46, 0.49] | 0.98 [0.91, 0.99] | 30.3, 14.7, 14.3 |
| moved | `name .github` | 0.35 [0.33, 0.37] | 0.71 [0.69, 0.77] | 0.23 [0.22, 0.23] | 0.92 [0.92, 0.93] | 24.1, 6.1, 5.6 |
| moved | `-F Effect.gen …/t3code` | 0.35 [0.34, 0.36] | 0.38 [0.37, 0.38] | 0.21 [0.21, 0.21] | 0.45 [0.44, 0.45] | 30.3, 14.0, 6.3 |
| moved | `-F ProviderService …/t3code/apps` | 0.31 [0.28, 0.33] | 0.29 [0.28, 0.29] | 0.25 [0.25, 0.26] | 0.74 [0.72, 0.75] | 25.3, 8.7, 6.4 |
| moved | `--files …/t3code` | 0.28 [0.28, 0.30] | 0.12 [0.11, 0.12] | 0.19 [0.19, 0.19] | 0.62 [0.60, 0.64] | 25.2, 7.9, 4.9 |
| walk | `import` | 0.74 [0.69, 0.77] | 0.92 [0.90, 0.95] | 0.66 [0.65, 0.66] | 0.98 [0.97, 0.99] | 49.2, 33.0, 32.3 |
| walk | `--hidden -F Effect.gen` | 0.86 [0.83, 0.90] | 0.94 [0.92, 0.95] | 0.61 [0.52, 0.61] | **1.00 [0.85, 1.01] tie** | 35.0, 21.3, 21.2 |
| walk | `-F zvec_never` | **1.05 [0.99, 1.10] tie** | 0.96 [0.94, 0.98] | 0.40 [0.39, 0.40] | 0.87 [0.85, 0.89] | 30.2, 13.8, 12.1 |
| walk | `--files` | **1.02 [0.95, 1.06] tie** | 0.86 [0.76, 0.92] | 0.24 [0.24, 0.25] | 0.81 [0.78, 0.84] | 25.3, 7.5, 6.1 |
| walk | `--hidden --files` | **0.99 [0.96, 1.04] tie** | 0.77 [0.74, 0.81] | 0.35 [0.34, 0.36] | 0.65 [0.63, 0.68] | 25.3, 13.4, 8.7 |

### Files that the user names

[named.py](named.py), `measure.py` with 60 rounds. The text files are those of 048. The binary ones are ripgrep's own binary (4.4 MB), a pack of git (20 MB) and `ng` (67 MB). Same output on 17 of 17.

| file | wall | CPU | RSS | RSS, no huge pages | wall ms: `rg`, `ng` | CPU ms | MiB |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5 bytes | 0.56 [0.54, 0.58] | 0.55 [0.53, 0.57] | 0.89 [0.88, 0.89] | 0.90 [0.89, 0.90] | 1.0, 0.6 | 1.0, 0.5 | 5.1, 4.5 |
| three small files | 0.20 [0.18, 0.22] | 0.41 [0.34, 0.46] | 0.19 [0.18, 0.19] | 0.73 [0.73, 0.73] | 7.2, 1.4 | 3.6, 1.4 | 24.4, 4.6 |
| 2 MB, no match | 0.70 [0.69, 0.72] | 0.97 [0.96, 0.98] | 0.73 [0.73, 0.74] | 0.74 [0.73, 0.74] | 1.1, 0.8 | 1.1, 1.0 | 7.0, 5.1 |
| 20 MB, no match | 0.76 [0.73, 0.83] | **2.37 [2.29, 2.46] lost** | 0.23 [0.23, 0.24] | 0.23 [0.23, 0.24] | 2.1, 1.6 | 2.0, 4.8 | 24.1, 5.6 |
| 20 MB, some matches | 0.56 [0.52, 0.60] | **1.79 [1.76, 1.89] lost** | 0.23 [0.23, 0.24] | 0.23 [0.23, 0.24] | 2.8, 1.5 | 2.7, 4.8 | 24.1, 5.6 |
| 20 MB, -c, many matches | 0.25 [0.24, 0.27] | 0.93 [0.92, 0.95] | 0.23 [0.23, 0.24] | 0.23 [0.23, 0.24] | 8.2, 2.0 | 8.1, 7.6 | 24.2, 5.6 |
| 20 MB, many matches | 0.64 [0.60, 0.67] | **1.61 [1.58, 1.66] lost** | 0.42 [0.41, 0.42] | 0.42 [0.41, 0.42] | 13.8, 8.8 | 13.7, 21.9 | 24.1, 10.0 |
| 200 MB, no match | 0.83 [0.77, 0.88] | **3.53 [3.44, 3.60] lost** | 0.03 [0.03, 0.03] | 0.03 [0.03, 0.03] | 9.6, 8.0 | 9.5, 33.5 | 195.7, 6.1 |
| one line of 13 MB, no match | **1.71 [1.68, 1.77] lost** | **2.97 [2.87, 3.07] lost** | 0.31 [0.31, 0.32] | 0.32 [0.31, 0.32] | 2.1, 3.6 | 2.0, 5.9 | 17.9, 5.6 |
| one line of 13 MB, printed | **3.24 [3.14, 3.31] lost** | **4.32 [4.18, 4.43] lost** | **1.04 [1.04, 1.04] lost** | **1.04 [1.04, 1.04] lost** | 2.5, 8.1 | 2.4, 10.5 | 17.9, 18.6 |
| binary 4 MB, no match | **1.74 [1.67, 1.78] lost** | **2.03 [1.97, 2.08] lost** | 0.96 [0.96, 0.97] | 0.96 [0.96, 0.97] | 1.4, 2.4 | 1.3, 2.7 | 9.3, 8.9 |
| binary 4 MB, match | **1.74 [1.70, 1.78] lost** | **2.06 [2.03, 2.12] lost** | **1.10 [1.10, 1.12] lost** | **1.10 [1.10, 1.12] lost** | 1.4, 2.4 | 1.3, 2.7 | 8.2, 9.0 |
| binary 20 MB, no match | **3.29 [3.20, 3.37] lost** | **3.67 [3.59, 3.76] lost** | **1.00 [1.00, 1.00] tie** | **1.00 [1.00, 1.00] tie** | 2.3, 7.5 | 2.2, 8.0 | 23.9, 23.8 |
| binary 20 MB, regex, no match | **1.99 [1.95, 2.04] lost** | **2.16 [2.11, 2.20] lost** | **1.00 [1.00, 1.00] tie** | **1.00 [1.00, 1.01] tie** | 5.3, 10.6 | 5.2, 11.2 | 24.5, 24.5 |
| binary 20 MB, match | **5.54 [5.40, 5.73] lost** | **6.21 [6.09, 6.47] lost** | **4.62 [4.60, 4.62] lost** | **4.63 [4.61, 4.69] lost** | 1.2, 6.9 | 1.2, 7.4 | 5.2, 23.9 |
| binary 20 MB, -a -c | 0.55 [0.51, 0.58] | **1.63 [1.53, 1.68] lost** | 0.23 [0.23, 0.24] | 0.23 [0.23, 0.24] | 2.8, 1.5 | 2.7, 4.4 | 23.9, 5.6 |
| binary 67 MB, no match | **4.96 [4.91, 5.06] lost** | **5.25 [5.19, 5.37] lost** | **1.01 [1.00, 1.01] lost** | **1.01 [1.00, 1.01] lost** | 4.3, 21.6 | 4.3, 22.4 | 69.4, 69.8 |

1. **Text: as 048 says.** Wall time is won up to 200 MB, CPU time is lost from 20 MB on but for `-c` with many matches, one line of 13 MB is lost. That line is a little worse here: 1.71 and 3.24 against 1.46 and 2.75 in 048.
2. **Binary files are lost, and no list had them.** The case that 048 closed is a pack that `-uuu` finds in a tree (0.40). Named on the command line, the same kind of file takes 2.0 to 5.5 times the wall time, in memory as much as the file is large.
   The reason is in `src/grep.rs:360`: a named file with a NUL byte is read whole, because ripgrep maps such a file and then looks for NUL bytes in fewer places. ripgrep stops at the first match (1.2 ms, 5 MiB), `ng` has read 20 MB by then. With `-a` the file is searched in pieces, and the wall time is won.
3. It is old: the same four searches with the binary of 047, 60 rounds in one random order ([binary-before.txt](results/binary-before.txt)), ratio to ripgrep without huge pages:

   | file | 047 | now |
   | --- | --- | --- |
   | 4 MB, no match | 1.91 [1.75, 2.03] | 1.61 [1.48, 1.68] |
   | 20 MB, no match | 3.11 [2.99, 3.20] | 2.94 [2.86, 3.04] |
   | 20 MB, match | 4.56 [4.44, 4.74] | 4.38 [4.24, 4.64] |
   | 67 MB, no match | 4.64 [4.58, 4.77] | 4.63 [4.56, 4.77] |

In absolute terms it is 1 ms for 4 MB, 5 to 6 ms for 20 MB, 17 ms for 67 MB.

## 3. Semantic search, one process per query

The scripts of 029 through [semantic.py](semantic.py). The trees of 029, 30 queries, 5 rounds, random order. galaxy with the queries of juju.

| cold build, wall: median (min to max) of 3 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 2.67 s (2.65 s to 2.86 s) | 1.60 s (1.60 s to 1.65 s) | 1.38 s (1.35 s to 1.42 s) |
| semble | 12.1 s (11.9 s to 13.1 s) | 8.16 s (8.12 s to 8.34 s) | 6.39 s (5.68 s to 6.90 s) |
| semble, all content | 12.1 s (12.0 s to 12.2 s) | 8.00 s (7.80 s to 8.55 s) | 6.92 s (6.75 s to 8.51 s) |
| zvec-grep | 132.9 s (132.7 s to 133.7 s) | 80.0 s (79.8 s to 80.1 s) | 76.3 s (73.6 s to 80.3 s) |

| cold build, cpu: median (min to max) of 3 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 18.9 s (18.9 s to 19.4 s) | 11.6 s (11.5 s to 11.7 s) | 9.07 s (8.74 s to 9.38 s) |
| semble | 27.0 s (26.9 s to 29.0 s) | 18.6 s (18.5 s to 19.0 s) | 13.7 s (12.7 s to 14.6 s) |
| semble, all content | 27.0 s (27.0 s to 27.0 s) | 18.6 s (18.4 s to 19.2 s) | 15.9 s (15.3 s to 18.9 s) |
| zvec-grep | 312.4 s (312.3 s to 315.6 s) | 180.0 s (179.9 s to 181.8 s) | 167.8 s (161.8 s to 172.7 s) |

| cold build, rss: median (min to max) of 3 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 340 MB (329 MB to 341 MB) | 205 MB (201 MB to 206 MB) | 255 MB (253 MB to 266 MB) |
| semble | 2,603 MB (2,598 MB to 2,607 MB) | 1,820 MB (1,819 MB to 1,822 MB) | 1,195 MB (1,194 MB to 1,195 MB) |
| semble, all content | 2,659 MB (2,652 MB to 2,662 MB) | 1,884 MB (1,882 MB to 1,885 MB) | 1,451 MB (1,451 MB to 1,452 MB) |
| zvec-grep | 2,082 MB (2,074 MB to 2,118 MB) | 1,824 MB (1,818 MB to 1,829 MB) | 1,778 MB (1,743 MB to 1,781 MB) |

| index on disk | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 72 MB | 45 MB | 45 MB |
| semble | 535 MB | 361 MB | 225 MB |
| semble, all content | 546 MB | 373 MB | 278 MB |
| zvec-grep | 1,053 MB | 669 MB | 614 MB |

| warm query, one process: wall, median (p95) of 150 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 6.0 ms (8.9 ms) | 5.5 ms (7.6 ms) | 5.9 ms (11.7 ms) |
| semble | 1.88 s (2.05 s) | 1.37 s (1.52 s) | 1.31 s (1.44 s) |
| semble, all content | 1.88 s (2.07 s) | 1.43 s (1.54 s) | 1.39 s (1.61 s) |
| zvec-grep | 821 ms (905 ms) | 723 ms (797 ms) | 743 ms (866 ms) |

| warm query, one process: cpu, median (p95) of 150 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 21.5 ms (26.4 ms) | 19.9 ms (24.0 ms) | 21.1 ms (33.1 ms) |
| semble | 3.26 s (3.42 s) | 2.74 s (2.86 s) | 2.67 s (2.79 s) |
| semble, all content | 3.26 s (3.42 s) | 2.80 s (2.91 s) | 2.76 s (2.96 s) |
| zvec-grep | 914 ms (1.00 s) | 813 ms (887 ms) | 835 ms (976 ms) |

| warm query, one process: rss, median (p95) of 150 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 32 MB (37 MB) | 32 MB (36 MB) | 31 MB (37 MB) |
| semble | 926 MB (927 MB) | 651 MB (652 MB) | 454 MB (455 MB) |
| semble, all content | 944 MB (945 MB) | 671 MB (671 MB) | 532 MB (533 MB) |
| zvec-grep | 633 MB (660 MB) | 577 MB (604 MB) | 577 MB (591 MB) |

Won on every row: the intervals of the 27 differences are far from zero ([tables-semantic.md](results/tables-semantic.md)), `ng` is faster on 30 of 30 queries each time, and the ranges of the builds do not touch (3 builds each).

## 4. Resident

30 queries, 5 rounds in blocks of 30 calls, then 60 calls with one second without work before each. The intervals of the CPU time are from [cpu.py](cpu.py), the difference of the means.

| no pause, 150 calls: wall, median (p95) | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` | 2.7 ms (5.0 ms) | 2.5 ms (4.1 ms) | 2.6 ms (6.4 ms) |
| `ng search`, one process each | 7.7 ms (17.7 ms) | 7.1 ms (18.4 ms) | 7.8 ms (24.2 ms) |
| resident semble | 11.6 ms (104 ms) | 8.1 ms (78.4 ms) | 6.9 ms (75.9 ms) |
| resident semble, all content | 11.2 ms (113 ms) | 6.9 ms (78.6 ms) | 6.9 ms (90.0 ms) |
| zvec-grep daemon | 25.6 ms (54.1 ms) | 21.6 ms (42.1 ms) | 35.3 ms (454 ms) |

| difference of the medians, ms | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` minus resident semble | -8.9 [-59.6, -6.5], 30 of 30, won | -5.6 [-11.1, -4.0], 29 of 30, won | -4.2 [-6.4, -3.1], 30 of 30, won |
| `ng mcp` minus resident semble, all content | -8.5 [-60.4, -5.8], 30 of 30, won | -4.4 [-8.1, -3.7], 30 of 30, won | -4.3 [-7.2, -3.3], 30 of 30, won |
| `ng mcp` minus zvec-grep daemon | -22.9 [-24.5, -21.3], 30 of 30, won | -19.1 [-20.3, -17.7], 30 of 30, won | -32.7 [-70.3, -29.2], 30 of 30, won |
| `ng search`, one process each minus resident semble | -3.8 [-54.4, -1.6], 23 of 30, won | -1.0 [-6.6, +0.6], 15 of 30, tie | +0.9 [-1.3, +2.3], 9 of 30, tie |
| `ng search`, one process each minus resident semble, all content | -3.5 [-55.4, -0.9], 23 of 30, won | +0.2 [-3.6, +1.1], 17 of 30, tie | +0.8 [-2.0, +2.0], 9 of 30, tie |
| `ng search`, one process each minus zvec-grep daemon | -17.8 [-19.7, -16.2], 30 of 30, won | -14.5 [-15.7, -13.0], 30 of 30, won | -27.6 [-65.2, -23.8], 30 of 30, won |

| CPU per call, mean | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` | 15.1 ms | 15.6 ms | 15.5 ms |
| `ng search`, one process each | 27.9 ms | 26.8 ms | 30.1 ms |
| resident semble | 345 ms | 193 ms | 168 ms |
| resident semble, all content | 346 ms | 195 ms | 197 ms |
| zvec-grep daemon | 38.9 ms | 28.8 ms | 146 ms |

| RSS between calls (anonymous), peak | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` | 39 MB (26 MB), 39 MB | 25 MB (12 MB), 25 MB | 32 MB (19 MB), 34 MB |
| resident semble | 759 MB (734 MB), 919 MB | 579 MB (551 MB), 644 MB | 440 MB (413 MB), 447 MB |
| resident semble, all content | 767 MB (742 MB), 937 MB | 579 MB (551 MB), 663 MB | 479 MB (452 MB), 521 MB |
| zvec-grep daemon | 1,022 MB (557 MB), 1,131 MB | 744 MB (435 MB), 833 MB | 1,137 MB (1,090 MB), 1,354 MB |

| one second of pause before every call, 60 calls: wall, median (p95) | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` | 15.8 ms (20.6 ms) | 16.8 ms (22.8 ms) | 14.8 ms (25.3 ms) |
| `ng search`, one process each | 28.6 ms (91.3 ms) | 24.4 ms (56.4 ms) | 27.1 ms (151 ms) |
| resident semble | 36.8 ms (141 ms) | 25.0 ms (117 ms) | 21.1 ms (103 ms) |
| resident semble, all content | 33.1 ms (144 ms) | 26.4 ms (110 ms) | 26.5 ms (122 ms) |
| zvec-grep daemon | 75.4 ms (157 ms) | 59.6 ms (229 ms) | 160 ms (245 ms) |

| difference of the medians, ms | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` minus resident semble | -21.0 [-80.9, -15.1], 30 of 30, won | -8.2 [-18.0, -6.0], 28 of 30, won | -6.2 [-17.3, -3.3], 24 of 30, won |
| `ng mcp` minus resident semble, all content | -17.3 [-76.0, -13.9], 30 of 30, won | -9.5 [-19.3, -7.4], 28 of 30, won | -11.6 [-20.3, -8.9], 29 of 30, won |
| `ng mcp` minus zvec-grep daemon | -59.6 [-63.9, -52.5], 30 of 30, won | -42.7 [-50.0, -37.5], 30 of 30, won | -144.8 [-155.4, -137.3], 30 of 30, won |
| `ng search`, one process each minus resident semble | -8.2 [-68.5, -0.4], 22 of 30, won | -0.6 [-7.1, +2.0], 16 of 30, tie | +6.1 [-3.0, +11.2], 11 of 30, tie |
| `ng search`, one process each minus resident semble, all content | -4.5 [-62.9, +1.1], 18 of 30, tie | -2.0 [-7.3, +0.3], 15 of 30, tie | +0.7 [-4.3, +5.3], 13 of 30, tie |
| `ng search`, one process each minus zvec-grep daemon | -46.8 [-52.2, -37.1], 29 of 30, won | -35.2 [-39.5, -29.2], 30 of 30, won | -132.5 [-142.8, -122.1], 30 of 30, won |

| CPU per call, mean | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` | 61.5 ms | 59.8 ms | 51.8 ms |
| `ng search`, one process each | 92.9 ms | 75.1 ms | 100 ms |
| resident semble | 427 ms | 268 ms | 235 ms |
| resident semble, all content | 418 ms | 280 ms | 263 ms |
| zvec-grep daemon | 112 ms | 98.3 ms | 259 ms |

| latency: CPU per call, ms | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` minus resident semble | -329.7 [-450.0, -214.9], won | -177.3 [-264.3, -102.1], won | -152.6 [-234.1, -83.4], won |
| `ng mcp` minus resident semble, all content | -330.9 [-451.9, -215.5], won | -179.8 [-272.2, -100.0], won | -181.3 [-275.6, -100.7], won |
| `ng mcp` minus zvec-grep daemon | -23.8 [-38.7, -14.4], won | -13.2 [-16.8, -10.1], won | -130.8 [-160.6, -103.8], won |
| `ng search` minus resident semble | -316.9 [-437.8, -202.3], won | -166.1 [-252.7, -91.5], won | -138.0 [-218.9, -69.6], won |
| `ng search` minus resident semble, all content | -318.2 [-439.7, -202.2], won | -168.6 [-260.6, -89.0], won | -166.7 [-260.6, -86.6], won |
| `ng search` minus zvec-grep daemon | -11.1 [-24.2, -2.1], won | -2.0 [-6.5, +1.6], tie | -116.2 [-147.0, -88.5], won |

| pause: CPU per call, ms | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` minus resident semble | -365.5 [-480.2, -256.3], won | -207.7 [-308.9, -119.0], won | -183.6 [-274.5, -105.6], won |
| `ng mcp` minus resident semble, all content | -356.1 [-473.1, -245.9], won | -219.7 [-323.6, -128.7], won | -211.4 [-311.5, -125.4], won |
| `ng mcp` minus zvec-grep daemon | -50.4 [-87.3, -25.1], won | -38.5 [-70.3, -15.4], won | -207.5 [-238.6, -181.6], won |
| `ng search` minus resident semble | -334.2 [-446.7, -227.5], won | -192.5 [-292.8, -105.3], won | -135.8 [-230.8, -52.7], won |
| `ng search` minus resident semble, all content | -324.7 [-440.5, -216.2], won | -204.5 [-306.0, -116.3], won | -163.7 [-266.3, -73.8], won |
| `ng search` minus zvec-grep daemon | -19.0 [-56.2, +9.1], tie | -23.3 [-57.2, +2.7], tie | -159.7 [-195.1, -126.8], won |

| after an edit: median (min to max), shows it | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp`, first call | 29.0 ms (11.2 ms to 165 ms), 10 of 10 | 25.8 ms (21.0 ms to 28.9 ms), 10 of 10 | 24.2 ms (8.2 ms to 31.5 ms), 10 of 10 |
| `ng search`, first process | 41.0 ms (12.2 ms to 134 ms), 10 of 10 | 30.7 ms (10.5 ms to 93.5 ms), 10 of 10 | 36.0 ms (13.0 ms to 52.5 ms), 10 of 10 |
| resident semble, as it is | 24.1 ms (14.3 ms to 37.7 ms), 0 of 10 | 21.6 ms (5.7 ms to 54.6 ms), 0 of 10 | 23.2 ms (4.0 ms to 30.9 ms), 0 of 10 |
| resident semble, index loaded again | 3.14 s (2.64 s to 4.46 s), 10 of 10 | 2.44 s (2.22 s to 3.58 s), 10 of 10 | 1.87 s (1.69 s to 2.37 s), 10 of 10 |
| the same, all content | 2.93 s (2.51 s to 3.49 s), 10 of 10 | 2.51 s (2.30 s to 2.78 s), 10 of 10 | 2.21 s (1.93 s to 2.33 s), 10 of 10 |

- `ng mcp` is won on all 18 comparisons of wall time and all 18 of CPU time.
- `ng search` as a process: 4 ties against a resident semble without a pause, 5 with one, no loss. CPU against the daemon of zvec-grep: 3 ties.
- The daemon of zvec-grep shows an edit after 10.0 to 10.4 s, 7.5 to 9.3 s and 7.9 to 8.7 s. After 1,100 calls `ng mcp` has 45 to 48 MB, peak 47 to 50.

## 5. Accuracy, a check of the binary

The hits, ranks and scores of all rows are those stored for recipe 043, from memory and from an index ([accuracy.txt](results/accuracy.txt)).

| | queries | different rows | NDCG@10, dev / test / all |
| --- | ---: | ---: | --- |
| semble's benchmark, 63 repositories | 1,251 | 0 | .8922 / .8725 / .8853 |
| t3code, file level | 240 | 0 | .8376 / .7927 / .8127 |
| t3code, span level | | | .7994 / .7059 / .7476 |

The held-out sets `iggy`, `galaxy`, `orchard` and `flow` were not run and their query files not opened. **Quoted from 043 and 044, not run again**, and the competitors' runs are stored ones:

| set | | file | span | |
| --- | --- | --- | --- | --- |
| semble's benchmark, all 63 | | +.030 [+.013, +.048] semble | – | won |
| the same, 22 test repositories | | +.036 [+.005, +.070] semble | – | won |
| t3code, test half | held out | +.146 [+.100, +.193] | +.135 [+.078, +.194] | won |
| `iggy` + `galaxy`, 300 | **held out** | +.082 [+.050, +.116] | +.087 [+.055, +.120] | won |
| `orchard` + `flow`, 420 | **held out** | +.055 [+.033, +.077] | +.109 [+.080, +.139] | won |
| `gravitino` + `velox`, 300 | *tuning* | +.043 [+.018, +.068] | +.050 [+.023, +.077] | won, in-sample |
| `velox` alone | *tuning* | +.020 [-.017, +.056] | +.056 [+.012, +.100] | file level a tie, span won |
| `gravitino` alone | *tuning* | +.042 [+.013, +.072] | +.043 [+.012, +.077] | won, in-sample |
| `juju`, 150 | *tuning* | +.111 [+.068, +.156] | +.138 [+.096, +.184] | won, in-sample |
| `otp`, 150 | *tuning* | +.049 [+.015, +.083] | +.035 [-.001, +.072] | file won, span level a tie |

## 6. Equality

| check | comparisons | different |
| --- | ---: | ---: |
| all of `tests/` and the unit tests, ast-grep and ripgrep on PATH | 110 tests | 0 fail; 2 ignored, the parity tests that need the benchmark: stage 5 covers that |
| of these `tests/ast.rs` | 1,268 argument lists, 1,136 with matches | 0 |
| `fuzz.py` of 015, the 18 lists of modes of 047, seeds 11,000,000 to 11,170,000 | 162,000 against `rg -n`, 24,916 from the index, 11,547 of these after edits, 69,014 with output | 0 |
| `fuzz_big.py` of 048, files of 1 to 3 MB, seeds 11,000 to 19,000 | 21,600, 3,016 from the index, 9,088 with output | 0 |
| the fuzzer of `ng ast` (`damaged` in `src/astquery.rs`), damaged sources | 2,000,000 rounds | 0 counterexamples |
| every timed check of stages 1 and 2 | 494 | 0 |

The fuzzer of `ng ast` looks for a match in a file that the prefilter would skip. It does not compare with ast-grep; `tests/ast.rs` and stage 1 do.

| review | expected side | not |
| --- | --- | --- |
| 033, cases 1 to 9 | 1, 2, 3, 4, 5, 7, 8, 9 | **6**, kept by decision (033, follow-up) |
| 046, cases 1 to 14 and 16 | all 15 | none. 15 is about a comment and has no case |

Both give the text of 047 but for memory, temporary names and one count in case 8 of 033, 166 or 167 lines in the same 17,776 bytes: both binaries give now one and now the other.

## Everything that is not won

1. **A named binary file** (new): **lost** in wall and CPU time at 4, 20 and 67 MB (1.7 to 5.5 times), in memory when there is a match (1.10, 4.62) and at 67 MB (1.01), ties in memory at 20 MB without one. With `-a -c` only the CPU time is lost (1.63).
2. **A named text file of 20 MB and more: CPU time lost**, 1.61 to 3.53 times, wall time and memory won; `-c` with many matches is won.
3. **A named file that is one line of 13 MB: lost**, wall 1.71 without a match and 3.24 printed, CPU 2.97 and 4.32, memory 1.04 when printed.
4. **The walk without an index: wall ties** on `-F zvec_never` (1.05 [0.99, 1.10]), `--files` (1.02 [0.95, 1.06]), `--hidden --files` (0.99 [0.96, 1.04]). The first is a tie too against ripgrep without huge pages. Memory without huge pages: `--hidden -F Effect.gen` a tie (1.00 [0.85, 1.01]).
5. **`ng search` as a process against a resident semble, wall: ties** on juju (-1.0 ms [-6.6, +0.6]; all content +0.2 [-3.6, +1.1]) and galaxy (+0.9 [-1.3, +2.3]; +0.8 [-2.0, +2.0]). After a pause ties on juju and galaxy, both contents, and on t3code with all content (-4.5 [-62.9, +1.1]).
6. **`ng search` as a process against the daemon of zvec-grep, CPU: ties** on juju (-2.0 ms [-6.5, +1.6]) and, after a pause, on t3code (-19.0 [-56.2, +9.1]) and juju (-23.3 [-57.2, +2.7]).
7. **`orchard-ex-27`** is won in `measure.py` and slower in `run.py` of 023 (31.5 against 29.9 ms, the fastest of three).
8. *Quoted from 043 and 044.* **Accuracy, one loss**: `velox` `docs` at span level against semble with all content, -.117 [-.231, -.016] (a tuning set).
9. *Quoted.* **Accuracy, ties of whole sets**: `velox` at file level, `otp` at span level (tuning sets).
10. *Quoted.* **Accuracy, ties by class.** semble's benchmark: `symbol` +.010 [-.009, +.031] against semble, `architecture` on the dev and on the test half alone (won over both). Held out, `iggy` + `galaxy`: `docs` and `nl-code` at both levels, `symbol` at file level. Held out, `orchard` + `flow`: `docs`, `nl-code`, `cross-lang-misc` at both levels,
    `config-error` at span level. t3code, test half: `config-error` at both levels, `docs`, `nl-code` at span level, `nl-ident` at file level, `symbol` at both. `gravitino` + `velox` (tuning): `docs`, `nl-code`, `symbol` at both levels, `cross-lang-misc` at file level.
    With the classes of every single set it is 100 lines: [accuracy-not-won.txt of 047](../047-final-measurement/results/accuracy-not-won.txt).
11. **033, case 6**, by decision.

Structural search has no line here.

## Limits

1. **The accuracy of the competitors was not measured again**, and the held-out sets were not run.
2. **galaxy has the queries of juju** in stages 3 and 4: symbols and words of another repository. Its own could give another verdict on point 5, as in 047.
3. The memory of the resident tools is one server per repository, three in all, without an interval. The factor is 13 or more, 9 after 1,100 calls.
4. Warm page cache everywhere. One machine, one architecture.
5. The daemon of zvec-grep with `--refresh wait` fails on galaxy (0 of 5), and zvec-grep does not show a comment at the end of a file (5 of 10): both are its own limits, as in 047.
6. The sizes and patterns of the named files are a choice of few. Where between 5 bytes and 4 MB a binary file starts to lose is not measured.

## Files

`all.sh index|exact|semantic|accuracy|equality` runs a part. The binary, the indexes and the logs are in `_cache/049`.

| file | what |
| --- | --- |
| [exact.sh](exact.sh), [semantic.sh](semantic.sh), [accuracy.sh](accuracy.sh) | those of 047 with the directories of this experiment; `exact.sh` has `bytes` and `named` more |
| [semantic.py](semantic.py) | that of 047, and galaxy gets the queries of juju |
| [equality.sh](equality.sh) | all tests, the three fuzzers with new seeds, both reviews |
| [stable.py](stable.py), [named.py](named.py), [cpu.py](cpu.py) | new: bytes of ast-grep, named files, intervals of the CPU time |
| [tables-exact.md](results/tables-exact.md), [tables-semantic.md](results/tables-semantic.md), [tables-cpu.md](results/tables-cpu.md) | all tables: `RESULTS=$PWD/results python3 ../047-final-measurement/tables.py exact`, the same with `semantic`, and `cpu.py` |
| `results/*.json` | every sample |

`named.py` first failed on a read-only copy of its own test run, and ran again by itself right after the others.

See [experiment 047](../047-final-measurement/README.md#repeat-the-comparisons) for
private work directories, retained indexes, and failure diagnostics on a rerun.
