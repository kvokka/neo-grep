# 032: the server below semble on every repository, the command below it on two of three

[030](../030-resident-mode/README.md) left `ng mcp` level with a resident semble on galaxy, and `ng search` behind it. Same trees, indexes, queries, tools and machine as there: semble 0.9.1, zvec-grep 0.3.1, 2026-12-16, aarch64
Linux VM, 9 cores, shared with other agents. "Before" is the binary of 030 (`34ffcb9`), and it runs in the same blocks as the new one.

1. **`ng mcp` takes 2.3 to 2.8 ms, before 4.3 to 5.0.** On galaxy it is faster than semble's default for 30 of 30 queries, -2.6 ms [-3.5, -2.1]. On t3code and juju -15.9 [-64.9, -9.7] and -11.4 [-21.9, -9.8].
2. **`ng search`, one process per query, takes 5.1 to 7.0 ms, before 7.1 to 8.7.** juju: 6.1 ms, below the 8.4 ms that were the target. Against a resident semble it wins on t3code and juju. **On galaxy it is a tie**: 5.1 against
   5.0 ms, +0.2 ms [-0.7, +0.8], 10 of 30 queries.
3. **A slow call does not hold up the next one**: a search right behind an `ast` of 0.7 s is answered after 3.8 ms, before after 711.
4. **Two directories in turns cost nothing more**: 2.3 ms, the same as one. Before it was 1.8 ms and 3.3 ms of CPU more per call. The server keeps the last three.
5. **The results are the same**: 540 queries, 0 different between the binary before, the binary now and the server, with the scores too. The 19 golden queries of 028: same top 10, every feature within 1e-4. Memory: 48 to 50 MB
   after 1,100 calls, before 46 to 53.

The time of the CPU has hardly changed: `ng mcp` 14 to 15 ms per call (before 15 to 17), `ng search` 19 to 24 ms (before 20 to 23). The gain of the command comes from doing things at the same time.

## What changed

The effects are from single runs during the work, one change after the other.

| change | effect, galaxy unless said otherwise |
| --- | --- |
| **The list of files is built only when something is different.** The server remembers how the disk differed from the text index. When that is the same, so is the list: no selection, no 9,000 strings, no sort, no comparison | freshness 3.1 -> 1.4 ms |
| Directories and files are compared with the disk at the same time | in the line above |
| **One parallel pass over the candidates**: outline, names and texts of a file are one job | 2.3 -> 0.9 ms for the three stages |
| A name is stemmed only if it can share more with the query than the best one so far. What it can share at most follows from where its words begin | 500 to 630 names -> 244 to 331 |
| An outline is checked as UTF-8 once, not per name | 0.57 -> 0.39 ms, before the pass above |
| Only files whose best chunk can reach the pool have their chunks looked at. The best chunk of a file is found with integers | 0.51 -> 0.30 ms, t3code 0.88 -> 0.45 |
| A list of a term is decoded in one pass | 0.57 -> 0.49 ms |
| The name of a language is looked up per extension, not per file | 0.13 ms |
| The stemmer compares the last letter of a suffix first | 600 -> 470 ns per name |
| **The command** reads the lists of the query while another thread parses the table of the files, and compares that table without a copy of every path | 5.9 -> 5.4 ms (lower quartile) |
| `grep`, `ast` and a search without an index run on threads, at most four at once. `search` stays on the main one | above, 3. |

Some of them only show because of others: after the ranking had shrunk to 2.9 ms, the freshness check was what a call waited for, and after that the ranking again.

### Rejected

- **More threads for `stat`** (one per 1,024 paths instead of 2,048): the command takes 0.2 ms more on galaxy and 1.0 on juju.
- **More threads for the candidates** (8 instead of 5): no gain.
- **A second thread that reads the lists of the query from the other end**, in the server: the stage is 0.1 ms shorter, the call is not.
- **Decoding one- and two-byte gaps without a branch**: no gain, a posting already takes 1.5 ns.
- **A table of 1,024 entries before the binary search for the codes of a token**: 19.4 instead of 20.5 us per text, 0.01 ms of a call. Removed after the measurements below, which have it.
- **The rule files next to the directories**: no gain for the command.
- **A fixed set of threads for child processes**: each idle one kept 2 MB, 8 MB for the server. Now a thread starts with its call.
- glibc's settings for the heap (`top_pad`, `hugetlb`, one arena): no gain. A call of the server has no page faults, the command about 570.

