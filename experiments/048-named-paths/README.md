# 048: named paths, one named file, big binary files

What [047](../047-final-measurement/README.md) found not won in the exact path, measured again with its tools after the change.
2026-12-16, 11:57 to 14:45, aarch64 Linux VM, 9 cores, btrfs, no other job. The indexes are those of 047: the format did not change.

**Won on 317 of 320 `rg` checks in wall time, and on 320 of 320 in CPU time and in memory, also against ripgrep without huge pages.** The three are walks without an index.

| item of the task | before (047) | now | |
| --- | --- | --- | --- |
| 1. memory on the eight trees, ripgrep without huge pages | 161 won, 24 ties, 55 lost | **240 won**, medians 6.9 against 5.4 MiB | closed |
| 2. one named file, wall: `otp-ex-16` | 1.19 [1.06, 1.33] | 0.74 [0.72, 0.77] | closed |
| `otp-ex-21` | 1.11 [1.06, 1.15] | 0.84 [0.82, 0.87] | closed |
| `flow-ex-16` | 1.21 [1.18, 1.24] | 0.82 [0.79, 0.84] | closed |
| 3. `-uuu -F Effect.gen`, wall | 1.07 [1.02, 1.12] | 0.40 [0.39, 0.43] | closed |
| 4. walk, wall: `-F zvec_never` | 1.05 [0.98, 1.11], a tie | 1.13 [1.03, 1.20], **lost** | **open** |
| `--files` | 1.05 [1.00, 1.09], a tie | 1.06 [0.98, 1.10], **a tie** | **open** |
| `--hidden --files` | 1.03 [0.97, 1.08], a tie | 1.00 [0.97, 1.03], **a tie** | **open** |
| walk, memory without huge pages: `import` | 1.02 [1.02, 1.04] | 0.97 [0.96, 0.98] | closed |
| 5. `name .github`, memory without huge pages | 1.13 [1.10, 1.13] | 0.95 [0.94, 0.95] | closed |
| `orchard-ex-27`, wall | 1.02 [0.99, 1.06], a tie | 0.87 [0.85, 0.92] | closed |

## The causes

1. **The dynamic loader and the shared libraries: 1.3 MiB and 0.15 to 0.25 ms of every run.** `ng --version` had 82 page faults more than `rg --version`. Found with `LD_DEBUG=statistics`, `/proc/self/smaps` and the count of minor faults; the VM gives no hardware counters, so there is nothing for `perf stat`.
   `ng` is linked with a static glibc now, as a position-independent executable.
   038 had rejected that because the binary left `target/release`: the flag for all crates breaks the procedural macros. `.cargo/rustc.sh` gives it to our own crate only.
2. **Each thread held 124 KB of a big file and a second searcher of 72 KB that only a piece with a byte order mark needs.** glibc clears a new buffer inside of an arena, so one that is never used costs its size. Pieces of 60 KB, one searcher.
3. **Eight threads for 100 small files.** The number follows the files and the bytes now, one thread for 768 KB, with a file counted as 16 KB more. On `flow-ex-15` this is 0.4 MiB and 0.3 ms of CPU time, at the same wall time.
4. **A group that nobody asks for.** `class \w+ (final )?: public \w+` makes the regex crate build a one-pass automaton of 1.3 MB, and larger tables in every thread. Only `-r` refers to groups, so `(a)` is compiled as `(?:a)`: `velox-ex-11` 9.0 to 6.9 MiB and 3.9 to 3.3 ms.
   A pattern over 10 MB when compiled is built as the user wrote it, so that one which is too large for ripgrep is refused here too.
5. **A named file was read whole** (820 page faults against 375), by a walk, after a thread for the regex. Now it is streamed, or searched in pieces from 1 MB.
6. **A pack of git has one thread.** The regex looks at pieces of it on all cores, a NUL byte ending a line as with `-uuu`. After a NUL byte in the first 64 KB, ripgrep prints one line for any match, with the place of that byte, so the rest need not be read.
   038 had tried this with the literal in folded case, which a pack has everywhere.
7. **Long lines**: a third thread may hold one, and waits 0.5 ms for it and not 2. `rg15` -20%, `rg05` -15%, `rg04` -12% in wall time, with at most 2 MiB more. It closes `orchard-ex-27`, whose memory went from 44 to 51 MiB (ripgrep: 127).

## The price: fewer random bits in the load address

The address is still random, but the kernel places a static executable of more than 2 MB at a multiple of 2 MB ([aslr.py](aslr.py), 3,000 starts):

