# 050: named files, binary and with very long lines

What [049](../049-final-measurement-2/README.md) found lost in files that the user names, measured again with its tools after the change.
2026-12-16, aarch64 Linux VM, 9 cores, 11 GB. "Before" is the binary of 049, measured in the minutes before the binary of now.

**All 17 cases of 049 are won in wall time and in memory (before: 9 and 11 of 17). CPU time is still lost on 12, by less, and the rest of it is the price of the copy.
The 315 checks with an index stay won in all metrics.** Output is equal everywhere.

| item | before | now | |
| --- | --- | --- | --- |
| 1. a named binary file, wall | 1.77 to 6.12 | 0.69 to 0.90 | closed |
| the same, CPU | 2.07 to 7.14 | 0.98 (tie) to 2.16 | smaller, **not closed** |
| the same, memory | 0.97 to 4.62 | 0.07 to 0.92 | closed |
| 2. named text, 20 MB and 200 MB, no match, CPU | 2.21, 3.46 | 1.56, 2.40 | smaller, **not closed** |
| 3. one line of 13 MB, wall: no match, printed | 1.68, 3.31 | 0.80, 0.68 | closed for patterns of bounded length |
| the same, CPU | 2.90, 4.37 | 1.52, 1.27 | smaller, **not closed** |
| the same, memory, printed | 1.04 | 0.28 | closed |
| 4. the walk without an index, wall: 3 checks | ties | ties | unchanged, no cause that can be removed |

## Which search takes which path

For a file that the user names, when all arguments are files and there are at most ten of them (ripgrep maps these):

| file and flags | path | memory |
| --- | --- | --- |
| 1 MB and more, plain output: matches with or without `-n`, `-N`, `-H`, `-0`, `-M`, `-v`, `-o`, and `-c`, `--count-matches`, `-l`, `-q`, `-i`, `-w`, `-x`, `-a` (`-o` with `-M` is not plain) | **pieces** of 60 KB on up to 3 threads, or on all cores when they are slow | 64 KB per thread |
| 64 KB and more, any other flag: context, `-m`, `-b`, `--column`, `--vimgrep`, `--files-without-match`, `-r`, `--trim`, `--crlf`, `--passthru`, colors, headings | **a stream** on one thread, whose printer sees what it would see of a mapped file | 64 KB and the longest line |
| a byte order mark | a stream, as ripgrep reads it too | the same |
| `-U` with a pattern that can match a line break; `\A`, `\z`, `(?-m)^`, `(?-m)$`; `-v` with `-m`; `--json` when there is a NUL byte | read **whole** | as long as the file |
| below 64 KB | read whole | 64 KB |

In pieces, a line that is longer than a piece is searched in **parts** when the pattern has a bounded length of at most 4,092 bytes, and without `-v`, `-o` and `--count-matches`.
With one of these flags, or with a pattern such as `foo\w*`, one thread holds the whole line, as before.

## What was found, and what was done

1. **NUL bytes.** ripgrep searches a mapped file as one slice. It looks for a NUL byte in the first 64 KB, and then only in the lines it prints.
   - With one in the first 64 KB, any match gives one line with the place of that byte. So the pieces need not be in order, the first match in any of them ends the search, and nothing is held.
   - Counts and `-l` do not depend on NUL bytes at all.
   - For all other flags `MappedSink` sits between the searcher and the printer. The searcher streams and knows nothing of NUL bytes; the sink looks for them where ripgrep would, and shows the printer a searcher that does look.
2. **The file was read twice.** Before every search with a flag that is not plain, all of the file was read to see whether it has a NUL byte. 049 had no case with such a flag: **`-C2` on 20 MB of text was 1.46 to 1.93 times slower than ripgrep, `-m1` 1.46 times.** The sink made that pass needless; `-m1` is at 0.61 now.
3. **One long line.** One thread looked for the end of the line and for a literal, then read the line again into 13 MB of new memory, which costs 3,300 page faults.
   - Each piece now searches its part of the line, with 4 KB more behind it and 4 bytes in front, so that `\b`, `^` and `$` see what is really there. When the results are put in order, a line matches if one of its parts does.
   - It is printed with `std::io::copy` from the file to stdout. Linux does that with `sendfile` or `splice`, so the line never is in our memory.