### Where the time of the command goes

Not into the models or the end of the process: `ng --version` takes 0.6 ms, the end 0.04 ms, and all page faults together are few. It opens two indexes (1 to 1.5 ms), counts over all files (0.3), and asks the
disk about 10,000 paths, which takes as long as the search and is what it waits for in the end. Below that it would need a format that is used as it is read, like the tables of the text index.

## Numbers

As in 030: 30 queries, 5 rounds, the tools in blocks of 30 in random order. Intervals: the difference of the medians of all calls, 10,000 draws of the 30 queries.

### Latency and memory

| median (p95), 150 calls | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| **`ng mcp`** | 2.8 ms (11.0 ms) | 2.3 ms (4.7 ms) | 2.3 ms (5.0 ms) |
| `ng mcp` before | 5.0 ms (7.4 ms) | 4.3 ms (7.8 ms) | 4.3 ms (12.1 ms) |
| semble, default | 18.6 ms (127 ms) | 13.7 ms (105 ms) | 5.0 ms (46.6 ms) |
| semble, all content | 14.7 ms (141 ms) | 12.1 ms (95.3 ms) | 5.5 ms (58.1 ms) |
| zvec-grep daemon | 28.8 ms (57.5 ms) | 22.6 ms (39.6 ms) | 26.5 ms (416 ms) |
| **`ng search`**, one process each | 7.0 ms (15.7 ms) | 6.1 ms (11.9 ms) | 5.1 ms (10.2 ms) |
| `ng search` before | 8.7 ms (13.8 ms) | 8.0 ms (12.0 ms) | 7.1 ms (14.4 ms) |

| difference of the medians [95% interval], queries where the first is faster | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| **`ng mcp`** against semble, default | -15.9 ms [-64.9, -9.7], 30 of 30 | -11.4 ms [-21.9, -9.8], 30 of 30 | -2.6 ms [-3.5, -2.1], 30 of 30 |
| **`ng mcp`** against semble, all content | -11.9 ms [-64.8, -9.6], 30 of 30 | -9.8 ms [-14.0, -7.4], 30 of 30 | -3.2 ms [-3.7, -2.8], 30 of 30 |
| **`ng mcp`** against `ng mcp` before | -2.3 ms [-2.6, -2.1], 30 of 30 | -2.0 ms [-2.1, -1.9], 30 of 30 | -2.0 ms [-2.8, -1.7], 30 of 30 |
| **`ng search`**, one process each against semble, default | -11.6 ms [-60.6, -5.4], 30 of 30 | -7.6 ms [-18.0, -5.8], 30 of 30 | +0.2 ms [-0.7, +0.8], 10 of 30 |
| **`ng search`**, one process each against `ng search` before | -1.7 ms [-2.2, -1.2], 29 of 30 | -1.9 ms [-2.3, -1.4], 29 of 30 | -2.0 ms [-2.4, -1.5], 29 of 30 |

| medians of the 5 rounds | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| **`ng mcp`** | 2.5 ms to 6.5 ms | 2.2 ms to 2.9 ms | 2.0 ms to 2.6 ms |
| `ng mcp` before | 4.9 ms to 5.6 ms | 4.2 ms to 4.7 ms | 4.2 ms to 4.4 ms |
| semble, default | 12.8 ms to 26.1 ms | 6.3 ms to 28.1 ms | 4.5 ms to 5.5 ms |
| semble, all content | 12.6 ms to 31.1 ms | 7.3 ms to 16.8 ms | 5.3 ms to 5.8 ms |
| zvec-grep daemon | 25.8 ms to 40.5 ms | 20.4 ms to 30.9 ms | 25.8 ms to 29.2 ms |
| **`ng search`**, one process each | 5.9 ms to 9.2 ms | 5.4 ms to 7.0 ms | 4.9 ms to 5.5 ms |
| `ng search` before | 8.1 ms to 9.8 ms | 7.5 ms to 8.7 ms | 6.9 ms to 7.6 ms |
| **`ng mcp`**, round 1 only: every query is new | 3.2 ms | 2.9 ms | 2.5 ms |
| `ng mcp` before, round 1 only: every query is new | 4.9 ms | 4.7 ms | 4.2 ms |

