# 018 — Cost of the exact path

`ng grep` now uses less CPU time and less peak memory than ripgrep 16.0.0 on all 31 `rg` queries of experiment 003 on
t3code, with the same output. Before, it used more memory on 25 of them and more CPU time on 5.

The machine had 9 cores and a load of 60 to 70 from other work during the final run, so only CPU time and peak RSS
count. Each value is the median of 15 runs. Both programs ran one after the other in one `hyperfine` call per query.

## Result

| Query | CPU ms `rg` | CPU ms `ng` | CPU ms `ng` before | RSS MiB `rg` | RSS MiB `ng` | RSS MiB `ng` before | same |
| --- | --- | --- | --- | --- | --- | --- | --- |
| rg01 `-F ProviderService` | 85.0 | 31.1 | 49.6 | 30.5 | 26.4 | 46.5 | yes |
| rg02 `-F Effect.runPromiseExit` | 85.1 | 19.8 | 31.2 | 30.4 | 27.1 | 38.7 | yes |
| rg03 `-F Effect.gen` | 92.3 | 38.8 | 54.6 | 30.3 | 27.6 | 42.8 | yes |
| rg04 `import` | 102.6 | 84.9 | 112.4 | 48.8 | 44.8 | 84.3 | yes |
| rg05 `-F 'yield*'` | 105.7 | 53.2 | 85.6 | 48.1 | 43.3 | 70.4 | yes |
| rg06 `-i websocket` | 101.1 | 31.6 | 38.2 | 35.5 | 33.3 | 53.0 | yes |
| rg07 `-S providerservice` | 109.0 | 43.5 | 57.2 | 30.4 | 27.7 | 46.5 | yes |
| rg08 `-w useEffect` | 95.0 | 27.1 | 35.9 | 30.3 | 28.3 | 42.7 | yes |
| rg09 `'useState\|useEffect\|useMemo'` | 107.5 | 64.8 | 77.4 | 30.4 | 27.6 | 53.5 | yes |
| rg10 `-F -e useState -e useEffect -e useMemo -e useCallback -e useRef` | 103.7 | 72.2 | 85.3 | 30.3 | 27.8 | 53.7 | yes |
| rg11 `'TODO\|FIXME\|HACK\|XXX'` | 95.3 | 29.9 | 39.2 | 41.4 | 34.2 | 61.1 | yes |
| rg12 `'\w+Error\('` | 99.7 | 54.7 | 71.1 | 49.0 | 42.4 | 72.2 | yes |
| rg13 `'\b[A-Z][a-z]+Service\b'` | 229.2 | 174.9 | 174.2 | 46.5 | 43.4 | 67.9 | yes |
| rg14 `'^export (async )?function \w+'` | 133.2 | 53.4 | 86.2 | 31.4 | 28.2 | 50.0 | yes |
| rg15 `-i 'error.*timeout'` | 141.2 | 76.1 | 83.7 | 49.2 | 38.5 | 71.0 | yes |
| rg16 `-U 'catch \([^)]*\) \{\s*\}'` | 106.5 | 46.7 | 134.5 | 81.4 | 53.4 | 85.8 | yes |
| rg17 `-U 'import \{[^}]*\n[^}]*\} from "effect"'` | 109.7 | 54.6 | 135.0 | 79.3 | 44.8 | 85.5 | yes |
| rg18 `→` | 87.3 | 16.6 | 21.0 | 30.4 | 20.1 | 27.9 | yes |
| rg19 `'\p{Cyrillic}+'` | 363.6 | 357.0 | 403.2 | 32.4 | 28.9 | 122.7 | yes |
| rg20 `-o 'https?://[^\s"<>)]+'` | 96.5 | 42.4 | 49.4 | 30.3 | 29.0 | 30.8 | yes |
| rg21 `-l Effect.gen` | 90.5 | 44.3 | 63.9 | 30.4 | 27.7 | 47.8 | yes |
| rg22 `-c 'yield\*'` | 98.2 | 46.2 | 66.5 | 30.5 | 27.2 | 55.5 | yes |
| rg23 `--count-matches readonly` | 112.6 | 71.1 | 93.5 | 30.5 | 29.7 | 30.6 | yes |
| rg24 `-t ts Schema.Struct` | 71.8 | 24.6 | 30.2 | 25.7 | 23.1 | 30.1 | yes |
| rg25 `-g '*.tsx' useEffect` | 22.2 | 7.2 | 17.1 | 25.3 | 15.9 | 14.2 | yes |
| rg26 `-g 'apps/server/**' -F Layer.effect` | 30.2 | 11.1 | 38.9 | 25.4 | 18.4 | 28.1 | yes |
| rg27 `-C2 -F 'throw new Error'` | 91.0 | 27.0 | 33.8 | 48.5 | 45.5 | 44.1 | yes |
| rg28 `-F zvec_never_matches_xyzzy` | 85.0 | 10.1 | 11.5 | 30.5 | 17.3 | 14.2 | yes |
| rg29 `'qqq\d{5}zzz'` | 90.6 | 14.8 | 14.8 | 30.6 | 15.6 | 14.8 | yes |
| rg30 `--hidden -F Effect.gen` | 323.3 | 306.8 | 254.1 | 35.5 | 31.4 | 37.7 | yes |
| rg31 `--files` | 24.1 | 2.6 | 18.2 | 25.4 | 10.5 | 14.6 | yes |