| | addresses seen | multiple of | random bits |
| --- | ---: | ---: | ---: |
| before, dynamic | 2,762 | 64 KB | 13 |
| now, static | 511 | 2 MB | 9 |

The libraries had an address of their own, and now share that of `ng`. Stack and heap are placed as before, and the relocated tables are read-only after the start in both.
The alternative is the same code with the shared glibc ([dynamic.txt](results/dynamic.txt), 10 rounds, near results 30): wall and CPU are won on 240 of 240, but **memory without huge pages is 138 won, 15 ties, 87 lost**. To go back, delete the two lines of `[build]` in `.cargo/config.toml`.

`getpwuid_r`, which runs only when `HOME` is not set, can need shared libraries of the same glibc when users come from LDAP or the like. With `/etc/passwd` it was tested and works.

## Rerun of the stages 1, 2 and 4

[exact.sh](exact.sh): `measure.py` of 047 in random order, a parent of 1 MB, 10 to 30 rounds, every near result again with 30. Won / tie / lost. Same output: sorted lines and exit code on 320 of 320, the bytes with `--sort path` too; all fields of all records on 137 of 137 for ast-grep.

| group | checks | wall | CPU | RSS | RSS, competitor without huge pages | total wall ms | total CPU ms |
| --- | ---: | --- | --- | --- | --- | --- | --- |
| t3code, rg | 62 | 62 / 0 / 0 | 62 / 0 / 0 | 62 / 0 / 0 | 62 / 0 / 0 | 4,760 to 1,485 | 18,799 to 5,829 |
| t3code, sg | 17 | 17 / 0 / 0 | 17 / 0 / 0 | 17 / 0 / 0 | 17 / 0 / 0 | 17,669 to 5,479 | 146,905 to 40,945 |
| eight trees, rg | 240 | 240 / 0 / 0 | 240 / 0 / 0 | 240 / 0 / 0 | 240 / 0 / 0 | 3,157 to 857 | 9,130 to 2,382 |
| the same in 047 | 240 | 236 / 1 / 3 | 237 / 0 / 3 | 237 / 1 / 2 | 161 / 24 / 55 | 3,229 to 918 | 9,371 to 2,446 |
| eight trees, sg | 120 | 120 / 0 / 0 | 120 / 0 / 0 | 120 / 0 / 0 | 120 / 0 / 0 | 23,049 to 8,803 | 176,776 to 57,980 |
| `-u`, paths (`moved`) | 13 | 13 / 0 / 0 | 13 / 0 / 0 | 13 / 0 / 0 | 13 / 0 / 0 | 783 to 320 | 3,094 to 1,530 |
| the same in 047 | 13 | 12 / 0 / 1 | 13 / 0 / 0 | 13 / 0 / 0 | 11 / 1 / 1 | 768 to 599 | 3,094 to 1,954 |
| walk, no index | 5 | 2 / 2 / **1** | 5 / 0 / 0 | 5 / 0 / 0 | 5 / 0 / 0 | 150 to 135 | 710 to 648 |
| the same in 047 | 5 | 2 / 3 / 0 | 4 / 1 / 0 | 5 / 0 / 0 | 3 / 1 / 1 | 162 to 142 | 758 to 679 |

`run.sh` of 003 (15 runs, hyperfine) has 79 of 79 rows won with huge pages on, and 78 without: **`rgh27` is a tie in memory, 0.99 [0.88, 1.00]**. Every row, by tree and tool: [tables.md](results/tables.md), [suite.txt](results/suite.txt), [trees.txt](results/trees.txt), [moved.txt](results/moved.txt).

The closest wins in memory: `gravitino-ex-22` 0.98 [0.97, 1.00], where the bound is below 1 only in the third digit, so read it as a tie; `import` in the walk, `gravitino-ex-11`, `gravitino-ex-19` and `-F Effect.gen .repos` 0.97. The kernel counts memory per core in steps of 128 KB, which is 2% here.

## Named files of other sizes

047 had three, the largest with 0.8 MB. [named.sh](named.sh) with [ab.c](ab.c), without huge pages for ripgrep, ratio of wall time to ripgrep ([named.txt](results/named.txt)):