4. **CPU time that was ours**, for a literal without a match:

   | | 20 MB | 200 MB |
   | --- | --- | --- |
   | ripgrep | 2.1 ms | 9.7 ms |
   | `ng` before, 9 threads | 4.5 to 5.0 | 33 to 34 |
   | a search for NUL bytes in every piece, now gone, one thread | – | 2.5 to 3 |
   | `memchr_iter().count()` for line numbers, now with arithmetic on bytes that the compiler turns into vectors | 0.45 to 0.22 | 4.8 to 2.4 |
   | threads that only wait for the memory: 3 instead of 9, unless the first thread needs more than 190 µs for its first 16 pieces | about 1.3 | about 7 |
   | **`ng` now** | **3.0** | **23.0** |

## The floor without mmap

[floor.c](floor.c) is 40 lines of C: read a file in pieces and look for one byte, or map it and do the same. CPU time of the process ([floor.txt](results/floor.txt)):

| | 20 MB | 200 MB |
| --- | ---: | ---: |
| mapped, search | 0.83 ms | 5.7 ms |
| `pread` of 60 KB, nothing else | 0.96 | 7.6 |
| `pread` of 60 KB and the same search, 1 thread | 1.35 | 11.4 |
| the same, 256 KB | 1.30 | 10.4 |
| the same, 60 KB, 3 threads | 1.83 | 14.8 |
| the same, 60 KB, 9 threads | 2.84 | 20.5 |
| ripgrep | 2.1 | 9.7 |
| `ng -j1` | 2.5 | 19.5 |
| `ng -j1 -N` | 2.3 | 17.2 |

- **The copy alone costs 0.5 ms at 20 MB and 5 to 6 ms at 200 MB more than the map**, with a search that does nothing else. At 200 MB that is more than half of ripgrep's whole time, so **CPU time cannot be won there without mmap**, whatever we do.
- At 20 MB one thread comes to 1.17 of ripgrep, and to 1.07 without line numbers. It would give up the wall time: 2.6 ms instead of 1.6, ripgrep has 2.2. Three threads keep that win and cost 0.5 ms of CPU time.
- Larger buffers gain 3 to 8% of the CPU time in C on one thread, and take the memory of each thread out of the heap of glibc (048). Not done.

## Files that the user names

[named.py](../049-final-measurement-2/named.py) of 049, 60 rounds in random order, a parent of 1 MB. Same output on 17 of 17.

