# 029: what semantic search costs, and zvec-grep on semble's benchmark

Binary: `ng` of `main` at `875a0ce` (recipe 024). `main` has moved since: 027 added an index of hidden directories, which is not in these numbers. Against semble 0.9.1 and zvec-grep 0.3.1 with its local default
model (`potion-code-16m-v2`), on three large repositories. 2026-12-15, aarch64 Linux VM, 9 cores, 12 GB, no GPU.

**The tool divided by `ng`, t3code / juju / galaxy** (medians):

| | semble, default | semble, all content | zvec-grep 0.3.1 |
| --- | ---: | ---: | ---: |
| cold build, wall | 4.4x / 5.1x / 4.0x | 4.2x / 4.7x / 4.6x | 45x / 46x / 52x |
| cold build, CPU | 1.3x / 1.6x / 1.4x | 1.4x / 1.5x / 1.7x | 15x / 15x / 18x |
| cold build, peak RSS | 7.8x / 8.8x / 4.6x | 8.0x / 9.1x / 5.6x | 6.3x / 8.8x / 6.8x |
| index on disk | 7.4x / 8.0x / 5.0x | 7.5x / 8.3x / 6.3x | 15x / 15x / 14x |
| warm query, one process each, wall | 168x / 147x / 122x | 168x / 152x / 130x | 70x / 77x / 71x |
| warm query, p95 | 105x / 105x / 82x | 104x / 107x / 92x | 43x / 54x / 49x |
| warm query, CPU | 132x / 128x / 121x | 133x / 131x / 125x | 37x / 38x / 38x |
| warm query, peak RSS | 32x / 20x / 16x | 32x / 21x / 19x | 22x / 18x / 21x |
| resident mode against one `ng` process, wall | 0.9x / 0.7x / 0.4x | 1.0x / 0.7x / 0.5x | 2.3x / 2.1x / 3.1x |
| resident mode against one `ng` process, CPU | 11x / 7.0x / 3.2x | 11x / 7.3x / 3.9x | 1.1x / 1.3x / 4.2x |
| first query that shows an edit, wall | 190x / 164x / 149x | 182x / 159x / 182x | 479x / 455x / 555x |
| the same edit, CPU | 128x / 141x / 138x | 123x / 138x / 158x | 405x / 429x / 473x |

1. **As a command, `ng` answers in about 10 ms, zvec-grep in 0.73 to 0.83 s, semble in 1.3 to 2.0 s.** No run-to-run noise comes near these factors.
2. **A resident semble is as fast as `ng` or up to 2.5x faster**: 4.7 to 12.2 ms against 10.9 to 11.9 ms. It keeps 430 to 770 MB for that and does not look at the disk before it answers. zvec-grep's daemon
   takes 23 to 36 ms and keeps 0.7 to 1.1 GB, 2.3 to 3.1 GB after ten edits. `ng` keeps nothing.
3. **After an edit `ng` shows the new text in 16 to 25 ms, semble in 2.4 to 4.8 s, zvec-grep in 7.6 to 12.1 s.** zvec-grep's default is to answer at once from the old index.
4. **On semble's benchmark zvec-grep 0.3.1 has NDCG@10 .7922**, semble .8556, `ng` .8856. `ng` minus zvec-grep: +.093 [+.072, +.116]. The .670 in semble's README is of version 0.2.1.

## Part 1: cost

### Method

- **Same files.** t3code is the clone without `.repos/`, juju and galaxy are the pinned checkouts of 021 and 025. ng and semble search one copy, zvec-grep another, because it writes into the tree. Each tool still applies its own
  file filter, see "files indexed".
- **Cold build**: no index, all source files in the page cache. 3 runs per tool, in turns. `ng index`; `zg --index .`; semble has no command that only builds, so its number is the first `semble search`, one query included.
  Peak RSS from `/usr/bin/time -v`; the sum over all processes was sampled as well and is the same.