| file | before | now | CPU ms: `rg`, now | MiB: `rg`, now |
| --- | --- | --- | --- | --- |
| 5 bytes | 1.04 [1.04, 1.05] | 0.53 [0.53, 0.54] | 1.0, 0.5 | 5.0, 4.5 |
| three small files | 0.92 [0.89, 0.95] | 0.20 [0.19, 0.22] | 3.3, 1.3 | 6.3, 4.6 |
| 2 MB, no match | 1.45 [1.43, 1.46] | 0.65 [0.64, 0.65] | 1.2, 1.0 | 7.0, 5.1 |
| 20 MB, no match | 3.29 [3.23, 3.36] | 0.71 [0.69, 0.75] | 2.3, **5.0** | 24, 5.6 |
| 20 MB, 620 matches | 2.74 [2.70, 2.78] | 0.57 [0.54, 0.58] | 3.0, **5.2** | 24, 5.7 |
| 20 MB, `-c`, many matches | 1.32 [1.30, 1.34] | 0.24 [0.23, 0.25] | 8.6, 7.9 | 24, 5.6 |
| 20 MB, many matches | 1.40 [1.37, 1.42] | 0.65 [0.60, 0.68] | 14, **24** | 24, 10 |
| 200 MB, no match | 6.55 [6.29, 6.93] | 0.81 [0.74, 0.86] | 10, **35** | 196, 6.2 |
| one line of 13 MB, no match | 2.59 [2.54, 2.64] | **1.46 [1.43, 1.49]** | 2.1, **5.4** | 18, 5.6 |
| one line of 13 MB, printed | 3.39 [3.32, 3.47] | **2.75 [2.71, 2.80]** | 2.5, **9.2** | 18, **19** |

ripgrep maps the file and copies nothing. Without mmap in our code the CPU time of a large file cannot be won.

## Equality

| check | comparisons | different |
| --- | ---: | ---: |
| `fuzz.py` of 015, the 18 lists of modes of 047, seeds 10,000,000 to 10,170,000 | 162,000 | 0 |
| [fuzz_big.py](fuzz_big.py), new: files of 1 to 3 MB with NUL bytes, marks and long lines, named and with `-uuu`, patterns with groups | 21,600 | 0 |
| timed checks | 457 | 0 |
| `mise run check`, with `tests/oracle.rs`, `tests/exact_review.rs` and two new tests in `tests/grep_split.rs` | | 0 fail |
| reproductions of 033 and 046 | 24 cases | the side of 047 in each (033 case 6 stays open by decision) |

`fuzz_big.py` met a case in which ripgrep does not agree with itself: where it leaves a binary file depends on the files that the same thread has read before. `ng` gives the answer of a fresh buffer. The fuzzer compares such a file alone.

## Rejected

- **The code that `ng grep` never runs in one place** (`--section-ordering-file`): 44% of the Rust code, but no less memory. LLVM merges equal functions, and hot ones carry the names of cold crates.
- `opt-level = "s"` for clap, serde and the YAML parser: 130 KB less code, 0.1 to 0.3 MiB more memory.
- 2 MB of work per thread: `galaxy-ex-16` 2.3 to 3.1 ms. Pieces of 28 KB: `gravitino-ex-22` 16% slower, no less memory elsewhere.
- Small files read with two `pread` and searched as a slice: 4% less CPU time in the walk, nothing with an index, and `gravitino-ex-06` was above ripgrep in memory.
- Nine threads in the walk, as ripgrep has: no difference in 150 rounds, more CPU time.

## Not won

1. **The walk without an index when little is printed**, against ripgrep with huge pages. `-F zvec_never` 1.13 [1.03, 1.20] lost above. With more rounds (150 to 200, `ab.c`, not stored) it was 1.04 [1.01, 1.08], 1.03 [1.00, 1.05] and 1.03 [0.99, 1.05], the binary of before 1.04 and 1.07.
   `--files` 0.98 to 0.99, `--hidden --files` 0.97 to 1.01: ties. Against ripgrep without huge pages `--files` (0.92) and `--hidden --files` (0.95) are won and `-F zvec_never` is a tie (1.00 [0.96, 1.01]).
   Both programs use the walk of the `ignore` crate, whose threads sleep for 1 ms when they find no work, at the start and at the end.
2. **CPU time of a named file of more than a few MB**, and **a named file that is one line of megabytes** in all three metrics when the line is printed. See the table.
3. **`rgh27`** in `run.sh`: a tie in memory without huge pages. `gravitino-ex-22`: nearly one.

## Open

- 128 KB of the tables that are relocated at every start belong to `unicode-normalization-alignments`, which only `ng search` uses. Tables without pointers would save that and 32 page faults on every run of `ng`. `src/search/` was not to be touched here.
- The limits (768 KB per thread, pieces of 60 KB, the waits for long lines) were chosen on about 20 of the checks above, not on trees that nobody had looked at.

See [experiment 047](../047-final-measurement/README.md#repeat-the-comparisons) for
private work directories, retained indexes, and failure diagnostics on a rerun.