| CPU per call, mean | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| **`ng mcp`** | 15.0 ms | 13.7 ms | 14.3 ms |
| `ng mcp` before | 16.4 ms | 14.6 ms | 16.9 ms |
| semble, default | 317 ms | 224 ms | 101 ms |
| semble, all content | 327 ms | 204 ms | 121 ms |
| zvec-grep daemon | 34.7 ms | 25.8 ms | 113 ms |
| **`ng search`**, one process each | 23.5 ms | 19.1 ms | 19.8 ms |
| `ng search` before | 22.9 ms | 20.4 ms | 20.0 ms |

| RSS between calls (anonymous), peak | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| **`ng mcp`** | 42 MB (27 MB), 42 MB | 42 MB (26 MB), 43 MB | 44 MB (28 MB), 46 MB |
| semble, default | 777 MB (753 MB), 921 MB | 583 MB (557 MB), 647 MB | 432 MB (414 MB), 447 MB |
| semble, all content | 773 MB (749 MB), 937 MB | 599 MB (573 MB), 669 MB | 490 MB (472 MB), 526 MB |
| zvec-grep daemon | 945 MB (537 MB), 1,030 MB | 762 MB (480 MB), 820 MB | 1,270 MB (1,228 MB), 1,497 MB |

t3code: load 8.1 to 4.5
juju: load 4.5 to 2.6
galaxy: load 2.6 to 1.3

### With a pause

| one second without work before every call, 60 calls: median (p95) | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| **`ng mcp`** | 12.1 ms (38.7 ms), CPU 38.3 ms | 6.4 ms (23.2 ms), CPU 22.7 ms | 6.8 ms (28.4 ms), CPU 22.3 ms |
| `ng mcp` before | 12.3 ms (54.2 ms), CPU 37.0 ms | 10.4 ms (29.5 ms), CPU 23.2 ms | 9.0 ms (26.1 ms), CPU 24.3 ms |
| semble, default | 49.1 ms (267 ms), CPU 353 ms | 26.7 ms (123 ms), CPU 232 ms | 25.7 ms (79.7 ms), CPU 174 ms |
| semble, all content | 48.5 ms (228 ms), CPU 342 ms | 32.8 ms (133 ms), CPU 261 ms | 26.1 ms (107 ms), CPU 194 ms |
| zvec-grep daemon | 84.3 ms (461 ms), CPU 178 ms | 47.8 ms (200 ms), CPU 77.0 ms | 183 ms (847 ms), CPU 245 ms |
| **`ng search`**, one process each | 14.4 ms (53.3 ms), CPU 42.3 ms | 10.8 ms (34.8 ms), CPU 32.5 ms | 10.2 ms (35.6 ms), CPU 28.4 ms |
| `ng search` before | 25.0 ms (64.5 ms), CPU 50.1 ms | 14.5 ms (82.1 ms), CPU 31.7 ms | 14.3 ms (38.6 ms), CPU 30.8 ms |
| `ng mcp` against semble, default | -37.1 ms [-89.0, -22.0], 29 of 30 | -20.3 ms [-44.8, -11.6], 28 of 30 | -18.9 ms [-27.2, -14.3], 30 of 30 |

### After an edit

