# 027 — `--hidden` from the index

`ng grep --hidden` and `ng ast --hidden` now take their files from an index. On t3code `ng grep --hidden` uses 34 % of
ripgrep's CPU time over the 31 queries of 003, less on each of them, with the same output. A search without `--hidden`
does not open the new index and costs what it did.

## Design

Next to the index `*.idx` is a second one, `*.hidden`, in the same format: the file tables and the trigrams of every
directory that the default filters skip only for its name, `.git/` included. It was there for `ng search --hidden`, but
had no trigrams and left `.git/` out. A query with `--hidden` asks both and joins the two lists.

| Question | Choice | Why |
| --- | --- | --- |
| One index with a flag, or two | two | every query reads the tables whole. With one, 32,000 hidden rows would come with the 10,400 of the default scope on each query |
| When it is built | on the first `--hidden`, and with every build after that | who never passes `--hidden` pays nothing, who does it once does it again |
| `.git/` | indexed like any directory | reading stops at the first NUL byte, at byte 5 of a pack. Files over 256 MiB, here two packs, are not read for the index and are opened on each query, which stops at the same byte |
| `--no-ignore`, `-u`, `-uu`, `-uuu` | walk | see below |

A hidden file in a visible directory, such as `.env`, was in the first index before, with a flag.

## Why the result is exact

1. **Same tree.** Both indexes come from ripgrep's own walker, so `.git/` is in unless a rule or a glob excludes it.
   The listing had a filter that left `.git` out. It is gone, which also fixes the default scope: with the rule `!.*`
   ripgrep searches `.git`, and the index did not.
2. **Same freshness rules.** The second index has its own stamps, rule files and build time, and goes through the same
   check as the first, with every rule of 015. If either one is in doubt, the query walks.
3. **Rules above a hidden directory.** Only the first index knows `apps/.gitignore` when the second holds `apps/.x`. So
   the first is always checked too, and a second one that is older than the first does not count.
4. **New hidden directories.** One that is in neither index shows as a change of the directory above it. It is walked on
   its own. Above 1000 entries the whole query walks, and a build starts that finds the new directory.
5. **Old files.** The format has a new version: a table of the old kind has no trigrams, and would hide every match.

## Evidence

| Check | Size | Differences |
| --- | --- | --- |
| `tests/oracle.rs`: the 340 argument lists of the default scope with `--hidden`, and 24 more for paths, globs and types in hidden directories. The test fails when the index does not answer | 364 lists | 0 |
| `tests/oracle.rs`: the same with the working directory in `.secret/` and `.git/info/`, and the lists that walk or are refused | 151 lists | 0 |
| `tests/oracle.rs`: the 35 edits of 015 and 15 new ones inside hidden directories, compared with and without `--hidden` after each, on a fresh index; those that keep the index valid also one after the other on one index | 50 edits | 0 |
| `fuzz.py` of 015 with `hidden`: rules and edits reach into `.git`, three of four lists have `--hidden` | 48,000 comparisons, 7,151 answered with `--hidden` from the index | 0 |
| `fuzz.py` as it was, default scope | 3,600 comparisons | 0 |
| `tests/ast.rs`: every query with `--hidden`, with and without the index | all | 0 |
| The 62 `rg` queries on t3code, against ripgrep and against `main` | 124 comparisons | 0 |

Seeds of `hidden`: 10000 to 40000 (100 rounds), 110000 to 140000 (60), 210000 to 240000 (40). Seed 160000 (60) without it.
Seed 150032 without `hidden` finds a difference that `main` has too, see the end.

## Numbers on t3code

9 cores, load 5 to 13 from other work, medians of 10 runs. Left: ripgrep 16.0.0 and `ng` back to back. Right: `main`
(1946a49) and `ng` back to back, in a second run. Judge by CPU time. RSS differs by up to 10 MiB between runs of one
binary, because the kernel does not always have huge pages to give (018, finding 3).

| Sum of 31 queries | CPU ms | wall ms |
| --- | --- | --- |
| default scope: `rg` → `ng` | 3982 → 1975 | 1230 → 865 |
| default scope: `main` → `ng` | 2326 → 2011 | 970 → 887 |
| `--hidden`: `rg` → `ng` | 14585 → 4946 | 4469 → 2076 |
| `--hidden`: `main` → `ng` | 14229 → 4822 | 4861 → 2093 |