| file | wall before | wall | CPU before | CPU | RSS before | RSS | RSS, no huge pages | wall ms: `rg`, `ng` | CPU ms | MiB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 5 bytes | 0.55 [0.54, 0.57] | 0.60 [0.58, 0.61] | 0.55 [0.53, 0.56] | 0.58 [0.57, 0.59] | 0.89 [0.88, 0.89] | 0.87 [0.86, 0.87] | 0.87 [0.86, 0.87] | 1.0, 0.6 | 1.0, 0.6 | 5.1, 4.4 |
| three small files | 0.19 [0.18, 0.20] | 0.20 [0.18, 0.23] | 0.41 [0.38, 0.44] | 0.40 [0.37, 0.47] | 0.18 [0.18, 0.19] | 0.19 [0.18, 0.19] | 0.73 [0.73, 0.75] | 6.4, 1.3 | 3.2, 1.3 | 25.0, 4.6 |
| 2 MB, no match | 0.69 [0.66, 0.73] | 0.70 [0.69, 0.72] | 0.93 [0.90, 0.99] | 0.95 [0.93, 0.97] | 0.73 [0.73, 0.73] | 0.72 [0.72, 0.72] | 0.72 [0.72, 0.72] | 1.1, 0.8 | 1.1, 1.0 | 7.0, 5.0 |
| 20 MB, no match | 0.79 [0.75, 0.84] | 0.78 [0.77, 0.80] | **2.21 [2.12, 2.30] lost** | **1.56 [1.54, 1.58] lost** | 0.23 [0.23, 0.23] | 0.21 [0.21, 0.21] | 0.21 [0.21, 0.21] | 2.0, 1.6 | 1.9, 3.0 | 24.1, 5.0 |
| 20 MB, some matches | 0.62 [0.58, 0.67] | 0.64 [0.63, 0.65] | **1.85 [1.76, 1.90] lost** | **1.29 [1.28, 1.30] lost** | 0.23 [0.23, 0.24] | 0.21 [0.21, 0.21] | 0.21 [0.21, 0.21] | 2.7, 1.7 | 2.6, 3.3 | 24.1, 5.0 |
| 20 MB, -c, many matches | 0.25 [0.24, 0.28] | 0.34 [0.34, 0.35] | 0.92 [0.91, 0.95] | 0.81 [0.80, 0.82] | 0.23 [0.23, 0.24] | 0.21 [0.21, 0.21] | 0.21 [0.21, 0.21] | 8.1, 2.8 | 8.0, 6.4 | 24.2, 5.0 |
| 20 MB, many matches | 0.64 [0.62, 0.67] | 0.57 [0.54, 0.60] | **1.60 [1.54, 1.66] lost** | **1.40 [1.36, 1.46] lost** | 0.41 [0.41, 0.42] | 0.41 [0.40, 0.42] | 0.41 [0.41, 0.42] | 13.7, 7.9 | 13.6, 19.0 | 24.1, 9.9 |
| 200 MB, no match | 0.85 [0.80, 0.88] | 0.87 [0.86, 0.87] | **3.46 [3.39, 3.54] lost** | **2.40 [2.38, 2.41] lost** | 0.03 [0.03, 0.03] | 0.03 [0.03, 0.03] | 0.03 [0.03, 0.03] | 9.4, 8.2 | 9.4, 22.4 | 195.7, 5.1 |
| one line of 13 MB, no match | **1.68 [1.66, 1.75] lost** | 0.80 [0.77, 0.83] | **2.90 [2.81, 3.02] lost** | **1.52 [1.48, 1.57] lost** | 0.31 [0.31, 0.31] | 0.28 [0.28, 0.28] | 0.28 [0.28, 0.28] | 2.0, 1.6 | 2.0, 3.0 | 17.9, 5.0 |
| one line of 13 MB, printed | **3.31 [3.23, 3.40] lost** | 0.68 [0.67, 0.70] | **4.37 [4.26, 4.50] lost** | **1.27 [1.26, 1.29] lost** | **1.04 [1.03, 1.04] lost** | 0.28 [0.28, 0.28] | 0.28 [0.28, 0.28] | 2.4, 1.7 | 2.4, 3.0 | 17.9, 5.0 |
| binary 4 MB, no match | **1.77 [1.72, 1.80] lost** | 0.76 [0.74, 0.79] | **2.07 [2.02, 2.13] lost** | **1.21 [1.16, 1.25] lost** | 0.97 [0.95, 0.97] | 0.54 [0.54, 0.54] | 0.54 [0.54, 0.54] | 1.4, 1.1 | 1.4, 1.6 | 9.3, 5.0 |
| binary 4 MB, match | **1.82 [1.76, 1.87] lost** | 0.69 [0.66, 0.71] | **2.15 [2.09, 2.20] lost** | **1.05 [1.01, 1.08] lost** | **1.10 [1.10, 1.12] lost** | 0.61 [0.61, 0.61] | 0.61 [0.61, 0.61] | 1.4, 1.0 | 1.3, 1.4 | 8.2, 5.0 |
| binary 20 MB, no match | **3.40 [3.34, 3.53] lost** | 0.79 [0.76, 0.82] | **3.77 [3.70, 3.93] lost** | **1.60 [1.56, 1.68] lost** | **1.00 [1.00, 1.00] tie** | 0.21 [0.21, 0.21] | 0.21 [0.21, 0.21] | 2.5, 1.9 | 2.4, 3.8 | 23.9, 5.0 |
| binary 20 MB, regex, no match | **2.03 [2.01, 2.06] lost** | 0.90 [0.88, 0.92] | **2.19 [2.17, 2.22] lost** | **1.26 [1.24, 1.29] lost** | **1.00 [0.96, 1.00] tie** | 0.22 [0.22, 0.22] | 0.22 [0.22, 0.22] | 5.4, 4.9 | 5.3, 6.7 | 24.5, 5.4 |
| binary 20 MB, match | **6.12 [5.91, 6.59] lost** | 0.86 [0.80, 0.90] | **7.14 [6.74, 7.60] lost** | **0.98 [0.93, 1.04] tie** | **4.62 [4.60, 4.63] lost** | 0.92 [0.92, 0.94] | 0.92 [0.92, 0.96] | 1.2, 1.0 | 1.1, 1.1 | 5.2, 4.8 |
| binary 20 MB, -a -c | 0.53 [0.49, 0.56] | 0.62 [0.58, 0.65] | **1.63 [1.49, 1.68] lost** | **1.24 [1.16, 1.30] lost** | 0.23 [0.23, 0.23] | 0.21 [0.21, 0.21] | 0.21 [0.21, 0.21] | 3.0, 1.9 | 3.0, 3.7 | 23.9, 5.0 |
| binary 67 MB, no match | **5.21 [5.04, 5.30] lost** | 0.86 [0.84, 0.88] | **5.49 [5.34, 5.59] lost** | **2.16 [2.09, 2.21] lost** | **1.01 [1.00, 1.01] lost** | 0.07 [0.07, 0.07] | 0.07 [0.07, 0.07] | 4.9, 4.2 | 4.8, 10.3 | 69.5, 5.0 |
| won / tie / lost | 9 / 0 / 8 | 17 / 0 / 0 | 4 / 0 / 13 | 4 / 1 / 12 | 11 / 2 / 4 | 17 / 0 / 0 | 17 / 0 / 0 | | | |