Data: `../003-exact-structural-baselines/results/018-before` and `018-after`. The "before" columns are from an earlier run
at a lower load.

Closest rows:

- rg19 `\p{Cyrillic}+` is 2 % below ripgrep in CPU time. The index cannot narrow it: two bytes make no trigram, and all the
  time is the regex engine on 149 MB, the same engine in both programs. Half of these bytes are in pure ASCII files, so one
  bit per file would halve it. Not done: nobody needs it yet.
- rg30 `--hidden` is 5 % below. It walks the tree with the `ignore` crate as ripgrep does, because the index does not
  know `.git/`, which ripgrep searches with this flag.

Wall time from back-to-back runs at a load of 3 to 5, `rg` against `ng`, minimum of 12 runs, at change 9 below:

| Query | `rg` ms | `ng` ms |
| --- | --- | --- |
| rg01 rare literal | 20 | 9 |
| rg04 `import` | 30 | 33 |
| rg05 `yield*` | 22 | 22 |
| rg13 `\b[A-Z][a-z]+Service\b` | 128 | 101 |
| rg14 `^export (async )?function \w+` | 23 | 17 |
| rg19 `\p{Cyrillic}+` | 52 | 49 |
| rg21 `-l Effect.gen` | 21 | 12 |

**rg13 was faster before: 44 ms against 101 ms now.** That is the price of "one long line at a time" below. It shows only
for a slow regex on a minified file with lines of megabytes.

## What each change did

CPU ms / RSS MiB, median of 12 runs, all versions in one interleaved run at a load of 60. A cell is bold where the change
moved it.

| Change | rg01 | rg04 | rg14 | rg16 | rg19 | rg21 | rg26 | rg28 | rg30 | rg31 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ripgrep | 86 / 30 | 110 / 49 | 132 / 31 | 107 / 80 | 366 / 32 | 86 / 30 | 31 / 25 | 86 / 30 | 318 / 35 | 25 / 25 |
| before | 41 / 46 | 110 / 82 | 78 / 49 | 104 / 79 | 393 / 121 | 61 / 48 | 42 / 28 | 14 / 18 | 318 / 37 | 20 / 19 |
| 1. print in order, pieces without whole reads | 38 / **32** | **97 / 60** | 120 / 41 | 101 / 78 | **369 / 42** | **54 / 36** | 43 / 27 | 14 / 19 | 304 / 37 | 21 / 21 |
| 2. tables in place, fewer `stat` calls | 36 / 32 | **90 / 56** | 114 / 38 | **89** / 75 | **354** / 41 | 50 / 34 | **36** / 27 | **12 / 15** | 311 / 37 | **9 / 12** |
| 3. `-U` and `-a` use the trigrams, fewer `stat` threads | 35 / 32 | 85 / 54 | 118 / 41 | **47 / 62** | 361 / 42 | 49 / 35 | 33 / 27 | **10** / 16 | 307 / 37 | 9 / **9** |
| 4. results that wait are bounded, lines are not copied | 34 / 31 | 82 / **44** | 118 / 38 | 45 / 64 | 359 / 41 | 50 / **31** | 34 / 27 | 10 / 15 | 301 / 37 | 9 / 9 |
| 5. one long line at a time, smaller pieces | 36 / 29 | 80 / 42 | 115 / **32** | 47 / 66 | 360 / **30** | 49 / 30 | 33 / 27 | 11 / 13 | 300 / 37 | 9 / 9 |
| 6. a glob over a small skipped directory uses the index | 34 / 29 | 80 / 42 | 113 / 31 | 47 / 68 | 362 / 32 | 49 / 30 | **12 / 19** | 11 / 16 | 301 / 36 | 9 / 9 |
| 7. warm start of the lazy DFA | 33 / 29 | 85 / 44 | **57** / 31 | 44 / 69 | 360 / 30 | 48 / 31 | 12 / 22 | 10 / 16 | 310 / 36 | 9 / 9 |
| 8. the biggest file first | 32 / 29 | 82 / 45 | 56 / 32 | 44 / 66 | 355 / 31 | 47 / 30 | 12 / 23 | 9 / 14 | 309 / 36 | 9 / 9 |
| 9. at most 8 threads, one buffer for long lines | 32 / **26** | 82 / 44 | 56 / **27** | 45 / 60 | 352 / **28** | 48 / **27** | 12 / 20 | 10 / 13 | 307 / **34** | 9 / 9 |
| 10. drop a line buffer that a big file made grow | 32 / 26 | 83 / 43 | 56 / 27 | 46 / **55** | 354 / 28 | 49 / 27 | 13 / 21 | 10 / 15 | 297 / **30** | 8 / 9 |
| 11. `--files` without a second sort | 33 / 26 | 86 / 44 | 57 / 27 | 47 / 48 | 358 / 28 | 48 / 26 | 12 / 22 | 10 / 13 | 310 / 28 | **3** / 9 |