| median (minimum to maximum), shows the edit | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| **`ng mcp`**, first call | 12.5 ms (9.6 ms to 76.6 ms), 10 of 10 | 25.9 ms (9.1 ms to 32.6 ms), 10 of 10 | 18.4 ms (8.3 ms to 28.1 ms), 10 of 10 |
| second call, right after it | 7.5 ms (2.3 ms to 11.1 ms), 10 of 10 | 5.9 ms (2.1 ms to 17.4 ms), 10 of 10 | 8.2 ms (2.0 ms to 25.6 ms), 10 of 10 |
| first call 2.5 s later | 6.6 ms (3.4 ms to 15.7 ms), 10 of 10 | 19.8 ms (3.3 ms to 28.1 ms), 10 of 10 | 8.7 ms (2.3 ms to 20.5 ms), 10 of 10 |
| every call from then on | 3.0 ms (2.0 ms to 4.1 ms), 10 of 10 | 2.6 ms (1.9 ms to 3.8 ms), 10 of 10 | 3.6 ms (2.0 ms to 10.0 ms), 10 of 10 |
| `ng search`, first process | 16.6 ms (12.8 ms to 50.1 ms), 10 of 10 | 31.4 ms (21.8 ms to 41.1 ms), 10 of 10 | 18.9 ms (11.7 ms to 1.06 s), 10 of 10 |
| semble, default, as it is | 20.1 ms (10.5 ms to 38.3 ms), 0 of 10 | 21.0 ms (13.2 ms to 24.2 ms), 0 of 10 | 13.6 ms (9.4 ms to 24.7 ms), 0 of 10 |
| semble, default, loads its index again | 3.18 s (2.61 s to 4.94 s), 10 of 10 | 1.37 s (1.28 s to 1.80 s), 10 of 10 | 1.66 s (1.24 s to 3.13 s), 10 of 10 |

### Memory of `ng mcp`

| RSS (anonymous): before -> now | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| after 0 calls | 5 MB (0) -> 5 MB (0) | 5 MB (0) -> 5 MB (0) | 5 MB (0) -> 5 MB (0) |
| after 1 calls | 29 MB (20 MB) -> 35 MB (26 MB) | 27 MB (18 MB) -> 29 MB (20 MB) | 35 MB (26 MB) -> 33 MB (24 MB) |
| after 10 calls | 41 MB (28 MB) -> 39 MB (26 MB) | 31 MB (20 MB) -> 35 MB (24 MB) | 40 MB (28 MB) -> 36 MB (25 MB) |
| after 100 calls | 48 MB (31 MB) -> 44 MB (26 MB) | 43 MB (24 MB) -> 47 MB (28 MB) | 47 MB (29 MB) -> 43 MB (25 MB) |
| after 500 calls | 51 MB (31 MB) -> 48 MB (28 MB) | 44 MB (24 MB) -> 48 MB (28 MB) | 48 MB (29 MB) -> 44 MB (25 MB) |
| after 1,100 calls | 53 MB (33 MB) -> 48 MB (28 MB) | 46 MB (26 MB) -> 50 MB (30 MB) | 48 MB (29 MB) -> 48 MB (29 MB) |

### Where the time of a call goes

| mean, ms: before -> now | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| wall | 5.13 -> 2.67 | 4.61 -> 2.24 | 5.08 -> 3.03 |
| freshness, in parallel to the ranking | 3.49 -> 2.06 | 3.66 -> 1.64 | 3.91 -> 2.58 |
| open the semantic index | 0.06 -> 0.05 | 0.05 -> 0.05 | 0.07 -> 0.06 |
| open the text index | 0.31 -> 0.10 | 0.28 -> 0.08 | 0.29 -> 0.11 |
| stat rule files | 0.82 -> 0.10 | 0.76 -> 0.07 | 0.74 -> 0.09 |
| find the terms | 0.78 -> 0.65 | 0.74 -> 0.58 | 0.55 -> 0.45 |
| stat dirs | 0.72 -> 0.69 | 1.35 -> 1.35 | 0.89 -> 0.87 |
| score the chunks | 0.88 -> 0.43 | 0.57 -> 0.31 | 0.52 -> 0.30 |
| read the outlines | 0.53 -> 0.00 | 0.30 -> 0.00 | 0.54 -> 0.00 |
| stat files | 1.65 -> 1.17 | 1.26 -> 0.14 | 1.99 -> 1.51 |
| score the text | 1.04 -> 0.00 | 0.56 -> 0.00 | 0.75 -> 0.00 |
| add up the files | 0.14 -> 0.23 | 0.10 -> 0.16 | 0.09 -> 0.14 |
| compare the names | 0.88 -> 0.00 | 0.84 -> 0.00 | 1.07 -> 0.00 |
| rank | 0.27 -> 0.15 | 0.22 -> 0.11 | 0.24 -> 0.16 |
| read the semantic index | 0.05 -> 0.05 | 0.05 -> 0.04 | 0.06 -> 0.05 |
| wait for the list of files | 0.24 -> 0.04 | 0.95 -> 0.02 | 0.93 -> 0.40 |
| the rest: compare the two lists of files, encode the answer, the pipe | 0.21 -> 0.07 | 0.20 -> 0.08 | 0.19 -> 0.11 |
| compare the paths | 0.03 -> 0.03 | 0.02 -> 0.02 | 0.04 -> 0.03 |
| explain the file names | 0.02 -> 0.02 | 0.01 -> 0.01 | 0.02 -> 0.01 |
| look into the files | 0.00 -> 0.96 | 0.00 -> 0.85 | 0.00 -> 1.33 |

