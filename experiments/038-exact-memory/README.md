# 038 — Memory against ripgrep's best case, `-u` from the index, and the walk

`ng grep` and `ng ast` now have a lower wall time, CPU time and peak memory than ripgrep and ast-grep on all 79 queries of
003, also when the competitor gets no huge pages, which is its best case for memory. `-u`, `-uu`, `--no-ignore` and a path
in a hidden directory use the index. A search without an index is faster than ripgrep when it has much to print.

Machine: the one of 003 (9 cores, aarch64), load 0 to 13 from other agents. Compare within one row only.

**Every index is built once again**: the format has a new version (`ngidx008`).

## The suite

`../003-exact-structural-baselines/results/`, 15 runs each, the same binary. Rows on which `ng` is ahead of the competitor:

| | load | output identical | CPU lower | wall lower | RSS lower |
| --- | --- | --- | --- | --- | --- |
| `031-quiet`, before | 1 to 9 | 79 | 79 | 79 | 79 |
| `031` without huge pages, before (62 `rg` rows) | – | – | – | – | 42 |
| `038-no-huge-pages`, now | 5 to 11 | 79 | 79 | 79 | 79 |
| `038`, now | 9 to 11 | 79 | 79 | 79 | 79 |

The memory of `-C2` (rg27 31.1 against 32.2 MiB, rgh27 40.9 against 41.2) is a tie: the ranges overlap. Both programs hold the
17 MB that they print of one file. The closest rows in wall time are rgh13 (0.90 and 0.79) and, only in the second run,
rgh25 (0.92, in `ab.py` 0.78 [0.74, 0.81]).

To repeat: `../038-exact-memory/nothp.py ./run.sh NAME` in the directory of 003. The flag goes to all child processes.

## 1. Memory

The 18 rows that were above ripgrep without huge pages, median MiB. Before: `main` at b5b6517, 15 runs with `peak.c`. Now:
`038-no-huge-pages`.

| Query | `rg` | `ng` before | `rg` | `ng` now |
| --- | --- | --- | --- | --- |
| rg13 | 30.1 | 31.3 | 30.2 | 24.5 |
| rg19 | 17.8 | 18.9 | 17.7 | 16.4 |
| rg20 | 14.0 | 16.3 | 14.0 | 12.4 |
| rg21 | 13.8 | 13.9 | 13.8 | 12.4 |
| rg23 | 13.9 | 16.8 | 14.0 | 12.5 |
| rg24 | 8.2 | 8.8 | 8.3 | 7.8 |
| rg25 | 7.0 | 8.4 | 7.1 | 6.2 |
| rg26 | 7.4 | 8.8 | 7.6 | 6.5 |
| rg27 | 32.0 | 32.0 | 32.2 | 31.1 |
| rg31 | 7.5 | 8.4 | 7.6 | 5.9 |
| rgh13 | 42.8 | 45.4 | 42.6 | 33.5 |
| rgh20 | 24.0 | 27.3 | 24.2 | 21.5 |
| rgh23 | 21.7 | 24.3 | 21.4 | 16.0 |
| rgh24 | 15.3 | 18.1 | 15.4 | 14.5 |
| rgh25 | 8.4 | 12.1 | 8.3 | 7.3 |
| rgh26 | 8.9 | 12.2 | 9.0 | 7.4 |
| rgh27 | 41.5 | 43.0 | 41.2 | 40.9 |
| rgh31 | 13.9 | 17.0 | 13.4 | 7.2 |

All 17 `ng ast` rows were below ast-grep without huge pages before this work already, and are now: closest sg05, 129 against
171 MiB.

What did it:

1. **The file table in blocks** (018 named this). A query passes over the rows 256 at a time and holds one block per thread.
   The table on disk is as it was; a small table next to it has the first path and the checksum of each block. No match with
   `--hidden`: 12.2 to 7.5 MiB, together with point 3. CPU time is the same within 2 ms. `ng search` still reads the table whole.
2. **`--files` prints while it merges** the parts of the index, instead of holding and sorting all paths: 17.0 to 7.1 MiB.
   031 rejected printing in blocks, because the list was there anyway.
3. **Packed relocations.** The grammars have 28,000 relocations, which the loader reads at every start: 677 KB, now 7 KB
   (`-z pack-relative-relocs` in `build.rs`). 0.7 MiB less on every query, the start is not slower. The binary needs glibc
   2.36 or later, or the linker's old form.