rgh16 and rgh17 are 3649 ms of ripgrep's CPU time. Without these two it is 10936 → 4701.

rg30 was there before and is equal to rgh03. rgh30 is modelled on Claude Code's Grep tool: `--hidden`, six globs like
`-g '!.git'`, and `--max-columns 500`.

### Default scope

| Query | CPU ms `rg` | `ng` | RSS MiB `rg` | `ng` | wall ms `rg` | `ng` | CPU ms `main` | now | RSS MiB `main` | now | wall ms `main` | now |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| rg01 | 100.6 | 40.1 | 30.3 | 21.1 | 25.8 | 13.4 | 37.7 | 37.0 | 26.5 | 27.1 | 14.1 | 13.8 |
| rg02 | 97.5 | 35.6 | 29.9 | 19.6 | 23.9 | 22.0 | 27.7 | 24.8 | 18.8 | 24.6 | 15.4 | 12.9 |
| rg03 | 105.9 | 42.4 | 29.2 | 26.6 | 31.8 | 19.0 | 44.5 | 43.2 | 17.6 | 29.3 | 21.7 | 20.8 |
| rg04 | 125.4 | 101.5 | 47.7 | 33.9 | 55.0 | 54.7 | 98.4 | 94.7 | 37.3 | 35.0 | 59.1 | 57.0 |
| rg05 | 108.8 | 61.0 | 48.1 | 30.7 | 27.9 | 34.0 | 73.0 | 67.7 | 31.9 | 30.3 | 38.7 | 31.4 |
| rg06 | 109.2 | 38.0 | 26.9 | 24.9 | 29.2 | 18.2 | 50.4 | 37.6 | 28.3 | 30.3 | 21.1 | 17.3 |
| rg07 | 121.9 | 47.8 | 29.8 | 23.6 | 32.7 | 17.9 | 54.1 | 56.2 | 20.3 | 26.9 | 22.3 | 18.9 |
| rg08 | 103.8 | 31.2 | 22.2 | 28.3 | 29.5 | 12.9 | 35.9 | 32.4 | 23.0 | 28.2 | 20.1 | 16.1 |
| rg09 | 131.8 | 79.4 | 18.0 | 20.7 | 41.7 | 33.2 | 83.4 | 87.3 | 24.4 | 24.4 | 35.6 | 30.3 |
| rg10 | 110.2 | 75.1 | 29.6 | 25.9 | 30.3 | 28.0 | 103.7 | 78.6 | 19.9 | 26.1 | 44.8 | 32.9 |
| rg11 | 123.1 | 41.2 | 41.0 | 28.1 | 27.6 | 17.5 | 39.4 | 41.5 | 26.7 | 30.8 | 17.8 | 16.3 |
| rg12 | 118.5 | 77.8 | 43.9 | 32.0 | 35.7 | 42.0 | 58.4 | 60.4 | 33.3 | 32.0 | 27.5 | 30.8 |
| rg13 | 229.9 | 169.9 | 42.2 | 40.9 | 146.5 | 91.3 | 193.8 | 172.3 | 37.8 | 39.4 | 88.2 | 88.6 |
| rg14 | 146.1 | 65.2 | 26.8 | 24.3 | 43.1 | 31.7 | 65.6 | 64.0 | 26.0 | 21.8 | 29.0 | 30.3 |
| rg15 | 160.3 | 86.0 | 47.1 | 29.0 | 60.7 | 55.3 | 79.0 | 81.8 | 28.9 | 33.6 | 46.6 | 48.4 |
| rg16 | 134.9 | 44.3 | 79.7 | 38.2 | 34.2 | 24.8 | 57.5 | 45.8 | 50.0 | 33.7 | 25.6 | 27.7 |
| rg17 | 138.4 | 44.7 | 79.5 | 22.7 | 50.9 | 15.5 | 66.8 | 49.6 | 45.0 | 13.7 | 22.1 | 20.7 |
| rg18 | 104.7 | 20.9 | 27.1 | 19.3 | 27.4 | 8.1 | 21.9 | 23.3 | 21.3 | 17.6 | 8.9 | 10.2 |
| rg19 | 384.9 | 359.3 | 31.9 | 25.8 | 68.9 | 72.4 | 368.8 | 370.6 | 26.2 | 24.0 | 79.7 | 77.1 |
| rg20 | 105.5 | 45.8 | 29.0 | 27.4 | 31.5 | 21.7 | 52.7 | 47.3 | 22.7 | 25.7 | 26.6 | 22.8 |
| rg21 | 97.9 | 66.5 | 30.4 | 22.7 | 29.1 | 27.2 | 52.3 | 58.6 | 25.2 | 16.7 | 25.4 | 26.1 |
| rg22 | 109.4 | 52.8 | 30.7 | 22.1 | 31.9 | 24.4 | 52.3 | 51.1 | 25.3 | 25.3 | 22.3 | 23.2 |
| rg23 | 134.7 | 74.7 | 29.6 | 27.4 | 49.9 | 36.4 | 79.4 | 74.5 | 27.3 | 23.9 | 40.1 | 38.5 |
| rg24 | 78.2 | 30.2 | 24.2 | 11.7 | 20.5 | 13.1 | 34.3 | 30.0 | 10.6 | 20.8 | 15.9 | 15.0 |
| rg25 | 27.3 | 9.4 | 22.0 | 20.3 | 12.8 | 7.3 | 10.0 | 12.3 | 21.5 | 17.8 | 7.7 | 8.6 |
| rg26 | 37.2 | 14.9 | 16.0 | 20.1 | 18.7 | 10.0 | 15.7 | 14.9 | 17.7 | 19.9 | 11.6 | 10.3 |
| rg27 | 109.7 | 32.6 | 46.4 | 43.9 | 31.1 | 18.8 | 47.1 | 36.8 | 36.4 | 43.6 | 34.7 | 23.3 |
| rg28 | 105.1 | 12.7 | 16.8 | 15.6 | 34.2 | 6.0 | 13.2 | 13.8 | 13.4 | 8.5 | 7.4 | 7.5 |
| rg29 | 100.1 | 16.2 | 28.3 | 9.9 | 26.6 | 7.9 | 17.8 | 17.9 | 19.6 | 15.6 | 8.9 | 8.8 |
| rg30 | 392.2 | 153.9 | 34.4 | 30.8 | 107.7 | 76.7 | 385.6 | 180.2 | 30.0 | 29.8 | 126.1 | 96.1 |
| rg31 | 29.0 | 3.7 | 23.4 | 8.4 | 13.0 | 3.8 | 5.3 | 5.1 | 8.8 | 8.4 | 5.4 | 5.2 |