Change 8 moves wall time only: rg19 from 84 to 52 ms and rg14 from 20 to 15 ms at a load of 5.

## Findings behind the changes

1. **The index already knew which files are binary.** The old split path read two static libraries of 12 MB whole to find a
   NUL byte that the build had found. A file is now split only if it is in the state that the index describes and had no NUL
   byte. One `fstat` at the first piece decides that for all pieces. A piece reads only its own part.
2. **A file that is searched needs no `stat`.** Its content does not matter for the decision. That it is still there, and
   still a regular file, shows in the stamp of its directory. So `import` and `--files` check directories only.
3. **Every thread costs 2 MB here.** glibc 2.43 asks for huge pages for the heap of each thread, and a thread that allocates
   a few bytes gets 2 MB. ripgrep pays the same. Without huge pages (`GLIBC_TUNABLES=glibc.malloc.hugetlb=0`) a search
   without a match takes 8 MB in `ng` and 14 MB in ripgrep.
4. **One patch file has ten lines from 0.5 to 2.9 MB.** One such line per thread took more memory than everything else.
   Now one thread at a time holds a long line. The others wait up to 30 ms and then go on without that limit.
5. **The lazy DFA can miss its own prefilter.** It uses the literal prefilter in states that it met first as a start state.
   For `^literal` that depends on the file that is searched first. The same files took 50 ms on one thread in one version
   and 90 ms in the next. One search in 1 KB of `x` at the start of each thread makes it the fast way every time.

### Order and memory

Largest-first scheduling fights printing in path order: the big results come first and wait longest. Threads now take files
in path order. Results that come too early may hold 1 MiB together; a thread with more waits for its turn. It cannot block
the others, because the next result always belongs to a thread that is working. One thread starts with the biggest files
instead, and stops that after 1 MiB of results. When the reader closes the pipe, no new file is started.

## Index build

Median of 3 runs of `ng index --only text` on t3code, three times, both versions in turn:

| | CPU ms | RSS MiB |
| --- | --- | --- |
| before | 1276 to 1320 | 175 to 181 |
| after | 1013 to 1054 | 114 to 119 |

- Files are read in chunks of 256 KiB, up to the first NUL byte. One 18 MB file took its size twice before, as it is and folded.
- The lists of the threads are sorted and joined while they are written. Joining took 170 to 240 ms, now 30 ms.
- Text without the two signs that fold to ASCII letters is folded at the speed of a copy.

The trigram postings are byte for byte the ones of the old build (190,429 trigrams). What is left is the hash map of each
thread: 630,000 short lists on 9 threads, an estimated 60 MB.

## Scale

Twelve copies of the `.ts`, `.tsx` and `.md` files of t3code: 357,000 files, 105,000 of them outside of hidden
directories. CPU ms /
RSS MiB:

| Query | `rg` | before | after |
| --- | --- | --- | --- |
| literal without a match, whole tree | 778 / 24 | 130 / 42 | 105 / 34 |
| literal without a match, one package | 14 / 25 | 124 / 42 | 8 / 19 |
| `-F Effect.gen`, one package | 16 / 25 | 129 / 45 | 14 / 21 |
| `import`, one copy | 79 / 24 | 198 / 45 | 75 / 24 |
| `--files` | 190 / 26 | 204 / 54 | 22 / 36 |
| `ng index --only text` | | 13,200 / 617 | 10,200 / 355 |

Findings of 014:

- **26**, metadata work: the tables have no allocation per path, and a search in a directory checks only that directory and
  the rules on the way to it. Left: the table is read whole, so a search of this whole tree takes more memory than
  ripgrep, 34 against 24 MiB. Blocks with a checksum each would fix that.
- **27**, postings: left as it was. A list is decoded whole, 4 MB for a million files.
- **28**, split search: fixed.

## Other changes in behaviour

- `-g 'apps/**'` no longer walks the whole tree because of a `node_modules` below: the skipped directories that the glob
  brings back are walked on their own, up to 1000 entries.
- A named file of 256 MiB or more with a NUL byte is now read whole, so the binary message is the one of ripgrep. Without a
  NUL byte it is streamed.
- `ng` starts at most 8 threads, not 12.
- The index has a new format. An old one counts as missing, and the next query builds a new one.

## Rejected

- One clone of the regex per thread: no difference, 111 against 109 ms on rg14.
- Own tables for hidden and ignored files: 29 of 10,444 rows on t3code.
- Waiting for a long line without a limit: rg13 took as long as ripgrep.
- `array_windows` for the trigrams: no difference.
- Another allocator: it would save the 2 MB per thread, but it is a new dependency.
- `--hidden` from the index: it needs a walk of `.git/` and rules that say whether that is ignored.

## Checks

- `mise run check`, with new tests for the order of the output, a closed pipe, a big file that changed after the index,
  lines of megabytes, trigrams between two chunks, the check of one directory, and a named file of 257 MiB.
- `../015-exact-path-fixes/fuzz.py`: 7,200 comparisons with ripgrep on the final binary, 3,000 from the index, 0 differences.

`measure.py` compares binaries in one interleaved run.