## Flags that 049 did not have

The archived [flags.py](flags.py) results mark both `--json` rows as different.
On a rerun, the script searches the files it prepares in a private directory under `TMPDIR`.
Both comparisons ignore the time in each file’s `end` record and the final summary that only ripgrep prints.
A changed match or count still fails the stage, as does a different record order with `--sort path`.

| file | wall before | wall | CPU before | CPU | RSS before | RSS | RSS, no huge pages | wall ms: `rg`, `ng` | CPU ms | MiB |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| text 20 MB, -C2, some matches | **1.46 [1.45, 1.48] lost** | **1.06 [1.03, 1.08] lost** | **1.48 [1.47, 1.49] lost** | **1.06 [1.04, 1.08] lost** | 0.21 [0.21, 0.21] | 0.21 [0.21, 0.21] | 0.21 [0.21, 0.21] | 2.8, 3.0 | 2.7, 2.9 | 24.1, 5.0 |
| text 20 MB, -C2, no match | **1.93 [1.91, 1.94] lost** | **1.38 [1.36, 1.39] lost** | **1.96 [1.95, 1.98] lost** | **1.39 [1.38, 1.40] lost** | 0.20 [0.20, 0.20] | 0.20 [0.20, 0.20] | 0.20 [0.20, 0.20] | 2.0, 2.7 | 1.9, 2.6 | 24.1, 4.9 |
| text 20 MB, -m1 | **1.46 [1.43, 1.51] lost** | 0.61 [0.60, 0.63] | **1.49 [1.45, 1.55] lost** | 0.60 [0.59, 0.62] | 0.91 [0.91, 0.91] | 0.91 [0.91, 0.91] | 0.91 [0.91, 0.91] | 1.0, 0.6 | 1.0, 0.6 | 5.4, 4.9 |
| text 20 MB, -b, many matches | **1.00 [0.99, 1.01] tie** | **1.01 [0.96, 1.04] tie** | **1.00 [0.99, 1.01] tie** | **1.01 [0.97, 1.04] tie** | 0.85 [0.83, 0.85] | 0.86 [0.86, 0.86] | 0.86 [0.86, 0.86] | 15.5, 15.6 | 15.4, 15.5 | 24.1, 20.8 |
| text 20 MB, --json, many matches | 0.51 [0.50, 0.51] | 0.51 [0.50, 0.51] | 0.51 [0.50, 0.51] | 0.51 [0.50, 0.51] | **1.39 [1.39, 1.42] lost** | **1.40 [1.40, 1.43] lost** | **1.40 [1.40, 1.43] lost** | 84.4, 42.8 | 84.2, 42.6 | 24.2, 33.9 |
| text 20 MB, -U | **3.17 [3.09, 3.23] lost** | **2.60 [2.54, 2.65] lost** | **3.21 [3.14, 3.28] lost** | **2.64 [2.58, 2.69] lost** | 0.98 [0.98, 0.98] | 0.98 [0.98, 0.98] | 0.98 [0.98, 0.98] | 2.9, 7.6 | 2.9, 7.6 | 24.2, 23.8 |
| text 20 MB, regex, no match | 0.27 [0.26, 0.27] | 0.24 [0.24, 0.25] | **1.08 [1.07, 1.09] lost** | **1.08 [1.07, 1.08] lost** | 0.24 [0.24, 0.25] | 0.24 [0.24, 0.25] | 0.24 [0.24, 0.25] | 39.4, 9.5 | 39.2, 42.3 | 24.9, 6.0 |
| binary 4 MB, -C2, no match | **1.46 [1.43, 1.51] lost** | **1.03 [1.00, 1.06] tie** | **1.48 [1.45, 1.54] lost** | **1.04 [1.00, 1.07] lost** | 0.95 [0.95, 0.95] | 0.55 [0.55, 0.55] | 0.55 [0.55, 0.55] | 1.4, 1.4 | 1.3, 1.4 | 9.3, 5.1 |
| binary 4 MB, -b, match | **1.52 [1.35, 1.68] lost** | 0.86 [0.85, 0.88] | **1.54 [1.36, 1.71] lost** | 0.87 [0.85, 0.88] | **1.09 [1.09, 1.09] lost** | 0.63 [0.63, 0.63] | 0.63 [0.63, 0.63] | 1.4, 1.2 | 1.3, 1.1 | 8.2, 5.1 |
| binary 4 MB, -c | **1.60 [1.56, 1.64] lost** | 0.69 [0.67, 0.74] | **1.92 [1.89, 1.96] lost** | **1.09 [1.05, 1.15] lost** | 0.96 [0.96, 0.98] | 0.54 [0.54, 0.54] | 0.54 [0.54, 0.54] | 1.5, 1.1 | 1.5, 1.6 | 9.3, 5.0 |
| binary 4 MB, --json, match | **1.31 [1.28, 1.32] lost** | **1.36 [1.33, 1.39] lost** | **1.32 [1.30, 1.34] lost** | **1.37 [1.34, 1.41] lost** | 0.95 [0.95, 0.95] | 0.96 [0.96, 0.97] | 0.97 [0.97, 0.97] | 1.8, 2.4 | 1.7, 2.3 | 9.3, 9.0 |
| binary 4 MB, -U | **1.52 [1.48, 1.54] lost** | **1.56 [1.51, 1.59] lost** | **1.53 [1.50, 1.56] lost** | **1.57 [1.54, 1.62] lost** | **1.08 [1.08, 1.08] lost** | **1.10 [1.09, 1.10] lost** | **1.10 [1.10, 1.10] lost** | 1.4, 2.2 | 1.3, 2.1 | 8.2, 9.0 |
| one line of 13 MB, -c | **3.30 [3.22, 3.42] lost** | 0.70 [0.69, 0.72] | **4.51 [4.41, 4.69] lost** | **1.37 [1.35, 1.38] lost** | **1.03 [1.03, 1.03] lost** | 0.28 [0.28, 0.28] | 0.28 [0.28, 0.28] | 2.1, 1.5 | 2.0, 2.8 | 17.9, 5.0 |
| one line of 13 MB, -o | **3.01 [2.89, 3.07] lost** | **2.64 [2.56, 2.78] lost** | **4.00 [3.84, 4.06] lost** | **3.30 [3.23, 3.46] lost** | **1.04 [1.03, 1.04] lost** | **1.00 [1.00, 1.00] lost** | **1.00 [1.00, 1.00] lost** | 2.8, 7.5 | 2.8, 9.1 | 17.9, 17.9 |
| one line of 13 MB, -v | **2.86 [2.81, 2.95] lost** | **2.74 [2.67, 2.82] lost** | **3.91 [3.85, 4.07] lost** | **3.46 [3.37, 3.57] lost** | **1.03 [1.02, 1.03] lost** | 0.99 [0.99, 0.99] | 1.00 [0.99, 1.00] | 2.5, 6.7 | 2.4, 8.3 | 17.9, 17.8 |
| one line of 13 MB, unbounded | **3.03 [2.93, 3.10] lost** | **2.82 [2.74, 2.91] lost** | **4.05 [3.96, 4.17] lost** | **3.53 [3.45, 3.61] lost** | **1.04 [1.03, 1.04] lost** | **1.00 [1.00, 1.00] lost** | **1.00 [1.00, 1.00] lost** | 2.6, 7.4 | 2.6, 9.1 | 18.1, 18.1 |
| won / tie / lost | 2 / 1 / 13 | 6 / 2 / 8 | 1 / 1 / 14 | 3 / 1 / 12 | 9 / 0 / 7 | 12 / 0 / 4 | 12 / 0 / 4 | | | |