### `--hidden`

| Query | CPU ms `rg` | `ng` | RSS MiB `rg` | `ng` | wall ms `rg` | `ng` | CPU ms `main` | now | RSS MiB `main` | now | wall ms `main` | now |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| rgh01 | 347.6 | 100.4 | 34.9 | 29.3 | 63.0 | 40.0 | 343.6 | 95.5 | 28.6 | 31.3 | 70.2 | 38.8 |
| rgh02 | 353.1 | 90.0 | 33.6 | 28.1 | 66.7 | 45.6 | 356.9 | 79.5 | 29.4 | 30.4 | 67.2 | 48.8 |
| rgh03 | 376.4 | 175.8 | 34.9 | 27.6 | 127.2 | 83.4 | 376.9 | 164.9 | 32.8 | 31.0 | 120.1 | 83.8 |
| rgh04 | 410.7 | 275.8 | 58.2 | 44.3 | 218.5 | 155.9 | 407.6 | 282.5 | 51.5 | 43.3 | 230.2 | 166.5 |
| rgh05 | 419.8 | 205.1 | 56.3 | 40.5 | 140.6 | 120.2 | 398.5 | 210.0 | 51.2 | 39.4 | 152.7 | 122.2 |
| rgh06 | 370.9 | 85.6 | 40.1 | 32.9 | 67.6 | 35.6 | 348.0 | 91.4 | 38.7 | 33.6 | 62.7 | 36.8 |
| rgh07 | 393.2 | 113.0 | 34.9 | 29.7 | 62.4 | 40.6 | 357.2 | 110.3 | 30.7 | 31.3 | 68.4 | 40.2 |
| rgh08 | 359.0 | 91.2 | 36.4 | 30.8 | 59.6 | 43.7 | 339.9 | 83.2 | 29.5 | 28.6 | 66.8 | 35.8 |
| rgh09 | 386.2 | 158.1 | 35.1 | 29.4 | 68.9 | 55.8 | 401.6 | 153.7 | 33.3 | 32.6 | 71.7 | 55.2 |
| rgh10 | 377.3 | 167.7 | 38.1 | 31.0 | 63.9 | 67.1 | 352.4 | 170.7 | 33.4 | 32.3 | 66.0 | 62.4 |
| rgh11 | 379.6 | 85.0 | 49.0 | 31.0 | 62.3 | 36.4 | 336.2 | 81.9 | 45.9 | 35.8 | 68.3 | 40.3 |
| rgh12 | 359.1 | 150.9 | 53.0 | 39.7 | 79.2 | 66.6 | 342.8 | 139.3 | 49.4 | 36.2 | 89.3 | 71.2 |
| rgh13 | 682.4 | 485.0 | 54.1 | 53.6 | 202.5 | 218.3 | 638.3 | 463.4 | 48.2 | 54.6 | 196.8 | 212.9 |
| rgh14 | 451.4 | 141.3 | 33.6 | 32.0 | 91.0 | 64.2 | 410.5 | 139.2 | 31.2 | 29.3 | 89.9 | 65.8 |
| rgh15 | 431.1 | 172.7 | 57.4 | 34.6 | 68.7 | 88.1 | 417.2 | 168.5 | 50.7 | 31.2 | 74.8 | 91.9 |
| rgh16 | 1798.5 | 85.8 | 1794.3 | 41.9 | 993.8 | 38.3 | 1722.2 | 101.5 | 1077.2 | 41.2 | 869.1 | 42.7 |
| rgh17 | 1850.1 | 159.6 | 1799.2 | 22.3 | 973.1 | 60.0 | 2145.3 | 162.6 | 1088.8 | 32.0 | 1335.9 | 71.3 |
| rgh18 | 336.0 | 79.6 | 39.9 | 29.5 | 62.0 | 36.5 | 351.1 | 74.2 | 32.8 | 33.8 | 79.6 | 36.3 |
| rgh19 | 946.7 | 848.3 | 42.3 | 38.6 | 134.9 | 189.2 | 894.3 | 851.2 | 35.1 | 40.4 | 148.7 | 204.2 |
| rgh20 | 384.4 | 174.1 | 34.3 | 33.6 | 81.3 | 74.1 | 374.2 | 149.2 | 29.4 | 34.8 | 90.5 | 64.4 |
| rgh21 | 383.1 | 192.5 | 33.1 | 31.8 | 113.9 | 85.3 | 356.1 | 184.8 | 30.4 | 32.0 | 122.5 | 79.7 |
| rgh22 | 433.2 | 222.6 | 35.3 | 32.0 | 140.6 | 93.9 | 407.7 | 215.3 | 30.1 | 32.5 | 158.3 | 101.9 |
| rgh23 | 378.3 | 182.7 | 30.9 | 33.3 | 89.3 | 77.7 | 350.5 | 162.9 | 32.8 | 35.1 | 89.8 | 74.3 |
| rgh24 | 267.9 | 79.9 | 29.4 | 28.5 | 55.2 | 40.5 | 256.8 | 81.7 | 29.4 | 29.6 | 56.7 | 39.4 |
| rgh25 | 75.1 | 24.5 | 24.7 | 17.9 | 22.6 | 17.4 | 75.4 | 23.3 | 23.7 | 23.8 | 22.9 | 18.1 |
| rgh26 | 82.0 | 28.7 | 24.6 | 18.7 | 23.6 | 24.9 | 84.9 | 27.0 | 24.8 | 24.2 | 23.1 | 19.8 |
| rgh27 | 355.4 | 85.6 | 53.1 | 45.5 | 69.9 | 41.4 | 331.4 | 83.8 | 53.7 | 52.2 | 64.6 | 38.7 |
| rgh28 | 345.8 | 52.4 | 28.3 | 24.9 | 64.1 | 22.0 | 324.9 | 50.9 | 30.4 | 29.9 | 51.2 | 20.1 |
| rgh29 | 379.7 | 57.9 | 33.1 | 28.7 | 67.4 | 23.3 | 323.7 | 53.8 | 30.6 | 29.8 | 64.9 | 20.9 |
| rgh30 | 342.1 | 154.9 | 33.4 | 30.7 | 105.9 | 72.6 | 308.7 | 146.3 | 34.6 | 31.8 | 93.8 | 71.1 |
| rgh31 | 129.2 | 19.5 | 23.0 | 21.4 | 29.7 | 16.9 | 94.0 | 19.8 | 22.2 | 21.5 | 94.2 | 17.2 |

