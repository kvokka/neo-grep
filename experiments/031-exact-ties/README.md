# 031 — The last ties with ripgrep, peak memory, and absolute paths

`ng grep` is now faster than ripgrep on the five queries that tied in 003, in both repeats of 40 rounds. The 15 rows with
more peak memory than the competitor have less. An absolute path uses the index.

Machine: the one of 003 (9 cores, aarch64), with other agents at work, load 4 to 14. Compare within one row only.

## The five ties

`ab.py`, 40 rounds, a new random order in every round. `before` is `main` at 34ffcb9. Ratios are to ripgrep, with a 95%
bootstrap interval of the ratio of the medians. Below 1 is faster. The second of two repeats, load 6 to 7:

| Query | `rg` wall / CPU ms | before | now | before, wall ratio | now, wall ratio | now, CPU ratio |
| --- | --- | --- | --- | --- | --- | --- |
| `import` | 35.1 / 116 | 36.2 / 92 | 22.0 / 86 | 1.03 [0.94, 1.13] | 0.63 [0.58, 0.67] | 0.74 |
| `--hidden import` | 103.9 / 386 | 107.8 / 257 | 56.1 / 237 | 1.04 [0.98, 1.11] | 0.54 [0.51, 0.57] | 0.61 |
| `--hidden -F 'yield*'` | 79.7 / 388 | 87.3 / 202 | 45.2 / 188 | 1.10 [1.03, 1.15] | 0.57 [0.55, 0.60] | 0.48 |
| `--hidden '\p{Cyrillic}+'` | 129.3 / 883 | 130.5 / 878 | 71.0 / 441 | 1.01 [0.99, 1.02] | 0.55 [0.54, 0.56] | 0.50 |
| `--hidden -F Effect.gen` | 67.8 / 357 | 58.9 / 149 | 34.0 / 149 | 0.87 [0.81, 0.89] | 0.50 [0.48, 0.51] | 0.42 |

The first repeat gives 0.70, 0.48, 0.54, 0.51 and 0.46. The highest upper end of an interval is 0.72.

**Where the time went.** `import` took 71 ms on one thread and still 35 on eight. A trace of every task showed all threads
in `Output::put` at the same moment, for 1 to 3 ms, each with a result of a few hundred bytes. The thread that printed held
the lock of the output during its `write`, 8,700 times in this query, and everybody else queued and went to sleep.

1. Who prints takes a token out of the state and writes without the lock. A result for later only goes into the map.
2. Up to 16 files, 256 KiB at most, are one task with one buffer and one `write`.
3. `\p{Cyrillic}+` has no literal, so it read every file. The index has one more posting list, the files with a byte
   outside of ASCII: 1,745 of 10,415 files, 72 of 147 MB. The query language has `NonAscii` next to literals. It also serves
   `[^\x00-\x7F]` and literals under three bytes such as `é`. The format has a new version, so each index is built once
   again.

`perf` does not run in this container, not even as root. `strace -c` and timestamps in the code were enough.

## Peak memory

The 15 rows of `final-quiet` that were above the competitor, MiB. Now is `031-quiet`:

| Query | competitor, before | `ng`, before | competitor, now | `ng`, now |
| --- | --- | --- | --- | --- |
| rg02 | 30.2 | 35.0 | 30.3 | 9.4 |
| rg07 | 30.5 | 30.8 | 30.3 | 10.2 |
| rg08 | 30.4 | 30.8 | 30.5 | 10.2 |
| rgh02 | 35.2 | 45.5 | 35.4 | 19.6 |
| rgh06 | 45.2 | 47.5 | 45.2 | 23.0 |
| rgh07 | 35.5 | 35.9 | 35.2 | 20.4 |
| rgh08 | 36.5 | 37.0 | 36.4 | 20.3 |
| rgh13 | 56.1 | 57.8 | 56.2 | 45.7 |
| rgh20 | 35.5 | 36.5 | 35.4 | 27.6 |
| rgh23 | 35.8 | 35.8 | 35.3 | 24.1 |
| rgh24 | 30.4 | 31.9 | 29.4 | 19.0 |
| sg05 | 172.4 | 176.8 | 180.7 | 145.4 |
| sg07 | 168.3 | 174.1 | 173.3 | 130.2 |
| sg09 | 168.0 | 174.1 | 174.6 | 143.9 |
| sg10 | 169.1 | 173.9 | 174.8 | 128.0 |

**The memory of ripgrep has two values.** glibc asks for a huge page for the heap of each thread (018). When the kernel has
none to give, which changes from minute to minute here, ripgrep takes 14 MiB and not 30. A comparison with the median of one run says
little then, so `no-huge-pages.tsv` has ripgrep with huge pages turned off by `prctl`, its best case: `ng` is lower on
42 of 62 queries. On the other 20 it is 0.1 to 4.5 MiB above, worst `--hidden --files` (17.0 against 12.5).

What did it:

1. **No huge pages** for `ng grep` and `ng ast`: `prctl(PR_SET_THP_DISABLE)` through the `nix` crate, the only safe way from
   inside. 3 to 12 MiB less on 16 of 17 queries, for 0 to 13% more CPU time: more page faults. The flag is inherited, so `ng index` clears it: without huge pages a build with `--hidden` takes 5% more CPU time.