- **Warm query**: one process per query, 30 queries (five of each class of the repository's query set, seed 29), 5 rounds, the tools in random order for each query. 10 results from every tool, each in its own default output format.
  Wall time, CPU time (user + system, children included) and RSS from `wait4`. Median, 95th percentile in brackets.
- **Resident mode**: the same 150 queries. semble: `SembleIndex.from_path`, then `search` in one Python process. zvec-grep: its CLI against its daemon, default flags, CPU of both. Each tool runs its 30 queries in a row, then the next one.
- **Edit**: 10 times, one text appended to a 15 KB source file, then a query with its words. 5 times a comment, 5 times a function. "Shows the edit" means that the new line, with a fresh number in it, is printed. Median, minimum and maximum.
- Results of `galaxy` and `juju` were timed and thrown away: nobody read them.

### t3code

| | `ng search` | semble, default | semble, all content | zvec-grep 0.3.1 |
| --- | ---: | ---: | ---: | ---: |
| files indexed | 10,083 | 9,196 | 9,518 | 9,778 |
| **cold build**, wall | 3.15 s (3.11 s to 3.60 s) | 13.8 s (13.7 s to 14.5 s) | 13.1 s (12.2 s to 13.6 s) | 141.8 s (135.4 s to 142.7 s) |
| cold build, CPU | 21.6 s (21.5 s to 25.8 s) | 29.0 s (28.5 s to 30.1 s) | 29.2 s (27.5 s to 29.5 s) | 332.8 s (320.6 s to 341.0 s) |
| cold build, peak RSS | 333 MB (329 MB to 335 MB) | 2,597 MB (2,589 MB to 2,609 MB) | 2,658 MB (2,657 MB to 2,666 MB) | 2,082 MB (2,031 MB to 2,101 MB) |
| index on disk | 72 MB | 535 MB | 546 MB | 1,053 MB |
| **warm query, one process each**, wall | 11.9 ms (21.9 ms) | 1.99 s (2.29 s) | 2.00 s (2.27 s) | 834 ms (930 ms) |
| the same, medians of the 5 rounds | 10.7 ms to 15.7 ms | 1.97 s to 2.07 s | 1.97 s to 2.04 s | 821 ms to 869 ms |
| the same, CPU | 25.3 ms (35.6 ms) | 3.36 s (3.61 s) | 3.37 s (3.62 s) | 926 ms (1.03 s) |
| the same, peak RSS | 29 MB (34 MB) | 926 MB (927 MB) | 944 MB (945 MB) | 642 MB (669 MB) |
| **resident mode**, wall | none; one process each: 11.9 ms (30.6 ms) | 10.9 ms (104 ms) | 12.2 ms (114 ms) | 27.0 ms (48.9 ms) |
| the same, CPU, mean | one process each: 30.8 ms | 344 ms | 353 ms | 32.7 ms |
| memory between queries: RSS (of it anonymous) | 0 | 757 MB (733 MB) | 766 MB (742 MB) | 813 MB (462 MB) |
| **first query after an edit**, wall | 25.3 ms (16.3 ms to 351 ms) | 4.82 s (4.40 s to 5.24 s) | 4.60 s (4.36 s to 5.50 s) | 12.1 s (11.7 s to 14.9 s) with `--refresh wait` |
| the same, CPU | 48.5 ms (30.9 ms to 426 ms) | 6.19 s (5.79 s to 6.62 s) | 5.98 s (5.74 s to 6.68 s) | 19.6 s (18.3 s to 22.4 s) |
| shows the edit: comment, function | 5 of 5, 5 of 5 | 5 of 5, 5 of 5 | 5 of 5, 5 of 5 | 0 of 5, 5 of 5 |

- zvec-grep without a flag, one process: 899 ms (833 ms to 1.48 s), shows the edit 0 of 10.
- zvec-grep's daemon without a flag: 28.1 ms (25.5 ms to 30.2 ms), shows the edit 0 of 5; it does after 10.9 s (10.4 to 11.2) and 18.1 s of CPU time. With `--refresh wait`: 11.3 s (11.1 s to 11.6 s), shows it 5 of 5.
- zvec-grep's daemon: 52 MB before the first query, 813 MB after 150 queries, 3,063 MB (2,813 MB anonymous) after 10 refreshes; 7.0 ms of CPU time per second when idle.
- Second query after the edit: `ng` 15.4 ms (14.4 ms to 19.1 ms), semble 1.76 s (1.64 s to 1.94 s), all content 1.93 s (1.71 s to 2.09 s). `ng` rebuilt its index: False.
- `ng index --only semantic`: 2.92 s (2.87 s to 3.52 s), CPU 20.7 s, 52 MB of the index (20 MB are the text index). `ng search` with no index at all: 2.50 s (2.40 s to 2.59 s).
- Memory of all processes of a build together: ng 332 MB, semble 2,595 MB, semble-all 2,637 MB, zvec 2,080 MB. Model of zvec-grep: `local/potion-code-16m-v2`.
- Load average at the start and the end: build 2.3 to 5.9; query 1.5 to 2.1; resident 3.8 to 2.4; edit 2.6 to 1.8. Edited file: `apps/server/src/environment/ServerEnvironment.ts`, 15,159 bytes.

### juju

| | `ng search` | semble, default | semble, all content | zvec-grep 0.3.1 |
| --- | ---: | ---: | ---: | ---: |
| files indexed | 9,595 | 7,927 | 8,953 | 9,391 |
| **cold build**, wall | 1.88 s (1.83 s to 1.93 s) | 9.61 s (9.35 s to 10.1 s) | 8.88 s (8.74 s to 8.93 s) | 85.4 s (85.0 s to 88.6 s) |
| cold build, CPU | 12.9 s (12.7 s to 13.5 s) | 20.8 s (20.4 s to 21.7 s) | 19.9 s (19.4 s to 20.3 s) | 192.6 s (187.3 s to 197.5 s) |
| cold build, peak RSS | 207 MB (204 MB to 208 MB) | 1,819 MB (1,818 MB to 1,822 MB) | 1,881 MB (1,880 MB to 1,882 MB) | 1,822 MB (1,820 MB to 1,828 MB) |
| index on disk | 45 MB | 361 MB | 373 MB | 669 MB |
| **warm query, one process each**, wall | 9.5 ms (14.7 ms) | 1.40 s (1.54 s) | 1.44 s (1.58 s) | 732 ms (800 ms) |
| the same, medians of the 5 rounds | 9.4 ms to 9.8 ms | 1.39 s to 1.41 s | 1.42 s to 1.46 s | 729 ms to 736 ms |
| the same, CPU | 21.5 ms (27.2 ms) | 2.76 s (2.87 s) | 2.81 s (2.95 s) | 822 ms (897 ms) |
| the same, peak RSS | 32 MB (36 MB) | 651 MB (652 MB) | 671 MB (671 MB) | 590 MB (610 MB) |
| **resident mode**, wall | none; one process each: 10.9 ms (22.5 ms) | 7.5 ms (83.7 ms) | 7.9 ms (80.2 ms) | 23.1 ms (82.7 ms) |
| the same, CPU, mean | one process each: 27.8 ms | 195 ms | 201 ms | 37.4 ms |
| memory between queries: RSS (of it anonymous) | 0 | 587 MB (556 MB) | 583 MB (552 MB) | 710 MB (408 MB) |
| **first query after an edit**, wall | 20.6 ms (15.2 ms to 34.1 ms) | 3.37 s (2.83 s to 3.83 s) | 3.27 s (3.01 s to 3.98 s) | 9.35 s (8.86 s to 11.3 s) with `--refresh wait` |
| the same, CPU | 33.6 ms (26.9 ms to 49.1 ms) | 4.72 s (4.23 s to 5.16 s) | 4.62 s (4.30 s to 5.19 s) | 14.4 s (13.7 s to 17.5 s) |
| shows the edit: comment, function | 5 of 5, 5 of 5 | 5 of 5, 5 of 5 | 5 of 5, 5 of 5 | 0 of 5, 5 of 5 |

- zvec-grep without a flag, one process: 779 ms (742 ms to 919 ms), shows the edit 0 of 10.
- zvec-grep's daemon without a flag: 26.8 ms (25.4 ms to 28.3 ms), shows the edit 0 of 5; it does after 8.1 s (7.8 to 8.6) and 12.8 s of CPU time. With `--refresh wait`: 7.94 s (7.71 s to 8.26 s), shows it 5 of 5.
- zvec-grep's daemon: 54 MB before the first query, 710 MB after 150 queries, 2,325 MB (2,153 MB anonymous) after 10 refreshes; 6.7 ms of CPU time per second when idle.
- Second query after the edit: `ng` 14.7 ms (13.2 ms to 17.6 ms), semble 1.35 s (1.27 s to 2.12 s), all content 1.43 s (1.33 s to 2.08 s). `ng` rebuilt its index: False.
- `ng index --only semantic`: 1.80 s (1.63 s to 1.89 s), CPU 13.1 s, 32 MB of the index (13 MB are the text index). `ng search` with no index at all: 1.50 s (1.39 s to 1.53 s).
- Memory of all processes of a build together: ng 203 MB, semble 1,790 MB, semble-all 1,874 MB, zvec 1,821 MB. Model of zvec-grep: `local/potion-code-16m-v2`.
- Load average at the start and the end: build 5.9 to 4.5; query 2.1 to 1.5; resident 2.4 to 0.8; edit 1.8 to 1.5. Edited file: `cmd/juju/commands/upgradecontroller.go`, 15,336 bytes.

### galaxy

| | `ng search` | semble, default | semble, all content | zvec-grep 0.3.1 |
| --- | ---: | ---: | ---: | ---: |
| files indexed | 8,964 | 5,671 | 7,627 | 8,157 |
| **cold build**, wall | 1.38 s (1.37 s to 1.42 s) | 5.50 s (5.48 s to 5.78 s) | 6.38 s (6.27 s to 6.90 s) | 71.6 s (70.1 s to 73.6 s) |
| cold build, CPU | 8.88 s (8.75 s to 9.02 s) | 12.8 s (12.8 s to 13.2 s) | 14.9 s (14.8 s to 15.6 s) | 158.0 s (157.2 s to 163.2 s) |
| cold build, peak RSS | 258 MB (257 MB to 265 MB) | 1,196 MB (1,196 MB to 1,197 MB) | 1,453 MB (1,453 MB to 1,454 MB) | 1,764 MB (1,736 MB to 1,769 MB) |
| index on disk | 45 MB | 225 MB | 278 MB | 614 MB |
| **warm query, one process each**, wall | 10.4 ms (16.7 ms) | 1.27 s (1.38 s) | 1.36 s (1.54 s) | 739 ms (826 ms) |
| the same, medians of the 5 rounds | 9.9 ms to 10.7 ms | 1.23 s to 1.29 s | 1.33 s to 1.39 s | 723 ms to 754 ms |
| the same, CPU | 21.7 ms (28.7 ms) | 2.64 s (2.72 s) | 2.73 s (2.86 s) | 833 ms (919 ms) |
| the same, peak RSS | 28 MB (34 MB) | 454 MB (455 MB) | 532 MB (533 MB) | 584 MB (604 MB) |
| **resident mode**, wall | none; one process each: 11.6 ms (30.8 ms) | 4.7 ms (51.6 ms) | 5.8 ms (59.2 ms) | 35.9 ms (428 ms) |
| the same, CPU, mean | one process each: 31.7 ms | 102 ms | 124 ms | 133 ms |
| memory between queries: RSS (of it anonymous) | 0 | 429 MB (411 MB) | 472 MB (453 MB) | 1,117 MB (1,071 MB) |
| **first query after an edit**, wall | 16.0 ms (13.2 ms to 28.7 ms) | 2.39 s (2.24 s to 3.02 s) | 2.92 s (2.55 s to 3.62 s) | 8.89 s (8.23 s to 12.8 s) with `--refresh wait` |
| the same, CPU | 27.3 ms (21.3 ms to 37.9 ms) | 3.78 s (3.62 s to 4.41 s) | 4.32 s (3.92 s to 5.01 s) | 12.9 s (12.2 s to 14.9 s) |
| shows the edit: comment, function | 5 of 5, 5 of 5 | 5 of 5, 5 of 5 | 5 of 5, 5 of 5 | 0 of 5, 5 of 5 |

- zvec-grep without a flag, one process: 776 ms (716 ms to 880 ms), shows the edit 0 of 10.
- zvec-grep's daemon without a flag: 116 ms (45.9 ms to 117 ms), shows the edit 0 of 5; it does after 7.6 s (7.2 to 8.6) and 11.4 s of CPU time. With `--refresh wait`: 8.49 s (8.13 s to 9.29 s), shows it 0 of 5 (exit code 1 and no results 5 times).
- zvec-grep's daemon: 53 MB before the first query, 1,117 MB after 150 queries, 2,555 MB (2,511 MB anonymous) after 10 refreshes; 6.0 ms of CPU time per second when idle.
- Second query after the edit: `ng` 11.8 ms (11.0 ms to 13.3 ms), semble 1.27 s (1.21 s to 1.35 s), all content 1.35 s (1.29 s to 1.58 s). `ng` rebuilt its index: False.
- `ng index --only semantic`: 1.22 s (1.19 s to 1.26 s), CPU 8.44 s, 31 MB of the index (13 MB are the text index). `ng search` with no index at all: 1.04 s (967 ms to 1.05 s).
- Memory of all processes of a build together: ng 248 MB, semble 1,163 MB, semble-all 1,448 MB, zvec 1,762 MB. Model of zvec-grep: `local/potion-code-16m-v2`.
- Load average at the start and the end: build 2.1 to 3.8; query 1.5 to 3.8; resident 0.8 to 0.5; edit 1.9 to 1.5. Edited file: `lib/galaxy/security/vault.py`, 15,157 bytes.

### What is noise and what is not

- **Not noise**: every ratio above 2 in the summary. The medians of the 5 rounds move by 1 to 6% for semble and zvec-grep, by 4 to 8% for `ng` on juju and galaxy and by up to 1.5x for `ng` on t3code. Builds move by up to 16%.
- **Noise or near it**: semble's default against all content; `ng` against a resident semble on t3code (11.9 against 10.9 and 12.2 ms).
- **Another day, another 10%.** A first run of the warm queries had semble at 1.78 s on t3code and 1.31 s on juju (here 1.99 and 1.40), zvec-grep at 842 and 734 ms, `ng` at 12.1 and 9.7 ms. It is not used, because there the tools
  ran in a fixed cycle, `ng` always right behind semble.
- **The p95 of `ng` is mostly the neighbour's.** With no other tool running, it takes 8.6 to 9.6 ms on t3code ([checks.txt](results/checks.txt)), as in 028. In turns with processes of 1 GB it takes 11.9.
- **galaxy, daemon**: the p95 of 428 ms is real and a property of that repository. 3 binary fixtures cannot be indexed, and with its default refresh the daemon tries again and again: 107 to 119 ms of CPU per query and a p95 of 446 to 496 ms,
  against 22 to 25 ms and 28 to 32 ms with `--refresh off`.

### What makes the comparison unfair

Against `ng`:

- Its build also makes the index of `ng grep` and `ng ast` (13 to 20 MB of the 45 to 72). The others build one index for one kind of search.
- It indexes the most files on every repository: JSON, files without an extension, some hidden settings directories.
- Every one of its answers includes a comparison of all indexed files with the disk. The resident semble has none, and zvec-grep without a flag returns old results.

Against semble:

- Its build time contains one query, 1.3 to 2.0 s as a process of its own, less inside the same process.
- About 0.3 s of each command is the start of Python (001). Its authors recommend the MCP server for agents, which is the resident row. That row flatters it a little: no MCP, no formatting of the results. From its source: the server
  checks the disk again only after three times the duration of the last build.
- **Its CPU time is inflated by BLAS threads that spin while they wait.** One command on juju: 1.31 s wall and 2.71 s CPU by default, 1.28 s and 1.28 s with `OPENBLAS_NUM_THREADS=1`. Halve the CPU ratios for a tuned semble.

Against zvec-grep:

- The daemon is how it is meant to run (`--mode auto` uses it when it is up). Quote the 70x to 77x only for "one process per query".
- **The comment at the end of a file says nothing about its freshness.** 0.3.1 drops a comment that stands alone after the last definition (checked on small files in Go, TypeScript and Python, also after `--refresh wait`). Hence the second kind of edit, a
  function, which it finds 5 of 5 times.
- On galaxy `--refresh wait` through the daemon fails with `index refresh left failed files` and prints no results, because of the 3 fixtures. Without the daemon it works.
- The published gains of zvec-grep use a remote model with 1,024 dimensions, not this one.

For all: "cold" means no index, not a cold disk. One machine, one architecture. The daemon's memory is RSS; 0.04 to 0.35 GB of it are mapped files that the kernel can take back, so the anonymous part is given too.

## Part 2: zvec-grep on semble's benchmark

`bench.py run zvec-grep`: 63 repositories, 1251 queries, one index per benchmark root, default settings, 10 results, no failed query. All 63 indexes chose `potion-code-16m-v2`.

| | NDCG@10 | recall@10 | MRR@10 | success@1 |
| --- | ---: | ---: | ---: | ---: |
| `ng search` | **.8856** | **.9703** | **.8773** | **.8038** |
| semble 0.9.1, default | .8556 | .9653 | .8374 | .7463 |
| zvec-grep 0.3.1, whole entities | .7922 | .9418 | .7624 | .6477 |
| zvec-grep 0.3.1, printed lines | .7858 | .9349 | .7563 | .6420 |

- **`ng` minus zvec-grep (whole entities)**, 95%, paired bootstrap, repositories drawn first, then their queries: NDCG@10 +.093 [+.072, +.116], recall@10 +.028 [+.014, +.045], MRR@10 +.115 [+.087, +.143],
  success@1 +.156 [+.115, +.197]. Ahead on 60 of 63 repositories; behind on phoenix (.028), model2vec (.009) and requests (.003).
- On the 22 repositories that the recipe of `ng` was not tuned on: .8762 against .7899, +.086 [+.046, +.132].
- zvec-grep minus semble: -.063 [-.088, -.039].
- **The two ways of counting are nearly the same here.** 34 of 1496 targets have lines; 9 of 1251 queries score differently, always on those targets.
- `ng` and semble ran again through the harness: every one of the 1251 queries has the scores of the stored runs of 028 and 001.

NDCG@10 / recall@10 / MRR@10. The interval of a category is over repositories, so its middle can differ from the difference of the two columns, which are means over queries.

| category (queries) | `ng search` | semble 0.9.1, default | zvec-grep 0.3.1, whole entities | `ng` minus zvec-grep |
| --- | ---: | ---: | ---: | ---: |
| architecture (344) | .830 / .943 / .837 | .802 / .939 / .797 | .739 / .906 / .722 | +0.099 [+0.058, +0.141] |
| semantic (703) | .895 / .979 / .879 | .853 / .969 / .826 | .783 / .948 / .745 | +0.110 [+0.081, +0.141] |
| symbol (204) | .950 / .985 / .939 | .956 / .995 / .946 | .914 / .980 / .892 | +0.035 [-0.009, +0.082] |

The lead on symbols is a tie: the interval includes zero. Per language there are three repositories each (nine for Python), too few for an interval:

| language (queries) | `ng search` | semble 0.9.1, default | zvec-grep 0.3.1, whole entities | `ng` minus zvec-grep |
| --- | ---: | ---: | ---: | ---: |
| bash (60) | .914 / .958 / .910 | .867 / .975 / .847 | .698 / .942 / .645 | +0.216 |
| c (60) | .818 / .958 / .792 | .761 / .917 / .727 | .704 / .883 / .674 | +0.115 |
| cpp (60) | .919 / 1.0 / .903 | .840 / 1.0 / .801 | .841 / .975 / .803 | +0.078 |
| csharp (60) | .897 / .983 / .872 | .845 / .967 / .804 | .749 / .944 / .696 | +0.148 |
| elixir (58) | .925 / 1.0 / .902 | .924 / 1.0 / .898 | .906 / 1.0 / .876 | +0.019 |
| go (58) | .882 / .992 / .858 | .920 / .983 / .921 | .826 / .957 / .797 | +0.056 |
| haskell (60) | .830 / .958 / .798 | .716 / .950 / .640 | .731 / .917 / .676 | +0.099 |
| java (61) | .858 / .942 / .850 | .855 / .942 / .838 | .784 / .967 / .736 | +0.074 |
| javascript (60) | .903 / .975 / .902 | .898 / .975 / .885 | .838 / .983 / .800 | +0.066 |
| kotlin (60) | .858 / .983 / .839 | .823 / .967 / .801 | .750 / .942 / .700 | +0.108 |
| lua (60) | .938 / 1.0 / .927 | .835 / .958 / .803 | .860 / .942 / .853 | +0.078 |
| php (60) | .890 / .942 / .917 | .885 / .967 / .879 | .734 / .892 / .709 | +0.156 |
| python (184) | .900 / .967 / .920 | .870 / .960 / .882 | .845 / .958 / .849 | +0.055 |
| ruby (58) | .921 / .975 / .931 | .911 / .958 / .916 | .849 / .942 / .842 | +0.072 |
| rust (60) | .811 / .908 / .790 | .856 / .992 / .820 | .779 / .883 / .756 | +0.032 |
| scala (59) | .938 / .975 / .937 | .925 / .967 / .927 | .853 / .957 / .823 | +0.086 |
| swift (53) | .878 / .974 / .872 | .851 / .958 / .838 | .807 / .953 / .790 | +0.070 |
| typescript (60) | .771 / .950 / .734 | .738 / .933 / .708 | .628 / .858 / .589 | +0.143 |
| zig (60) | .946 / 1.0 / .929 | .910 / .983 / .885 | .764 / .967 / .696 | +0.183 |

### Why semble's README says .670

It is a number for **zvec-grep 0.2.1**, the TypeScript version before the rewrite in Rust (`benchmarks/README.md` of semble names it). Measured here, with the commands and the counting of semble's own harness:

| NDCG@10 | a hit is a result (`bench.py`) | a hit is a file (semble's harness for other tools) |
| --- | ---: | ---: |
| zvec-grep 0.2.1 | .6462 | **.6709** (published: .6701) |
| zvec-grep 0.3.1 | **.7922** | .7957 |
| semble 0.9.1 | .8556 | .8570 |
| `ng search` | .8856 | .8924 |

- **The version makes the difference: +.125 to +.146.** The published number is reproduced to .001, on 45 of 63 repositories exactly. The model is the same in both versions.
- semble's harness merges several results in one file before it ranks, which gives 0.2.1 .025 and 0.3.1 .004. That is in favour of the other tools, not against them.
- So .670 was right for 0.2.1 and is out of date for the release of 2026-11-18. Quote .792 for 0.3.1.

## Before you quote these numbers

1. Say "one process per query" or "resident" with every latency. As commands `ng` is 70x to 170x faster; against a resident semble it is level or up to 2.5x slower, and 2x to 3x faster than zvec-grep's daemon.
2. Give the version of zvec-grep. 0.2.1 and 0.3.1 are .13 apart, and its `main` already splits identifiers, which is not released and not measured.
3. Say that zvec-grep ran with its local default model.
4. semble's benchmark ranks files on small source trees. For lines on large repositories use the tables of [028](../028-recipe-024-port/README.md#4-the-default-against-everyone).
5. Part of the benchmark (41 of 63 repositories) is the tuning set of `ng`. On the other 22 the lead over zvec-grep is +.086.

## Not done

- semble through its MCP server, and zvec-grep through HTTP or MCP without its CLI (the client process costs about 8 ms of CPU).
- A cold disk cache, x86, macOS, and zvec-grep with a remote model.
- zvec-grep's background indexing while the agent works on: only the time until an edit shows.

## Files

For a new run, use the [server setup and retry steps](../bench/README.md#zvec-grep-server).
Use a separate checkout and copies of the trees for each job. The tables above describe the archived run.

| file | what |
| --- | --- |
| `cost.py` | all measurements of part 1; its docstring has the commands |
| `tables.py` | the tables of part 1 from `results/cost-*.json`; its output is `results/cost.txt` |
| `checks.py` | the daemon on galaxy with and without refresh, `ng` with no other tool; output `results/checks.txt` |
| `record.py` | `bench.py` with all hits recorded, and the adapter for zvec-grep 0.2.1 |
| `accuracy.py` | the tables of part 2 from `results/bench-*.hits.jsonl`; its output is `results/accuracy.txt` |
| `results/cost-REPO-STAGE.json` | every sample |
| `results/bench-*.json` | the runs of zvec-grep in the format of `bench.py` |