### Build

Both versions in turn: median of 32 runs for the first row, of 9 for the second.

| | `main` | now |
| --- | --- | --- |
| `ng index --only text`: wall, CPU, RSS | 270 ms, 877 ms, 115 MiB | 271 ms, 881 ms, 114 MiB |
| with `--hidden` | 362 ms, 1139 ms, 114 MiB | 737 ms, 2302 ms, 194 MiB |
| `*.idx` | 20.2 MB | 20.2 MB |
| `*.hidden` | 3.4 MB | 36.6 MB |

The 7,475 files of `.git` are 1.9 GB, and the build reads 256 KiB of each at most before it meets a NUL byte. The first version took
1.6 s of wall time, because the threads shared the files by size and the packs filled most of the shares. A file now
counts as 4 MiB at most.

`ng search --hidden 'session store'` gives the same result: 28.1 → 24.9 ms, 65 → 62 ms of CPU, 36.7 → 40.2 MiB.

## Found on the way

1. **`-U` read every binary file whole.** The searcher loads a file before it looks at the first 64 KiB for a NUL byte.
   With `--hidden` ripgrep reads all of `.git` for that: 1.8 GB of memory and 1 s. `ng` now hands over the first 8 KiB
   when a NUL byte is in them. The search ends there in the same way. This holds for the walk and the default scope too
   (rg16, rg17).