4. **Long lines.** The length of a line is known before its buffer is made, so that it never grows; the right to hold one lasts
   until the line is printed; a line that has to wait for its turn is handed over, not copied. One thread holds one, a second
   after 2 ms, and as many as want to once one was printed. rg13: 31 to 20-25 MiB.
5. `-o` and `--count-matches` search a big file in pieces too. They held 6 MiB for it. rg20 12.5 to 10.5 ms, rg23 16.8 to
   14.3 ms.
6. The second searcher of a thread, with 64 KiB, is made when there is a piece to search: 0.5 MiB on rg25.

**The price is wall time on queries that match lines of megabytes.** 25 rounds of `ab.py` at load 0 to 3, wall ms:

| Query | `rg` | before | now | now, ratio to `rg` |
| --- | --- | --- | --- | --- |
| rg04 `import` | 33.5 | 19.2 | 21.0 | 0.63 [0.60, 0.69] |
| rg05 `yield*` | 22.8 | 13.0 | 15.1 | 0.66 [0.64, 0.71] |
| rg13 `\b[A-Z][a-z]+Service\b` | 129.1 | 40.1 | 45.0 | 0.35 [0.34, 0.47] |
| rg15 `-i error.*timeout` | 42.8 | 23.0 | 25.4 | 0.59 [0.57, 0.62] |
| rg19 `\p{Cyrillic}+` | 55.4 | 33.5 | 39.6 | 0.71 [0.69, 0.73] |
| rgh04 `--hidden import` | 100.5 | 50.9 | 54.3 | 0.54 [0.52, 0.57] |
| rgh13 | 182.0 | 151.2 | 148.7 | 0.82 [0.78, 0.84] |
| rgh15 | 63.0 | 48.1 | 51.4 | 0.82 [0.74, 0.85] |

`MAX_LONG_LINES` and `LONG_LINE_WAIT` in `src/grep.rs` decide between the two. On the other 10 queries of that run the
loss against before is 0.9 ms at most.

## 2. `-u`, `-uu`, `--no-ignore`, and a path in a hidden directory

A third index, `*.ignored`, has what is in ignored directories. The first query that needs it has it built, as with the one for
`--hidden`, and every build after that renews it. The index of the hidden directories now knows which files and directories
are hidden below another hidden directory, which takes one more walk at the build.

25 rounds, wall ms, ratio to ripgrep:

| Query | `rg` | before | now | now, ratio | CPU ratio |
| --- | --- | --- | --- | --- | --- |
| `-u import` | 33.8 | 34.4 | 24.3 | 0.72 [0.67, 0.80] | 0.77 |
| `-u -F Effect.gen` | 19.2 | 19.1 | 9.9 | 0.52 [0.48, 0.54] | 0.41 |
| `--no-ignore -F Effect.gen` | 20.0 | 20.1 | 9.7 | 0.48 [0.48, 0.50] | 0.41 |
| `-u --files` | 8.2 | 12.4 | 4.5 | 0.54 [0.51, 0.59] | 0.20 |
| `-uu import` | 98.7 | 105.6 | 64.5 | 0.65 [0.62, 0.68] | 0.73 |
| `-uu -F 'yield*'` | 71.0 | 73.3 | 50.8 | 0.72 [0.69, 0.74] | 0.55 |
| `-uuu -F Effect.gen` | 167.0 | 159.6 | 170.2 | **1.02 [0.97, 1.05], a tie** | 0.76 |
| `-uuu -F zvec_never` | 255.3 | 254.1 | 229.5 | 0.90 [0.85, 0.92] | 0.68 |
| `-F Effect.gen .repos` | 44.9 | 47.6 | 21.6 | 0.48 [0.45, 0.50] | 0.44 |
| `name .github` | 6.0 | 6.0 | 2.2 | 0.36 [0.33, 0.38] | 0.76 |

- `-uuu` searches every binary file to its end, and here one thread reads a git pack of 1 GB. Its memory is a tie too (31.1
  against 29.8 MiB).
- A search in one small directory takes more memory than ripgrep: `name .github` 6.7 against 6.1 MiB (7.8 before). The start of
  the binary is the floor.

Cost on t3code, median of 9 to 15 builds:

| | before | now |
| --- | --- | --- |
| `ng index --only text` | 870 ms CPU, 251 ms, 20.2 MB | 834 ms CPU, 228 ms, 20.2 MB |
| with `--hidden` | 2,225 ms CPU, 671 ms, +36.6 MB | 2,318 ms CPU, 703 ms, +36.7 MB |
| with `--no-ignore` too | – | 2,555 ms CPU, 804 ms, +6.4 MB |