## Rerun of the `rg` rows of stages 1, 2 and 4

[exact.sh](exact.sh). Won / tie / lost, same output on 320 of 320, also byte for byte with `--sort path`. The last two columns are the totals of 049.

| group | checks | same output | wall | CPU | RSS | RSS, no huge pages | total wall ms | total CPU ms | 049: wall ms | CPU ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| suite | 62 | 62 | 62 / 0 / 0 | 62 / 0 / 0 | 62 / 0 / 0 | 62 / 0 / 0 | 4,423 to 1,411 | 18,442 to 5,599 | 4,572 to 1,422 | 18,108 to 5,627 |
| juju | 30 | 30 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 366 to 97 | 977 to 268 | 384 to 102 | 1,005 to 280 |
| otp | 30 | 30 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 285 to 78 | 605 to 153 | 307 to 83 | 643 to 165 |
| iggy | 30 | 30 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 342 to 90 | 784 to 220 | 339 to 90 | 776 to 219 |
| galaxy | 30 | 30 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 383 to 89 | 1,059 to 235 | 381 to 85 | 1,014 to 224 |
| gravitino | 30 | 30 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 401 to 116 | 1,306 to 357 | 400 to 110 | 1,265 to 345 |
| velox | 30 | 30 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 357 to 85 | 908 to 207 | 358 to 82 | 873 to 200 |
| orchard | 30 | 30 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 618 to 162 | 2,380 to 567 | 605 to 179 | 2,277 to 631 |
| flow | 30 | 30 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 30 / 0 / 0 | 371 to 95 | 1,187 to 253 | 373 to 92 | 1,121 to 249 |
| moved | 13 | 13 | 13 / 0 / 0 | 13 / 0 / 0 | 13 / 0 / 0 | 13 / 0 / 0 | 785 to 302 | 3,082 to 1,492 | 761 to 309 | 3,002 to 1,491 |
| walk | 5 | 5 | 2 / 3 / 0 | 5 / 0 / 0 | 5 / 0 / 0 | 5 / 0 / 0 | 153 to 139 | 726 to 651 | 148 to 132 | 701 to 631 |