2. **Long lines.** `patches/@cursor__sdk@1.5.5.patch` has ten lines of 0.5 to 2.9 MB. They were half of the peak memory of a
   query with a literal. Now such a line is read in parts of 32 KiB first. If none has a string that every match must have,
   the line is left out. Without huge pages, `-F Effect.gen`: 19.2 to 9.6 MiB, CPU 45.5 to 37.7 ms.
3. At most two threads hold a long line, as long as these lines pass within 2 ms. With a slow regex they do not wait. The
   limit of 018 waited 30 ms, and `final-quiet` had none.
4. **`ng ast`**: one thread starts with the largest files, the others with the smallest. All eight started with the largest
   before, and their syntax trees together were the peak. 14 runs against `before`: 17 to 49% less memory, CPU 2 to 4%
   less, wall time equal on six of seven queries and 6% [4, 9] more on sg09 (388 against 366 ms, ast-grep 1,130).
5. Posting lists are intersected while they are read, not decoded and kept.

## Absolute paths

`ng grep foo /abs/dir` and `ng ast` take the index of the repository that holds the path, from any directory. Before, it
was a walk. 20 rounds, wall / CPU ms / MiB:

| Query | `rg` | before | now |
| --- | --- | --- | --- |
| `-F Effect.gen /…/t3code` | 22.9 / 88 / 30.3 | 24.2 / 85 / 29.8 | 9.9 / 36 / 19.7 |
| `ProviderService /…/t3code/apps/server` | 8.8 / 19 / 24.7 | 8.6 / 19 / 24.4 | 4.6 / 10 / 19.7 |
| `--hidden -F Effect.gen /…/t3code` | 64.0 / 327 / 35.3 | 66.1 / 318 / 30.9 | 35.0 / 133 / 20.3 |

These were measured before the change for long lines, with `ab.py`, whose own 18 MiB are the floor of what it shows.

- Inside of the current directory ripgrep cuts that off the path, so globs and rules act as with a relative path. Anywhere
  else the globs and the global ignore file see the absolute path, and a rule with a slash can select other files than in
  the index. Such a rule leads to the walk, but only when what it names exists. `.claude/worktrees/` and
  `**/.claude/settings.local.json`, which are common, do not stand in the way.
- The first search by an absolute path starts the build of that repository's index, as a search in it does.
- Still a walk: a path through a symbolic link, `a//b`, `..`, a file, and two paths in different repositories.

## The walk

The regex of each thread was a clone on the way through the index (027), but not in the walk. Now it is in both.
30 rounds: `-uu import` 1.04 to 1.02, `-u import` 1.02 to 0.97, `-u -F Effect.gen` 1.04 to 0.96, `-uu -F 'yield*'` 1.02 to 0.94
times ripgrep's wall time, CPU 6 to 13% below ripgrep. Only the last has an interval below 1 ([0.86, 0.99]): the 3 ms
are gone, the rest is a tie. It is the same engine on the same files.

## The whole suite

`../003-exact-structural-baselines/results/`, 15 runs each, rows on which `ng` is ahead of the competitor:

| | load | output identical | CPU lower | wall lower | RSS lower |
| --- | --- | --- | --- | --- | --- |
| `final-quiet`, before | 2 to 10 | 79 | 79 | 74 | 64 |
| `031-quiet`, now | 1 to 9 | 79 | 79 | 79 | 79 |
| `031-exact-ties`, now | 11 to 15 | 79 | 79 | 78 | 77 |

The same binary in both runs. The closest rows of `031-quiet` are rgh13 in wall time (0.80) and sg05 and sg09 in memory
(0.80, 0.82). In the run under load sg13 is 1.01 in wall time: 0.38 in the quiet run. rgh31 (17.0 against 14.0 MiB) and
rgh30 (21.1 against 21.0) are above in memory there, because ripgrep got no huge pages at that moment. In the quiet run it
got them.

## Open

- `--hidden --files`: 5 MB are the tables of the two indexes and 4 MB the paths. Reading the tables in blocks (018) would help.
- `-u`, `-uu`, `-uuu` and `--no-ignore` walk: the index would have to hold what is ignored, `node_modules` too.
- A path in a hidden directory without `--hidden` walks. The second index does not say which of its files are hidden below
  a given directory, so it needs new data for a search that is mostly small.

## Rejected

- `--files` printed in blocks of 1,024 paths: no less memory (17.0 MiB).
- No limit on the threads with a long line: 25 lines less code, but 1 to 7 MiB more on `yield*` and `\p{Cyrillic}+`.
- A wait without an end for the buffer of a long line: `\b[A-Z][a-z]+Service\b` takes 113 ms with one buffer and 64 with
  two, in place of 44.

## Checks

- `mise run check`.
- `../015-exact-path-fixes/fuzz.py` on the final binary, 110 rounds per seed, 105,600 comparisons with ripgrep, 0
  differences: seeds 0 to 3000, the same with `hidden` from 10000 to 40000, and the new mode `absolute` from 300000 to 370000
  (absolute paths, searches from outside of the repository, patterns that need a byte outside of ASCII). The index answered
  16,225.
- `tests/oracle.rs`: 34 lists of arguments with absolute paths from 7 directories, and 8 global ignore rules that depend on
  the directory. The test fails when the index does not answer.
- `ng search` gives the same output for three queries.