2. **A few changed directories cost 9 threads.** Listing them again took 7 ms and 13 MiB. After any git command `.git` is
   one of them, so for `--hidden` that is the normal case. Now it is one thread for each 16 directories: 2.5 ms.
3. **Threads shared the caches of one regex.** rg13 used 30 ms more CPU than `main` with this change, and nothing more
   with a `-n` that has no effect. The first thread of the pool in `regex-automata` writes to it on every search, so what
   is next to it in memory can be slow for all. 018 tried one clone per thread on rg14 and saw nothing. With a clone
   rg13 is back (130 against 136 ms of user time) and `yield*` is cheaper (25 against 30 ms). False sharing is the
   explanation that fits; it was not measured directly.

## `--sort modified`, `accessed`, `created`

As in ripgrep, the time of each file is read at the search, and a file without one comes last. With the index only the
candidates are read. The stamps of the index are not used: a candidate is searched without a look at its state, so its
stamp can be old. Files with the same time are in the order of their path; ripgrep leaves them in the order of the
directory, which is not defined. Without the index the order is ripgrep's here too.

## What still walks

- `--no-ignore`, `-u`, `-uu`, `-uuu`, `--no-ignore-vcs`, `--no-ignore-parent`. The index only knows the name of an
  ignored directory. To answer these it would have to hold `node_modules`.
- A path in a hidden directory without `--hidden`, as in `ng grep needle .github`.
- As before: `-L`, `-d`, `--max-filesize`, files as arguments, and what 015 lists.

## What does not hold

- Wall time is above ripgrep's on rgh13, rgh15 and rgh19, by 1.08 to 1.40, with less CPU time. `.repos` has lines of 1.8 and
  5.1 MB, and `ng` holds one long line at a time to save memory (018). rgh10 and rgh26 are equal within noise.
- `main` was faster than now on rgh19 (149 against 204 ms of wall time): its walk does not wait for long lines.
- A build takes 2.3 s of CPU instead of 0.9 s once `--hidden` was used in a repository, also when a search without it
  starts the build.
- When git writes to `.git` while the index is built, the directory stays in doubt, and `--hidden` walks until the next
  build.
- Not from this change: `-a -uuu` should end as `-uuu`, because ripgrep takes the last one. `ng` searches as text.

## Files

`../003-exact-structural-baselines/queries.tsv` has the new queries `rgh01` to `rgh31`. The raw numbers are in `results/027-vs-rg`
and `results/027-vs-main` there.