Nothing that was won is lost. The nearest checks, with everything that has an upper bound of 0.97 or more, and the walk:

| group | check | wall | CPU | RSS | RSS, no huge pages |
| --- | --- | --- | --- | --- | --- |
| suite | rgh27 | 0.61 [0.59, 0.63] | 0.24 [0.24, 0.25] | 0.72 [0.61, 0.74] | 0.94 [0.80, 0.98] |
| gravitino | gravitino-ex-16 | 0.63 [0.60, 0.67] | 0.72 [0.70, 0.74] | 0.31 [0.31, 0.33] | 0.96 [0.94, 0.99] |
| gravitino | gravitino-ex-22 | 0.34 [0.32, 0.36] | 0.63 [0.60, 0.64] | 0.25 [0.24, 0.26] | 0.98 [0.97, 0.99] |
| walk | import | 0.71 [0.67, 0.75] | 0.92 [0.91, 0.94] | 0.65 [0.65, 0.66] | 0.97 [0.96, 0.98] |
| walk | --hidden -F Effect.gen | 0.89 [0.86, 0.93] | 0.94 [0.93, 0.96] | 0.51 [0.48, 0.60] | 0.83 [0.78, 0.99] |
| walk | -F zvec_never | **1.02 [0.99, 1.06] tie** | 0.95 [0.90, 0.98] | 0.41 [0.40, 0.42] | 0.89 [0.87, 0.93] |
| walk | --files | **1.04 [0.97, 1.09] tie** | 0.76 [0.72, 0.80] | 0.25 [0.25, 0.25] | 0.80 [0.79, 0.82] |
| walk | --hidden --files | **1.02 [0.99, 1.08] tie** | 0.77 [0.74, 0.80] | 0.34 [0.32, 0.35] | 0.65 [0.64, 0.69] |

The memory of small indexed searches is 60 to 190 KB (1 to 3%) above 049, in pages of the program itself: the code that runs is spread over one to three more windows of 64 KB, in which Linux maps a file.
A first version had taken two checks of `gravitino` to a tie and a loss in memory without huge pages: the fields for parts of long lines had doubled the size of every result that waits for its turn. They are in a box now.

## The walk without an index

A tie again, with 200 rounds too: `-F zvec_never` 1.014 [0.995, 1.042], `--files` 0.998 [0.986, 1.013]; without huge pages for ripgrep (100 rounds) 1.007 [0.966, 1.039] and 0.955 [0.926, 0.973].