The ignored directories of t3code are small: 1,326 files, 125 MB. **In this repository it is not small**: `experiments/_data`
and `_cache` have 490,000 files with 45 GB, and the build took 180 s of CPU time, 1.3 GB of memory and 674 MB on disk, started by one
`-u`. So there is a limit, 100,000 files or 1 GB to read. Above it `-u` walks as before, and no query starts the build again.

## 3. The walk

Without an index, ratio of the wall time to ripgrep, 40 rounds:

| Query | before | now | CPU, now |
| --- | --- | --- | --- |
| `import` | 1.04 [0.98, 1.10] | 0.67 [0.64, 0.73] | 0.94 |
| `--hidden -F Effect.gen` | 1.08 [1.05, 1.15] | 0.88 [0.86, 0.91] | 0.96 |
| `-F zvec_never`, nothing to print | 1.09 [1.01, 1.14] | 1.07 [0.98, 1.13] | 0.96 |
| `--files` | 1.85 [1.80, 1.91] | 1.04 [1.01, 1.08] | 0.83 |
| `--hidden --files` | 3.53 [3.42, 3.58] | 1.03 [0.98, 1.04] | 0.84 |

- **There was something to gain, in the output.** Both programs called `write` once per file under the lock of stdout, and the
  other threads waited. Now a thread prints after 120 KiB or 10 ms, and at its end. It is the finding of 031 in another place.
- `--files` had one thread, so that its output was sorted. Now it has all, and without an index the order is as undefined as in
  ripgrep. With a lock per path it was still 1.3 times ripgrep: the paths go to the printer 256 at a time.
- **When there is nothing to print it is a tie, and nothing is left**: the same walker, regex and reads on the same files.
  Nine threads as in ripgrep instead of eight: 24.0 against 24.0 ms. Huge pages switched on again would give 4% of CPU time on
  `import`, and cost 10 to 16 MiB.

## 4. `sg09`

Two threads start with the largest files, not one: 443 to 398 ms, 0.90 [0.82, 1.01], which takes back the 6% of 031. Peak memory
fell on all five queries of that run, 145 to 122 MiB on sg09. Four threads: the same time, more memory.

## Also fixed

With one thread or `--sort`, and `-C` or `--heading`, ripgrep puts no separator in front of the line about a match in binary data.
`ng` did, in `main` too. The new lists with `-uuu` in `tests/oracle.rs` showed it.

## Rejected

- A static glibc: 0.9 MiB less on every query. `+crt-static` cannot build procedural macros without `--target`, and with it
  the binary is not in `target/release/` any more.
- A binary that is not position independent: 0.2 MiB less than with packed relocations, and no address randomization for a
  program that parses code it does not trust.
- All threads look for the literal in a large binary file before one searches it (`-uuu`, 60 lines): no gain. Two bytes, C5 BF,
  fold to `s`, and a pack of git has them everywhere.
- At most two long lines at a time without exceptions: rg13 takes 86 to 92 ms at load 12, the adopted rule 61 to 68.
- The first thread starts with the first piece of every big file: rgh13 0.80 instead of 0.91, but rgh19 0.69 instead of 0.60. A
  second thread does that now, and both are fast.

## Open

- `-C`: the output of a file is held whole. A printer that writes when it is its turn would end the two ties in memory.
- `-uuu` on a large git pack, see above.
- `--no-ignore-vcs`, `--no-ignore-parent`, `-L`, `-d` and `--max-filesize` still walk.

## Checks

- `mise run check`.
- `../015-exact-path-fixes/fuzz.py` on the final binary, 150 rounds per seed, 117,000 comparisons with ripgrep, 0 differences:
  seeds 4000 and 5000, with `hidden` 14000 and 24000, `absolute` 304000, `hidden absolute` 344000, and the new mode `ignored` alone
  504000 and 514000, with `hidden` 524000 to 544000, with both 554000 and 564000. The index answered 20,081, with `--hidden` 5,621
  and with `-u` 8,378. An earlier run of 101,400 had no difference either.
- The run before that had one, seed 24014: with `-uuu -j1 -A1` the number of separators depends on which file comes first,
  which nothing defines. The fuzzer leaves them out in that one case.
- `tests/oracle.rs`: each of the 348 lists also with `-u`, `-uu` and `-uuu`, 37 lists for ignored directories, 22 that start in a
  hidden directory, 9 edits in ignored directories, and all edits also with `-u` and `-uu`.
