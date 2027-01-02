# 047: the final measurement

One binary of `ng`, built from `main` at `baf3cd1` (sha256 `8320c6f0…`), against ripgrep 16.0.0, ast-grep 0.51.3, semble 0.9.1 and zvec-grep 0.3.1.
2026-12-16, 08:28 to 11:46, aarch64 Linux VM, 9 cores, 11 GB, no GPU. Every index was built new. Nothing under `src/` was changed and nothing was tuned.

**A result is won only if the 95% interval over repeats excludes a tie.** Everything that is not won is in [one list](#everything-that-is-not-won).

## Summary

| ground | metric | verdict | numbers |
| --- | --- | --- | --- |
| **exact**, with an index | same output | **equal** | 315 of 315 checks, sorted lines and exit code, and byte for byte with `--sort path`; 162,000 fuzzed comparisons, 0 different |
| | wall | **won on 310 of 315**, 1 tie, 4 lost | t3code 62 of 62 (4,551 to 1,493 ms in total), eight other trees 236 of 240 (3,229 to 918 ms), `-u` and paths 12 of 13 |
| | CPU | **won on 312 of 315**, 3 lost | t3code 18,056 to 5,585 ms, eight trees 9,371 to 2,446 ms |
| | memory, as ripgrep runs | **won on 312 of 315**, 1 tie, 2 lost | median on the eight trees 25.2 against 6.5 MiB |
| | memory, ripgrep without huge pages | **not won**: 234 won, 25 ties, **56 lost** | t3code 62 of 62 (60 and 2 ties in `run.sh`), eight trees 161 of 240, medians 6.9 against 6.5 MiB. The losses are 0.06 to 2.1 MiB |
| **exact**, without an index | same output | **equal** | 5 of 5 |
| | wall / CPU / memory | 2 won, **3 ties** / 4 won, 1 tie / 5 won | without huge pages the memory is 3 won, 1 tie, 1 lost |
| **structural** | same output | **equal**, but for the order of one list | 157 of 157 checks have the same records; in 2 of them (49 matches) `labels` come in another order |
| | wall / CPU | **won on 156 of 157**, 1 tie | t3code 18,954 to 6,199 ms, eight trees 24,033 to 9,451, C and C++ 20,839 to 10,470. The tie is an invalid pattern |
| | memory | **won on 157 of 157** | also without huge pages for ast-grep |
| **semantic accuracy** | semble's benchmark, NDCG@10 | **won** | .8853 against .8556, +.030 [+.013, +.048]; its class `symbol` is a tie |
| | held out, 720 queries | **won** on each pair of sets | `iggy` + `galaxy` file +.082 [+.050, +.116], span +.087 [+.055, +.120]; `orchard` + `flow` +.055 [+.033, +.077], +.109 [+.080, +.139] |
| | `docs`, `nl-code`, held out | **tie** | on both pairs of sets, at both levels; `cross-lang-misc` too on `orchard` + `flow`. No class is lost there |
| **semantic cost**, a process per query | wall | **won** | 5.8 to 6.4 ms against 1.3 to 1.9 s (semble) and 741 to 834 ms (zvec-grep) |
| | CPU / memory | **won** | 20 to 22 ms against 832 ms and more / 32 to 33 MB against 454 MB and more |
| | cold build: wall, CPU, memory; size of the index | **won** | 1.4 to 3.2 s against 6.8 s and more; 45 to 72 MB against 225 MB and more |
| **semantic cost, resident** | `ng mcp`, wall | **won** against all three | 2.5 to 2.9 ms against 4.8 to 18.3 ms (semble); after a pause 7 to 16 against 19 to 33 ms |
| | `ng mcp`, CPU / memory | **won** | 16 to 18 ms per call against 36 ms and more / 28 to 40 MB against 440 MB and more |
| | first answer that shows an edit | **won** | 25 to 28 ms, semble 1.8 to 3.6 s, the daemon of zvec-grep 7.4 to 13.5 s |
| | `ng search` as a process against a resident semble, wall | **not won** | t3code won, juju a **tie**, galaxy **lost**: +2.6 ms [+1.8, +3.2] |

## What this run corrects

1. **"Less memory than ripgrep in its best case" (038) holds on t3code only.** On the eight other trees `ng grep` takes more on 55 of 240 checks and ties on 24. Nobody had measured these trees without huge pages. 47 of the 55 name a directory or a file, and the differences are
   small: 0.3 MiB in the median, 2.1 at most.
2. **`ng search` as a process loses to a resident semble on galaxy and ties on juju.** 032 had a tie and a win. `ng mcp` wins on all three, so this concerns only a client that starts a process per query and has the alternative of a server.
3. **`-uuu -F Effect.gen` is slower than ripgrep, 1.07 [1.02, 1.12]**; 038 called it a tie. Against ripgrep without huge pages it is 1.01 [0.98, 1.03].
4. **A search in one named file is 11 to 21% slower**, 0.3 to 0.4 ms, with 0.9 to 1.4 MiB more. 023 called it a tie.
5. **ast-grep gave the same order of `labels` in 10 of 10 runs of sg16 and sg17**, and `ng` gives another one. 039 wrote that ast-grep's order is not stable; on these two rules it is.

## How it was measured

- [measure.py](measure.py), stages 1 to 4: the competitor, the competitor without huge pages and `ng`, in a new random order every round. Each starts from a parent of 1 MB ([spawn.c](spawn.c)), because a child's peak RSS begins with that of its parent.
  The verdict is the bootstrap interval of the ratio of the medians, 2,000 draws.
- **The repeat does not favour `ng`.** Every check whose upper bound is above 0.95 in any metric, so each near win too, ran again for 30 rounds, and only the second run counts. This was 152 of the 360 checks of stage 2. No verdict for wall or CPU changed by it.
- [stage.sh](stage.sh) waits until the machine is less than 10% busy, takes `heavy.lock` and logs the load and every foreign process above a fifth of a core.
- With about 1,900 intervals some are wrong by chance, in both directions. Where a verdict hangs on 1 or 2%, read it as a tie.

| stage | load (1 min) start, end | processor busy at the start |
| --- | --- | --- |
| 1, `run.sh` as it is; without huge pages; `measure.py` | 4.5, 10.7; 9.9, 9.7; 6.3, 9.8 | 6%, 1%, 1% |
| 2, `run.py`; `measure.py` | 9.8, 7.8; 7.2, 7.0 | 8%, 1% |
| 3; 4 | 6.4, 4.2; 4.2, 5.6 | 3%; 5% |
| 5 and 6, t3code | 0.6 to 6.5 | 2 to 8% |
| 5 and 6, juju | 1.2 to 4.8 | 1 to 7% |
| 5 and 6, galaxy | 1.0 to 6.2 | 1 to 4% |
| 7 and 8, no timing | 1.4 to 7.8 | – |

The load at the start is what the stage before has left: the processor was idle. No other job ran. Services of the machine (`sbh`, the T3 server) took up to 1.5 of the 9 cores for a few seconds at a time, [foreign.log](results/foreign.log); the random order spreads that over all tools.

## 1. The 79 rows of 003 on t3code

`run.sh` as 038 ran it, 15 runs, hyperfine, one command after the other. Compared: sorted lines for `rg`, file and range of every match for ast-grep. Same output on 79 of 79, twice.

| won / tie / lost | rows | wall | CPU | peak RSS |
| --- | ---: | --- | --- | --- |
| `rg`, as it is | 62 | 62 / 0 / 0 | 62 / 0 / 0 | 62 / 0 / 0 |
| ast-grep, as it is | 17 | 17 / 0 / 0 | 17 / 0 / 0 | 17 / 0 / 0 |
| `rg`, without huge pages | 62 | 62 / 0 / 0 | 62 / 0 / 0 | 60 / **2** / 0 |
| ast-grep, without huge pages | 17 | 17 / 0 / 0 | 17 / 0 / 0 | 17 / 0 / 0 |

The two ties are rg24, 0.99 [0.96, 1.01], and rgh27, 0.98 [0.85, 1.02]. `measure.py`, in random order, has all 79 rows won, these two included. The closest in wall time is rgh26 (0.83 in `run.sh`). Every row: [suite-huge.txt](results/suite-huge.txt), [suite-plain.txt](results/suite-plain.txt), [suite.txt](results/suite.txt).

`measure.py` compares more: `rg` also byte for byte with `--sort path` on both sides (62 of 62), ast-grep with every field of every JSON record. There **sg16 and sg17 differ in the order of `labels`**, 48 and 1 matches; sorted, they are equal.

The index is not free: the text index of t3code takes 235 ms of wall time, 850 ms of CPU and 117 MiB; with `--hidden` and `-u` 770 ms, 2.6 s and 190 MiB (medians of 7, [index-text.txt](results/index-text.txt)). These are not in the rows above.

## 2, 3 and 4. All groups in one table

Won / tie / lost. "Same output": sorted lines and the exit code for `rg`, all fields of the records and the exit code for ast-grep (`sg`). `cpp` are the 20 C and C++ patterns of 039 on velox; the 15 checks of velox are in `velox, sg`.

| group | checks | same output | wall | CPU | RSS | RSS, competitor without huge pages | total wall ms | total CPU ms |
| --- | ---: | ---: | --- | --- | --- | --- | --- | --- |
| suite, rg | 62 | 62 | 62 / 0 / 0 | 62 / 0 / 0 | 62 / 0 / 0 | 62 / 0 / 0 | 4,551 to 1,493 | 18,056 to 5,585 |
| suite, sg | 17 | 15 | 17 / 0 / 0 | 17 / 0 / 0 | 17 / 0 / 0 | 17 / 0 / 0 | 18,954 to 6,199 | 156,963 to 45,620 |
| juju, rg | 30 | 30 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 15 / 8 / 7 | 371 to 104 | 998 to 279 |
| juju, sg | 15 | 15 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 5,648 to 2,083 | 47,825 to 15,547 |
| otp, rg | 30 | 30 | 28 / 0 / 2 | 28 / 0 / 2 | 28 / 1 / 1 | 19 / 3 / 8 | 315 to 94 | 645 to 181 |
| otp, sg | 15 | 15 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 1,208 to 325 | 9,143 to 2,019 |
| iggy, rg | 30 | 30 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 19 / 6 / 5 | 377 to 109 | 903 to 256 |
| iggy, sg | 15 | 15 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 3,429 to 1,523 | 27,434 to 10,798 |
| galaxy, rg | 30 | 30 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 28 / 1 / 1 | 416 to 105 | 1,164 to 262 |
| galaxy, sg | 15 | 15 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 2,109 to 1,005 | 15,738 to 6,250 |
| gravitino, rg | 30 | 30 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 11 / 3 / 16 | 420 to 129 | 1,348 to 382 |
| gravitino, sg | 15 | 15 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 2,442 to 923 | 19,303 to 6,420 |
| velox, rg | 30 | 30 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 23 / 1 / 6 | 360 to 96 | 898 to 220 |
| velox, sg | 15 | 15 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 3,824 to 1,770 | 28,893 to 12,514 |
| orchard, rg | 30 | 30 | 29 / 1 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 29 / 1 / 0 | 604 to 181 | 2,256 to 611 |
| orchard, sg | 15 | 15 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 3,428 to 789 | 24,406 to 4,699 |
| flow, rg | 30 | 30 | 29 / 0 / 1 | 29 / 0 / 1 | 29 / 0 / 1 | 17 / 1 / 12 | 366 to 99 | 1,158 to 255 |
| flow, sg | 15 | 15 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 15 / 0 / 0 | 1,945 to 1,033 | 10,326 to 3,714 |
| cpp, sg | 20 | 20 | 19 / 1 / 0 | 19 / 1 / 0 | 20 / 0 / 0 | 20 / 0 / 0 | 20,839 to 10,470 | 124,184 to 39,927 |
| moved, rg | 13 | 13 | 12 / 0 / 1 | 13 / 0 / 0 | 13 / 0 / 0 | 11 / 1 / 1 | 768 to 599 | 3,094 to 1,954 |
| walk, rg | 5 | 5 | 2 / 3 / 0 | 4 / 1 / 0 | 5 / 0 / 0 | 3 / 1 / 1 | 162 to 142 | 758 to 679 |
| eight trees, rg | 240 | 240 | 236 / 1 / 3 | 237 / 0 / 3 | 237 / 1 / 2 | 161 / 24 / 55 | 3,229 to 918 | 9,371 to 2,446 |
| eight trees, sg | 120 | 120 | 120 / 0 / 0 | 120 / 0 / 0 | 120 / 0 / 0 | 120 / 0 / 0 | 24,033 to 9,451 | 183,068 to 61,961 |

`run.py` of 023 itself, the fastest of three runs: 240 of 240 and 120 of 120 the same, total wall 3,025 to 845 ms and 21,915 to 9,015 ms ([run-023.tsv](results/run-023.tsv)).

### Not won in wall time or CPU on the eight trees

| check | what | wall | CPU | RSS | MiB: `rg`, without huge pages, `ng` |
| --- | --- | --- | --- | --- | --- |
| otp-ex-16 | one file, `doc/user/Changelog.md` | **1.19 [1.06, 1.33] lost** | **1.20 [1.06, 1.33] lost** | **1.20 [1.18, 1.20] lost** | 5.4, 5.4, 6.5 |
| otp-ex-21 | one file, `pom.xml` | **1.11 [1.06, 1.15] lost** | **1.12 [1.08, 1.16] lost** | **1.15 [0.94, 1.16] tie** | 5.8, 5.7, 6.6 |
| flow-ex-16 | one file, `CHANGELOG.md` | **1.21 [1.18, 1.24] lost** | **1.21 [1.19, 1.25] lost** | **1.23 [1.09, 1.24] lost** | 6.0, 6.0, 7.4 |
| orchard-ex-27 | `-w Zone src/OrchardCore.Modules` | **1.02 [0.99, 1.06] tie** | 0.63 [0.62, 0.66] | 0.35 [0.30, 0.37] | 126.7, 113.7, 43.8 |
| cpp-06 | an invalid pattern, both print an error | **0.98 [0.90, 1.05] tie** | **1.00 [0.92, 1.05] tie** | 0.75 [0.75, 0.77] | 8.1, 8.1, 6.1 |

### Stage 4: `-u`, hidden and absolute paths (`moved`), and the walk with `NG_NO_INDEX=1` (`walk`)

30 rounds, ratio `ng` to ripgrep.

| check | arguments | wall | CPU | RSS | RSS, no huge pages | MiB: competitor, without huge pages, `ng` |
| --- | --- | --- | --- | --- | --- | --- |
| moved | `-u import` | 0.73 [0.70, 0.80] | 0.77 [0.75, 0.79] | 0.50 [0.45, 0.53] | 0.74 [0.67, 0.79] | 50.2, 34.0, 25.1 |
| moved | `-u -F Effect.gen` | 0.48 [0.45, 0.51] | 0.41 [0.41, 0.42] | 0.26 [0.26, 0.27] | 0.57 [0.56, 0.59] | 31.5, 14.4, 8.3 |
| moved | `--no-ignore -F Effect.gen` | 0.46 [0.44, 0.51] | 0.41 [0.40, 0.42] | 0.27 [0.26, 0.27] | 0.58 [0.56, 0.59] | 31.4, 14.4, 8.4 |
| moved | `-u --files` | 0.59 [0.57, 0.61] | 0.22 [0.21, 0.23] | 0.25 [0.24, 0.25] | 0.90 [0.88, 0.91] | 24.5, 6.6, 6.0 |
| moved | `-uu import` | 0.64 [0.59, 0.69] | 0.74 [0.71, 0.76] | 0.52 [0.50, 0.53] | 0.61 [0.58, 0.62] | 76.6, 65.5, 39.7 |
| moved | `-uu -F yield*` | 0.69 [0.66, 0.74] | 0.54 [0.50, 0.59] | 0.51 [0.50, 0.54] | 0.63 [0.59, 0.66] | 67.2, 55.0, 34.6 |
| moved | `-uuu -F Effect.gen` | **1.07 [1.02, 1.12] lost** | 0.75 [0.74, 0.76] | 0.70 [0.69, 0.74] | **0.98 [0.95, 1.04] tie** | 43.2, 31.0, 30.4 |
| moved | `-uuu -F zvec_never` | 0.90 [0.87, 0.93] | 0.68 [0.67, 0.69] | 0.21 [0.20, 0.21] | 0.31 [0.30, 0.33] | 42.9, 28.4, 8.9 |
| moved | `-F Effect.gen .repos` | 0.46 [0.44, 0.47] | 0.45 [0.44, 0.45] | 0.46 [0.46, 0.47] | 0.96 [0.94, 0.97] | 30.1, 14.6, 14.0 |
| moved | `name .github` | 0.41 [0.37, 0.44] | 0.84 [0.72, 0.92] | 0.27 [0.27, 0.29] | **1.13 [1.10, 1.13] lost** | 25.1, 6.1, 6.9 |
| moved | `-F Effect.gen …/t3code` | 0.35 [0.33, 0.37] | 0.37 [0.36, 0.38] | 0.28 [0.27, 0.28] | 0.60 [0.59, 0.61] | 30.3, 14.0, 8.4 |
| moved | `-F ProviderService …/t3code/apps` | 0.32 [0.30, 0.35] | 0.29 [0.27, 0.30] | 0.30 [0.29, 0.30] | 0.87 [0.85, 0.88] | 25.3, 8.7, 7.5 |
| moved | `--files …/t3code` | 0.34 [0.32, 0.36] | 0.13 [0.12, 0.14] | 0.24 [0.24, 0.24] | 0.78 [0.75, 0.81] | 25.2, 7.9, 6.1 |
| walk | `import` | 0.68 [0.62, 0.75] | 0.93 [0.87, 0.95] | 0.69 [0.69, 0.69] | **1.02 [1.02, 1.04] lost** | 49.0, 33.0, 33.8 |
| walk | `--hidden -F Effect.gen` | 0.83 [0.78, 0.91] | **0.91 [0.86, 1.05] tie** | 0.56 [0.54, 0.64] | **0.90 [0.87, 1.04] tie** | 35.3, 21.8, 19.6 |
| walk | `-F zvec_never` | **1.05 [0.98, 1.11] tie** | 0.95 [0.87, 0.99] | 0.44 [0.43, 0.44] | 0.96 [0.94, 0.97] | 30.3, 13.9, 13.3 |
| walk | `--files` | **1.05 [1.00, 1.09] tie** | 0.82 [0.79, 0.86] | 0.29 [0.29, 0.30] | 0.92 [0.90, 0.97] | 25.3, 8.0, 7.4 |
| walk | `--hidden --files` | **1.03 [0.97, 1.08] tie** | 0.82 [0.76, 0.87] | 0.39 [0.39, 0.40] | 0.75 [0.73, 0.77] | 25.3, 13.4, 10.0 |

## 5. Semantic search, one process per query

The scripts of 029 through [semantic.py](semantic.py). Same trees, 30 queries, 5 rounds, random order.

| cold build, wall: median (min to max) of 3 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 3.21 s (2.94 s to 3.33 s) | 1.69 s (1.68 s to 1.88 s) | 1.44 s (1.38 s to 1.60 s) |
| semble | 13.9 s (13.0 s to 15.1 s) | 8.69 s (8.64 s to 10.0 s) | 6.75 s (6.08 s to 7.69 s) |
| semble, all content | 13.0 s (12.7 s to 13.8 s) | 8.41 s (8.30 s to 8.56 s) | 7.56 s (6.68 s to 7.62 s) |
| zvec-grep | 143.0 s (142.9 s to 145.0 s) | 86.0 s (84.8 s to 86.5 s) | 75.6 s (73.6 s to 82.6 s) |

| cold build, cpu: median (min to max) of 3 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 21.6 s (20.1 s to 22.4 s) | 12.2 s (12.2 s to 12.8 s) | 9.26 s (8.95 s to 10.3 s) |
| semble | 29.7 s (29.3 s to 31.7 s) | 19.4 s (19.2 s to 20.9 s) | 14.8 s (13.7 s to 16.3 s) |
| semble, all content | 28.7 s (28.5 s to 30.9 s) | 19.3 s (19.2 s to 19.7 s) | 16.4 s (15.2 s to 17.0 s) |
| zvec-grep | 335.7 s (330.5 s to 336.3 s) | 192.3 s (186.6 s to 192.5 s) | 164.5 s (162.1 s to 183.5 s) |

| cold build, rss: median (min to max) of 3 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 340 MB (332 MB to 341 MB) | 206 MB (204 MB to 208 MB) | 264 MB (256 MB to 268 MB) |
| semble | 2,601 MB (2,593 MB to 2,606 MB) | 1,818 MB (1,810 MB to 1,821 MB) | 1,196 MB (1,196 MB to 1,196 MB) |
| semble, all content | 2,664 MB (2,655 MB to 2,664 MB) | 1,883 MB (1,883 MB to 1,885 MB) | 1,452 MB (1,448 MB to 1,453 MB) |
| zvec-grep | 2,084 MB (2,047 MB to 2,086 MB) | 1,807 MB (1,784 MB to 1,822 MB) | 1,759 MB (1,745 MB to 1,761 MB) |

| index on disk | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 72 MB | 45 MB | 45 MB |
| semble | 535 MB | 361 MB | 225 MB |
| semble, all content | 546 MB | 373 MB | 278 MB |
| zvec-grep | 1,053 MB | 669 MB | 614 MB |

| warm query, one process: wall, median (p95) of 150 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 6.4 ms (9.2 ms) | 6.1 ms (8.4 ms) | 5.8 ms (8.3 ms) |
| semble | 1.87 s (2.04 s) | 1.44 s (1.62 s) | 1.26 s (1.35 s) |
| semble, all content | 1.89 s (2.11 s) | 1.51 s (1.70 s) | 1.37 s (1.51 s) |
| zvec-grep | 834 ms (918 ms) | 747 ms (821 ms) | 741 ms (834 ms) |

| warm query, one process: cpu, median (p95) of 150 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 21.9 ms (27.2 ms) | 21.8 ms (27.5 ms) | 20.4 ms (26.1 ms) |
| semble | 3.24 s (3.42 s) | 2.82 s (2.97 s) | 2.63 s (2.71 s) |
| semble, all content | 3.28 s (3.47 s) | 2.88 s (3.04 s) | 2.74 s (2.86 s) |
| zvec-grep | 927 ms (1.01 s) | 839 ms (920 ms) | 832 ms (940 ms) |

| warm query, one process: rss, median (p95) of 150 | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng search` | 33 MB (38 MB) | 32 MB (37 MB) | 33 MB (38 MB) |
| semble | 926 MB (927 MB) | 651 MB (652 MB) | 454 MB (455 MB) |
| semble, all content | 944 MB (945 MB) | 671 MB (671 MB) | 530 MB (532 MB) |
| zvec-grep | 641 MB (669 MB) | 574 MB (596 MB) | 564 MB (580 MB) |

Won on every row: the intervals of the 27 differences are far from zero ([tables-semantic.md](results/tables-semantic.md)), `ng` is faster on 30 of 30 queries each time, and the ranges of the builds do not touch (3 builds each).

**The peak RSS of `ng search` is not one number.** The same binary and queries had a median of 32 to 33 MB here, 16 to 18 MB in stage 6, and one query run alone took 39 to 53 MB. The cause was not found. Dropping the binary from the page cache does not change it ([rss.sh](rss.sh)). The least of the others is 454 MB.

## 6. Resident

30 queries, 5 rounds in blocks of 30 calls.

| no pause, 150 calls: wall, median (p95) | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` | 2.9 ms (6.7 ms) | 2.7 ms (11.7 ms) | 2.5 ms (5.6 ms) |
| `ng search`, one process each | 7.8 ms (15.9 ms) | 7.3 ms (21.6 ms) | 7.5 ms (27.3 ms) |
| resident semble | 18.3 ms (137 ms) | 7.1 ms (87.8 ms) | 4.8 ms (53.7 ms) |
| resident semble, all content | 13.2 ms (112 ms) | 8.3 ms (89.6 ms) | 6.5 ms (56.8 ms) |
| zvec-grep daemon | 27.2 ms (57.0 ms) | 23.1 ms (49.4 ms) | 33.4 ms (422 ms) |

| difference of the medians, ms | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` minus resident semble | -15.4 [-68.8, -8.5], 30 of 30, won | -4.4 [-7.1, -3.4], 30 of 30, won | -2.3 [-3.0, -2.0], 29 of 30, won |
| `ng mcp` minus resident semble, all content | -10.3 [-60.2, -7.1], 30 of 30, won | -5.6 [-11.2, -4.2], 29 of 30, won | -4.0 [-4.8, -3.5], 30 of 30, won |
| `ng mcp` minus zvec-grep daemon | -24.3 [-26.6, -21.8], 30 of 30, won | -20.4 [-21.2, -19.1], 30 of 30, won | -30.9 [-67.4, -26.6], 30 of 30, won |
| `ng search`, one process each minus resident semble | -10.5 [-63.6, -3.7], 25 of 30, won | +0.2 [-2.6, +1.2], 11 of 30, tie | +2.6 [+1.8, +3.2], 6 of 30, lost |
| `ng search`, one process each minus resident semble, all content | -5.4 [-55.3, -2.2], 25 of 30, won | -1.0 [-6.6, +0.5], 14 of 30, tie | +1.0 [+0.0, +1.7], 11 of 30, lost |
| `ng search`, one process each minus zvec-grep daemon | -19.4 [-21.8, -16.8], 30 of 30, won | -15.8 [-16.6, -14.6], 30 of 30, won | -25.9 [-62.5, -21.4], 30 of 30, won |

| CPU per call, mean | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` | 17.1 ms | 18.0 ms | 16.1 ms |
| `ng search`, one process each | 28.2 ms | 27.6 ms | 32.8 ms |
| resident semble | 369 ms | 203 ms | 104 ms |
| resident semble, all content | 356 ms | 210 ms | 130 ms |
| zvec-grep daemon | 40.5 ms | 36.0 ms | 129 ms |

| RSS between calls (anonymous), peak | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` | 40 MB (26 MB), 41 MB | 28 MB (14 MB), 29 MB | 37 MB (21 MB), 37 MB |
| resident semble | 758 MB (731 MB), 918 MB | 583 MB (550 MB), 644 MB | 440 MB (414 MB), 447 MB |
| resident semble, all content | 769 MB (742 MB), 937 MB | 585 MB (552 MB), 663 MB | 491 MB (464 MB), 520 MB |
| zvec-grep daemon | 918 MB (495 MB), 1,041 MB | 770 MB (432 MB), 835 MB | 1,128 MB (1,082 MB), 1,348 MB |

With one second without work before every call, as with an agent that thinks:

| one second of pause before every call, 60 calls: wall, median (p95) | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp` | 16.1 ms (28.7 ms) | 14.4 ms (21.5 ms) | 7.1 ms (23.1 ms) |
| `ng search`, one process each | 25.7 ms (77.0 ms) | 26.1 ms (101 ms) | 23.8 ms (98.6 ms) |
| resident semble | 32.8 ms (150 ms) | 26.4 ms (110 ms) | 19.4 ms (79.3 ms) |
| resident semble, all content | 35.0 ms (154 ms) | 27.0 ms (126 ms) | 26.6 ms (93.2 ms) |
| zvec-grep daemon | 62.9 ms (247 ms) | 63.9 ms (259 ms) | 159 ms (369 ms) |

`ng mcp` is won there too on all nine comparisons. `ng search` as a process against a resident semble: t3code won (-7.1 [-72.8, -1.3]), juju and galaxy ties (-0.3 [-5.2, +9.5], +4.4 [-2.7, +9.5]). CPU per call is won everywhere but for one tie: `ng search` against the daemon of zvec-grep on juju after a pause (-22 ms [-71, +19]).

| after an edit: median (min to max), shows it | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ng mcp`, first call | 26.4 ms (16.1 ms to 40.6 ms), 10 of 10 | 27.6 ms (9.2 ms to 46.7 ms), 10 of 10 | 25.2 ms (12.0 ms to 27.1 ms), 10 of 10 |
| `ng search`, first process | 26.6 ms (16.4 ms to 279 ms), 10 of 10 | 39.4 ms (12.9 ms to 86.2 ms), 10 of 10 | 33.5 ms (22.4 ms to 86.3 ms), 10 of 10 |
| resident semble, as it is | 31.7 ms (18.2 ms to 48.5 ms), 0 of 10 | 21.9 ms (10.2 ms to 30.0 ms), 0 of 10 | 15.8 ms (7.1 ms to 43.1 ms), 0 of 10 |
| resident semble, index loaded again | 3.55 s (3.08 s to 4.48 s), 10 of 10 | 2.38 s (2.05 s to 4.43 s), 10 of 10 | 1.84 s (1.72 s to 2.87 s), 10 of 10 |
| the same, all content | 3.09 s (2.84 s to 3.27 s), 10 of 10 | 2.52 s (2.27 s to 3.11 s), 10 of 10 | 2.13 s (1.94 s to 2.29 s), 10 of 10 |

The daemon of zvec-grep shows an edit after 10.6 to 13.5 s, 8.3 to 9.1 s and 7.4 to 8.5 s. After 1,100 calls `ng mcp` has 48 to 51 MB, peak 50 to 53.

## 7. Accuracy

The binary gives what is stored for recipe 043, query by query: the hits, ranks and scores of all rows are equal, from memory and from an index ([accuracy.txt](results/accuracy.txt), [accuracy.py](accuracy.py)).

| | queries | different rows | NDCG@10, dev / test / all |
| --- | ---: | ---: | --- |
| semble's benchmark, 63 repositories | 1,251 | 0 | .8922 / .8725 / .8853 |
| t3code, file level | 240 | 0 | .8376 / .7927 / .8127 |
| t3code, span level | | | .7994 / .7059 / .7476 |

**Quoted from 043 and 044, not run again.** The competitors' runs are stored ones too. The difference is to the best other tool at that level.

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

## 8. Equality

| check | comparisons | different |
| --- | ---: | ---: |
| `tests/ast.rs`, ast-grep on PATH | 1,268 argument lists, 1,136 with matches | 0 |
| `tests/exact_review.rs` | 33 tests | 0 fail |
| `tests/oracle.rs` (the number of its comparisons is not printed) | 8 tests | 0 fail |
| `fuzz.py` of 015, with the flags of 026: the modes none, `hidden` (027), `absolute` (031), `ignored` (038), `ends` (046) and seven mixtures, seeds 9,000,000 to 9,170,000 | 162,000 against `rg -n`, 24,825 from the index, 11,467 of these after edits, 68,774 with output | 0 |
| every timed check of stages 1 to 4 | 477 | 2, the order of `labels` |

| review | expected side | not |
| --- | --- | --- |
| 033, cases 1 to 9 | 1, 2, 3, 4, 5, 7, 8, 9 | **6**: a request of 2026-07-28 without `clientCapabilities`, and its removed methods, are answered. Kept by decision (033, follow-up) |
| 046, cases 1 to 14 and 16 | all 15 | none. 15 is about a comment and has no case |

## Everything that is not won

1. **`ng search` as a process against a resident semble**: galaxy **lost**, +2.6 ms [+1.8, +3.2] (default) and +1.0 [+0.0, +1.7] (all content); juju ties, +0.2 [-2.6, +1.2] and -1.0 [-6.6, +0.5]. After a pause: ties on juju and galaxy, default and all content. CPU against the daemon of zvec-grep on juju after a pause: a tie.
2. **One named file**: otp-ex-16, otp-ex-21, flow-ex-16, **lost** in wall and CPU (11 to 21%) and in memory (otp-ex-21 a tie there with huge pages on).
3. **`-uuu -F Effect.gen`**: wall **lost**, 1.07 [1.02, 1.12]; memory without huge pages a tie.
4. **The walk without an index**: wall ties on `-F zvec_never` (1.05), `--files` (1.05), `--hidden --files` (1.03); CPU a tie on `--hidden -F Effect.gen`. Memory without huge pages: `import` **lost** (1.02), `--hidden -F Effect.gen` a tie.
5. **Wall ties**: orchard-ex-27 (1.02), cpp-06 (an invalid pattern; CPU too).
6. **Memory, when ripgrep gets no huge pages**: `name .github` **lost**, 1.13 (6.9 against 6.1 MiB); rg24 and rgh27 ties in `run.sh`, won in `measure.py`; and on the eight trees 55 **lost** and 24 ties, with the ratio of the medians:

   | tree | lost: check (ratio) | tie |
   | --- | --- | --- |
   | `juju` | 04 (1.02), 11 (1.03), 12 (1.02), 15 (1.12), 16 (1.14), 18 (1.03), 19 (1.07) | 09 (1.01), 17 (1.00), 22 (1.00), 23 (1.00), 25 (1.00), 26 (0.98), 27 (1.00), 29 (1.02) |
   | `otp` | 12 (1.04), 16 (1.21), 18 (1.02), 19 (1.03), 20 (1.02), 21 (1.16), 23 (1.06), 26 (1.04) | 08 (1.00), 13 (1.00), 22 (1.00) |
   | `iggy` | 06 (1.01), 11 (1.06), 15 (1.11), 16 (1.11), 22 (1.11) | 12 (1.01), 14 (1.01), 18 (1.01), 23 (1.01), 26 (0.99), 27 (1.00) |
   | `galaxy` | 16 (1.07) | 10 (0.99) |
   | `gravitino` | 06 (1.13), 09 (1.02), 11 (1.11), 12 (1.05), 13 (1.04), 15 (1.11), 16 (1.18), 17 (1.04), 18 (1.06), 19 (1.13), 22 (1.33), 23 (1.04), 24 (1.01), 26 (1.02), 27 (1.02), 30 (1.02) | 04 (0.99), 05 (1.00), 21 (1.01) |
   | `velox` | 11 (1.12), 13 (1.02), 19 (1.05), 20 (1.03), 23 (1.01), 28 (1.04) | 15 (1.00) |
   | `orchard` | – | 30 (0.99) |
   | `flow` | 06 (1.11), 08 (1.02), 11 (1.12), 15 (1.13), 16 (1.24), 17 (1.06), 18 (1.04), 21 (1.05), 22 (1.05), 26 (1.05), 27 (1.06), 30 (1.03) | 23 (1.00) |

7. **The order of `labels`** in the JSON of sg16 and sg17.
8. **Accuracy, one loss**: `velox` `docs` at span level against semble with all content, -.117 [-.231, -.016] (a tuning set).
9. **Accuracy, ties of whole sets**: `velox` at file level, `otp` at span level (tuning sets).
10. **Accuracy, ties by class.** semble's benchmark: `symbol` +.010 [-.009, +.031] against semble, `architecture` on the dev and on the test half alone (won over both). Held out, `iggy` + `galaxy`: `docs` and `nl-code` at both levels, `symbol` at file level. Held out, `orchard` + `flow`: `docs`, `nl-code`, `cross-lang-misc` at both levels,
    `config-error` at span level. t3code, test half: `config-error` at both levels, `docs`, `nl-code` at span level, `nl-ident` at file level, `symbol` at both. `gravitino` + `velox` (tuning): `docs`, `nl-code`, `symbol` at both levels, `cross-lang-misc` at file level.
    With the classes of every single set it is 100 lines, with intervals: [accuracy-not-won.txt](results/accuracy-not-won.txt).
11. **033, case 6**, by decision.

## Limits

1. **The accuracy of the competitors was not measured again**, and the held-out sets were not run. The results of 043 that nobody judged count as wrong, so those numbers are a lower bound for `ng`.
2. **Memory differences below about 1 MiB depend on where the file of the binary lies**: a copy of it in `/tmp` took 1 to 3 MiB more than the one in the home directory for the same search. The verdicts of point 6 hold for the second.
3. **The memory of the resident tools is one server per repository**, three in all, without an interval. The factor is 9 or more, also after 1,100 calls.
4. Warm page cache everywhere. One machine, one architecture.
5. The daemon of zvec-grep with `--refresh wait` fails on galaxy (0 of 5, as in 029), and zvec-grep does not show a comment at the end of a file (5 of 10): both are its own limits.

## Changed against the scripts as they were

- `run.py` of 023 keeps the fastest of three runs and has no interval: run as it is, and `measure.py` for the verdicts.
- `repro.py` of 033, copied to [repro033.py](repro033.py): the child is looked for under every thread (cases 4 and 7), and case 7 does not write to the pipe. Cancelling ends the child now, so the script itself waited for a reader for ever.
- `cost.py` and `resident.py` of 029 and 030, through `semantic.py`: this binary, an own directory of indexes, the start from `spawn.c`, no binary of before.

The partial files of the referee run before this one were not used.

## Files

`S=047-final-measurement/stage.sh`; the binary, the indexes and the logs are in `_cache/047r`.

| file | what |
| --- | --- |
| `index.sh`, `exact.sh DIR` | the text indexes; stages 1 to 4 (`DIR` is `experiments/`) |
| `semantic.sh DIR`, `accuracy.sh DIR`, `equality.sh DIR` | stages 5 and 6; 7; 8 |
| `tables.py exact`, `tables.py semantic` | [tables-exact.md](results/tables-exact.md), [tables-semantic.md](results/tables-semantic.md) |
| `results/*.json` | every sample |

## Repeat the comparisons

Use a disposable checkout. The commands replace the named result files and logs.
Keep the data trees and the experiment caches separate. Set up the pinned tools with mise,
put the release binary at `experiments/_cache/047r/ng`, and compile [spawn.c](spawn.c)
to `experiments/_cache/047r/bin/spawn`. From the checkout root run:

```sh
X=$PWD/experiments
E=$X/047-final-measurement
mise x -- "$E/stage.sh" index sh "$E/index.sh"
mise x -- "$E/exact.sh" "$X"
```

Each of the fourteen t3code builds starts empty. The last build and the eight held-out indexes
stay together. `text.current` records that directory for later stages. The caller’s `NG_INDEX_DIR`
and older indexes stay intact. Run `semantic.sh` with the same argument as `exact.sh` to prepare
private copies of the 029 trees and retain the final indexes under the path in `semantic.current`.
Run [rss.sh](rss.sh) in the cache after those stages. Keep the cache and temporary space outside
t3code. Allow room for two copies of each semantic tree. Keep a completed directory until every
reader has finished. Use separate checkouts for simultaneous result sets.

For experiments 047 through 050, use a new result directory or disposable checkout after a failure.
Check the named stage’s log and repeat that stage with the same inputs. Leave other jobs’ files and
servers alone. See [server setup](../bench/README.md#zvec-grep-server) for bind conflicts and retries.

- Run `accuracy.sh "$X"` on settled trees. Memory searches set `NG_NO_INDEX=1`. Indexed searches
  unset it even if the caller supplied an empty value or `0`. Each tree has its own fresh index.
  Require a successful read on every query, no walk or late error, and agreement with the stored
  queries and scores. Check the cache logs and rebuild through the launcher after a failure.
- For `equality.sh`, use an unprivileged account on a filesystem that enforces mode 000.
  A readable last file invalidates the closed-pipe check. Experiment 049 ignores `NG_REFERENCE_DIR`
  in both release test runs. Use the command reference generator for intentional exports.
- Check each fuzz worker’s seed, modes and final `ok` count. Skips list ripgrep’s `grep-matcher`
  assertion or the multiline `-U ^` timeout separately. A skipped case proves no agreement.
  Unexpected failures and workers without completed comparisons fail the batch after its children finish.
  Repeat a failure with the logged seed and modes. The regular worker also compares errors on generated paths.
- For timings, accept exit 0 or 1 (no match). Only the invalid structural pattern `cpp-06` requires
  exit 8 on both sides. Each sample must match the reference status. A difference in answers fails
  the comparison. File and key order follow the rules of the individual comparisons.

With the archived 047 binary, the suite now fails on the order of `labels` in sg16 and sg17.
[Experiment 049](../049-final-measurement-2/README.md) records the fix.
The published measurements above predate these checks.