- `ng` has 2,600 page faults where ripgrep has 630. Without huge pages ripgrep has 2,670, and then nothing is left of the difference in `-F zvec_never`. So ripgrep gets its heap in pages of 2 MB, and that is the one thing found that it does not do and `ng` does.
- Huge pages need `madvise`, which needs `unsafe`. The setting of glibc for it (`glibc.malloc.hugetlb=1`) changes neither the time nor the faults: the heap of a thread is too small. No trimming: no difference. One arena for all threads: 1.48 times slower. Nine threads instead of eight: no difference.
- The start is not it: from the start to the walk it takes 0.1 ms.

## Equality

| what | comparisons | different |
| --- | ---: | ---: |
| [fuzz_named.py](fuzz_named.py), new: named files of 5 bytes to 6 MB, NUL bytes at the start, around 64 KB, in the middle, at the end, in the matching line and outside of it; lines from 1 KB to the whole file; 42 flags and pairs of flags | 142,415 | 0 |
| of these in pieces | 49,775 | |
| in pieces, in a file with a NUL byte / with a line of more than 64 KB | 17,618 / 30,099 | |
| as a stream that looks mapped | 38,578 | |
| fuzzer of 015, all modes of 048, 24,828 from the index | 162,000 | 0 |
| `fuzz_big.py` of 048, 2,901 from the index | 21,600 | 0 |
| timed checks | 353 | 0 |
| `mise run check`, with `tests/oracle.rs`, `tests/exact_review.rs`, `tests/grep_split.rs` and a new test `a_long_line_in_parts` | | 0 fail |

[equality.txt](results/equality.txt). Versions of the code before the last one had another 189,859 comparisons of named files, 0 different.

- **A defect of before, fixed:** `-v` with `-m` in a named file of more than 64 KB printed other context and other numbers in `--json` than ripgrep, because ripgrep's answer depends on how much it has in memory. Such a file is read whole.
- **ripgrep unlike itself**, 3 times: a file with a byte order mark goes through a buffer that keeps the size of the longest line before. Named twice, it prints a line the first time and not the second. The fuzzer compares each file alone then, as `fuzz_big.py` does. `ng` gives the answer of a fresh buffer, as before.
- `--binary` is not a flag of `ng`. For a named file it changes nothing in ripgrep, so the fuzzer gives it to ripgrep only. 133 comparisons were left out: ripgrep 16 panics on `-m 1 -C 2 -v`, and needs more than 20 s for some `-U ^`.

## Rejected

- **Line breaks counted only once something has matched.** It would save 0.2 ms of 20 MB without a match. But one match at the end means to read and count everything before it again, which costs more than it saves.
- `find_at` for the parts of a line: it builds a second automaton in each thread. The end of the shortest match is enough: a match a little behind the part is in the same line.
- `#[cold]` on the new functions, and the bounds of the pattern computed always: no less memory.
- Four threads for a literal: 200 MB in 8.0 ms instead of 9.2 with the code of that moment, for 12% more CPU time; nothing at 20 MB. Wall time is won with three.

## Not won

1. **CPU time of a named file from 4 MB on**: 1.05 to 1.60 times ripgrep up to 20 MB, 2.16 at 67 MB, 2.40 at 200 MB. Won at 2 MB and below, and where the search itself is expensive (`-c` with many matches, 0.81). A tie where the first piece has a match. The floor is above.
2. **Context in a large named file**: `-C2` on 20 MB 1.06 [1.03, 1.08] with matches and 1.38 [1.36, 1.39] without, on one thread. On 4 MB of binary data a tie, 1.03 [1.00, 1.06]. To search it in pieces, a piece would have to know the lines around it.
3. **`-U` with a pattern over a line break**: 1.56 and 2.60. The file must be in memory as a whole, and new memory costs a page fault for each 4 KB.
4. **`--json` of a binary file with a match**: 1.36 [1.33, 1.39]. The record of the end has numbers that only the searcher can make, so the file is read whole.
   Its memory on text with many matches is 1.40 times ripgrep's, because the output of a file is held until the file is done; the time is 0.51.
5. **One line of 13 MB with `-o`, `-v` or a pattern without a limit**: wall 2.64 to 2.82, memory 0.99 to 1.00.
6. **The walk** when little is printed: ties.
7. `-b` on 20 MB with many matches: a tie, as before.

See [experiment 047](../047-final-measurement/README.md#repeat-the-comparisons) for
private work directories, retained indexes, and failure diagnostics on a rerun.