### Calls at the same time

| three calls at once, median until the answer: before -> now | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| `ast` | 706 ms -> 692 ms | 484 ms -> 457 ms | 229 ms -> 227 ms |
| `search` | 711 ms -> 3.8 ms | 488 ms -> 3.0 ms | 235 ms -> 3.4 ms |
| `grep` | 723 ms -> 27.2 ms | 495 ms -> 15.7 ms | 240 ms -> 19.9 ms |

### Directories in turns

| one server, a call in galaxy | before | now |
| --- | ---: | ---: |
| always the same directory | 4.3 ms, CPU 13.7 ms, 44 MB | 2.3 ms, CPU 11.5 ms, 43 MB |
| 2 directories in turns | 6.1 ms, CPU 17.0 ms, 54 MB | 2.3 ms, CPU 11.4 ms, 48 MB |
| 3 directories in turns | 6.1 ms, CPU 17.3 ms, 60 MB | 2.5 ms, CPU 12.9 ms, 58 MB |

### `grep` and `ast`

| median on t3code | tool of the server | command |
| --- | ---: | ---: |
| `ng grep -e SessionStore` | 11.5 ms | 11.9 ms |
| `ng grep -l -e import` | 32.8 ms | 37.3 ms |
| `ng ast -l ts -p new Set($A)` | 670 ms | 675 ms |

## What is noise

- **Other agents worked on the machine** (the load of every stage is in its file). The whole set ran twice. The first run, with the binary before the last change to the threads, at a load of 4 to 15: `ng mcp` 3.4 / 2.4 / 3.3 ms, semble 20.4 / 12.8 / 7.2
  (t3code, juju, galaxy), galaxy -3.9 ms [-4.8, -3.0]. `ng search` against semble on galaxy was -0.9 ms [-1.8, -0.0] there and +0.2 [-0.7, +0.8] in the quiet run: a tie.
- The table of the stages runs the two servers one after the other, not in turns. It was repeated until a run began with the processor less than 15% busy. On galaxy other work came back
  during or right after each of seven such runs (the last one is in the table), so its numbers there are too high for both: the latency table has 2.3 ms.
- The numbers after an edit and after a pause spread by 4x and more, as in 030.
- **The p95 of `ng mcp` on t3code, 11 ms against 7.4 before, comes from its place in the order**, which is the same in both runs: all of it is in rounds 1 and 2, the second right behind the daemon of zvec-grep. In rounds 3 to 5 no call takes
  more than 5 ms, before 9. With both servers in turns for every query, 450 calls each, on a busy machine (load 13 to 31), the p95 is lower than before everywhere: 34.8 against 43.0 ms, 36.9 against 48.0, 29.3 against 35.8.

## Not done

- `notifications/cancelled` is not read: a call that the client gives up runs to its end. It now takes one of four places and does not block the server.
- Two searches at the same time run one after the other, at 2 to 3 ms each.
- `ng search` on galaxy is not faster than a resident semble.

## Files

For a new run, use the [server setup and retry steps](../bench/README.md#zvec-grep-server).
Use a separate checkout and copies of the trees for each job. The tables above describe the archived run.

| file | what |
| --- | --- |
| `speed.py` | all measurements, on top of `resident.py` of 030 |
| `tables.py` | the tables above from `results/` |
| `results/REPO-STAGE.json` | every sample of the second run |
