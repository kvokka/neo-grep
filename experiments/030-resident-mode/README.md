# 030: `ng mcp`, the resident mode

029 found that a resident semble answers as fast as one `ng search` process or up to 2.5x faster. `ng mcp` is the same search in a
server that stays: an MCP server on stdio. Same trees, queries, tools and machine as [029](../029-search-cost/README.md), semble 0.9.1,
zvec-grep 0.3.1, 2026-12-15, aarch64 Linux VM, 9 cores.

1. **`ng mcp` answers in 4.4 to 4.8 ms with 37 to 41 MB.** Resident semble: 5.0 to 11.9 ms with 445 to 760 MB. The daemon of zvec-grep: 24 to 35 ms with 0.6 to 1.2 GB.
2. **On galaxy the lead over semble's default is not proven for calls that follow each other without a pause**: 4.4 against 5.0 ms, 16 of 30 queries faster, difference of the medians -0.3 ms [-1.2, +0.3].
   On t3code and juju it is (28 and 29 of 30). semble's default searches 5,671 files of galaxy, `ng` 8,964.
3. **An agent pauses between calls, and then every tool is 2.5x to 5x slower**, because the cores of the VM sleep: `ng mcp` 15 to 19 ms, semble 26 to 33 ms, zvec-grep 65 to 177 ms. Here `ng` leads on all three.
4. **Every one of these answers was compared with the disk.** An edit shows in the next call, 30 of 30. semble shows it after it has loaded its index again: 1.9 to 3.7 s.
5. The memory does not grow: 48 to 53 MB after 100 calls, the same after 1,100.

## Design

- **A call does what the command does.** Server and command share one function, `Index::with_stored`. It ranks on the index while another thread compares the files with the disk. If that finds a difference, the result is thrown
  away and the query runs again with the changed files on top. The command starts it with nothing, the server with what the last call has left (`Kept`).
- **Kept**: the open files of both indexes with their parsed tables, the totals over all files, the changed files as they were encoded, and up to 10,000 counts of how many files define a name. The tables of the models and the tokenizer are read in place from the
  binary, so their pages stay. Lists of terms are read again for every query, because they would grow.
- **What tells that something is out of date**: for an index file, device, inode, size and times of its path against those of the open file, so the result of a background build is used by the next call. For a searched file, the same rule as in the index
  on disk, also for the files that only the server has encoded: one that was modified less than 2 s before it was read is not trusted and is read again.
- **Everything else is a child process**: `grep`, `ast`, and a `search` without a sound index. The last takes 270 MB on t3code, which go with the process.
- **`grep` and `ast` do not run in the server.** Their output goes to a writer for standard output, errors to standard error and to statics of the process. A child costs 0.5 ms for its start, and what it opens again is 0.6 ms (see below). In return a pattern that
  matches everything cannot fill the server: it stops the child after 1,000 lines or 1 MB.
- **Protocol**: the specification of 2026-07-28 has no `initialize` any more, every request carries its version. Today's clients still begin with it. The server answers both (`initialize` for 2025-11-25, 2025-06-18 and 2024-11-05; `server/discover` for the new
  one). Checked with the official Python SDK 2.3.0: handshake, ping, list, the three tools, a tool error.

Two changes make the command faster too (9.5 to 9.9 ms against 11.1 to 12.2 ms before):

- Names of definitions are compared with the query by their stems. A name is now stemmed only if it contains the start of a stem of the query, which every name with that stem does (tested on a million words made of all kinds of suffixes). This stage took 3 ms of 6.5 on galaxy, now 1.
- The hidden directories that the text index does not know are walked while the other files are checked, not after that: 1.7 ms.

**The results are the same**: 540 queries (all of the three sets), the command before this change, the command now and the server, 0 different.

## Numbers

### Latency and memory

Wall time as the client sees it. For `ng mcp` that includes JSON and the pipe. semble is called as a function in its process: no MCP, no formatting. One process per query for `ng search`; CLI against daemon for zvec-grep. 30 queries, 5 rounds, the tools in
blocks of 30 in random order, because the BLAS threads of semble go on spinning after an answer.

| median (p95), 150 calls | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| **`ng mcp`** | 4.8 ms (11.3 ms) | 4.5 ms (8.0 ms) | 4.4 ms (8.4 ms) |
| semble, default | 11.9 ms (125 ms) | 8.4 ms (84.7 ms) | 5.0 ms (47.9 ms) |
| semble, all content | 12.8 ms (131 ms) | 6.7 ms (95.7 ms) | 5.9 ms (63.5 ms) |
| zvec-grep daemon | 27.3 ms (54.7 ms) | 24.3 ms (43.7 ms) | 35.3 ms (443 ms) |
| `ng search`, one process each | 9.9 ms (26.0 ms) | 9.8 ms (19.1 ms) | 9.5 ms (22.4 ms) |
| the same, before this change | 12.2 ms (35.6 ms) | 11.1 ms (31.9 ms) | 11.3 ms (27.5 ms) |

| medians of the 5 rounds | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| **`ng mcp`** | 4.1 ms to 5.9 ms | 3.9 ms to 4.9 ms | 4.1 ms to 4.7 ms |
| semble, default | 10.8 ms to 14.0 ms | 7.0 ms to 11.2 ms | 4.5 ms to 6.1 ms |
| semble, all content | 9.4 ms to 14.5 ms | 6.5 ms to 7.2 ms | 5.4 ms to 6.3 ms |
| zvec-grep daemon | 26.2 ms to 32.3 ms | 23.2 ms to 27.2 ms | 29.6 ms to 62.1 ms |
| `ng search`, one process each | 9.4 ms to 10.5 ms | 9.1 ms to 10.4 ms | 8.6 ms to 10.8 ms |
| the same, before this change | 11.0 ms to 14.4 ms | 10.4 ms to 12.0 ms | 11.0 ms to 12.6 ms |
| `ng mcp`, round 1 only: every query is new | 5.3 ms | 4.6 ms | 4.7 ms |

| CPU per call, mean | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| **`ng mcp`** | 18.3 ms | 16.1 ms | 15.2 ms |
| semble, default | 360 ms | 215 ms | 102 ms |
| semble, all content | 352 ms | 208 ms | 129 ms |
| zvec-grep daemon | 35.5 ms | 36.4 ms | 143 ms |
| `ng search`, one process each | 30.9 ms | 26.5 ms | 26.6 ms |
| the same, before this change | 32.2 ms | 28.2 ms | 29.7 ms |

| RSS between calls (anonymous), peak | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| **`ng mcp`** | 39 MB (24 MB), 39 MB | 41 MB (25 MB), 41 MB | 37 MB (22 MB), 37 MB |
| semble, default | 760 MB (733 MB), 919 MB | 584 MB (552 MB), 644 MB | 445 MB (413 MB), 447 MB |
| semble, all content | 770 MB (743 MB), 936 MB | 583 MB (551 MB), 663 MB | 485 MB (452 MB), 520 MB |
| zvec-grep daemon | 914 MB (481 MB), 1,003 MB | 616 MB (346 MB), 728 MB | 1,154 MB (1,107 MB), 1,363 MB |

| one second without work before every call, 60 calls: median (p95) | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| **`ng mcp`** | 19.0 ms (35.7 ms), CPU 57.3 ms | 18.3 ms (26.5 ms), CPU 48.0 ms | 15.3 ms (24.7 ms), CPU 44.0 ms |
| semble, default | 33.0 ms (162 ms), CPU 424 ms | 26.0 ms (118 ms), CPU 281 ms | 25.9 ms (86.9 ms), CPU 192 ms |
| semble, all content | 35.3 ms (154 ms), CPU 429 ms | 25.4 ms (122 ms), CPU 279 ms | 25.9 ms (105 ms), CPU 214 ms |
| zvec-grep daemon | 81.4 ms (205 ms), CPU 143 ms | 64.9 ms (183 ms), CPU 121 ms | 177 ms (393 ms), CPU 292 ms |
| `ng search`, one process each | 32.7 ms (59.2 ms), CPU 85.6 ms | 29.0 ms (86.9 ms), CPU 79.2 ms | 31.5 ms (125 ms), CPU 89.6 ms |
| the same, before this change | 37.6 ms (137 ms), CPU 100 ms | 30.9 ms (98.4 ms), CPU 74.3 ms | 29.5 ms (94.6 ms), CPU 70.0 ms |

### After an edit

10 edits of a 15 KB file, as in 029, one second after the last tool. zvec-grep was not run again: its daemon shows an edit after 7.9 to 11.3 s (029).

| median (minimum to maximum), shows the edit | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| **`ng mcp`**, first call | 32.9 ms (13.6 ms to 54.6 ms), 10 of 10 | 23.7 ms (11.5 ms to 34.5 ms), 10 of 10 | 26.5 ms (9.3 ms to 39.5 ms), 10 of 10 |
| second call, right after it | 14.3 ms (5.3 ms to 20.9 ms), 10 of 10 | 9.2 ms (4.0 ms to 18.4 ms), 10 of 10 | 8.3 ms (3.0 ms to 19.7 ms), 10 of 10 |
| first call 2.5 s later | 19.4 ms (7.7 ms to 42.9 ms), 10 of 10 | 17.6 ms (4.6 ms to 33.8 ms), 10 of 10 | 20.7 ms (3.4 ms to 35.7 ms), 10 of 10 |
| every call from then on | 5.5 ms (4.4 ms to 8.6 ms), 10 of 10 | 5.7 ms (3.9 ms to 8.4 ms), 10 of 10 | 5.0 ms (3.1 ms to 8.7 ms), 10 of 10 |
| `ng search`, first process | 43.6 ms (19.1 ms to 145 ms), 10 of 10 | 20.3 ms (12.1 ms to 82.1 ms), 10 of 10 | 34.4 ms (12.4 ms to 42.5 ms), 10 of 10 |
| semble, default, as it is | 22.1 ms (10.8 ms to 38.1 ms), 0 of 10 | 26.2 ms (11.1 ms to 37.9 ms), 0 of 10 | 19.6 ms (4.6 ms to 33.3 ms), 0 of 10 |
| semble, default, loads its index again | 3.68 s (3.07 s to 6.25 s), 10 of 10 | 2.43 s (2.03 s to 2.68 s), 10 of 10 | 1.94 s (1.84 s to 2.77 s), 10 of 10 |
| semble, all content, the same | 3.48 s (2.85 s to 4.32 s), 10 of 10 | 2.55 s (2.33 s to 3.42 s), 10 of 10 | 2.25 s (2.14 s to 2.67 s), 10 of 10 |

A file that was modified less than 2 s ago is encoded again for every call. Later the server has it.

### Memory of `ng mcp`

All queries of the repository in turn. No CPU time in 10 s without a call.

| RSS (anonymous) | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| after 0 calls | 5 MB (0) | 5 MB (0) | 5 MB (0) |
| after 1 calls | 30 MB (21 MB) | 36 MB (27 MB) | 28 MB (19 MB) |
| after 10 calls | 44 MB (31 MB) | 39 MB (27 MB) | 40 MB (29 MB) |
| after 100 calls | 51 MB (34 MB) | 48 MB (29 MB) | 50 MB (31 MB) |
| after 200 calls | 53 MB (34 MB) | 48 MB (28 MB) | 50 MB (31 MB) |
| after 500 calls | 53 MB (34 MB) | 48 MB (29 MB) | 50 MB (31 MB) |
| after 1,000 calls | 53 MB (34 MB) | 48 MB (29 MB) | 50 MB (31 MB) |
| after 1,100 calls | 53 MB (34 MB) | 49 MB (29 MB) | 50 MB (31 MB) |
| peak | 55 MB | 49 MB | 50 MB |

### Where the time goes

The freshness check runs next to the ranking, so the two do not add up. The stages are listed as they come.

| mean, ms | t3code | juju | galaxy |
| --- | ---: | ---: | ---: |
| wall | 4.64 | 4.46 | 4.30 |
| freshness, in parallel to the ranking | 3.06 | 3.42 | 2.96 |
| open the semantic index | 0.06 | 0.07 | 0.06 |
| open the text index | 0.31 | 0.30 | 0.29 |
| stat rule files | 0.80 | 0.77 | 0.71 |
| find the terms | 0.77 | 0.76 | 0.54 |
| stat dirs | 0.67 | 1.15 | 0.68 |
| score the chunks | 0.87 | 0.58 | 0.51 |
| read the outlines | 0.53 | 0.31 | 0.56 |
| stat files | 1.28 | 1.19 | 1.30 |
| score the text | 0.70 | 0.61 | 0.65 |
| add up the files | 0.13 | 0.10 | 0.10 |
| compare the names | 0.88 | 0.85 | 1.06 |
| rank | 0.26 | 0.23 | 0.24 |
| read the semantic index | 0.05 | 0.05 | 0.05 |
| wait for the list of files | 0.15 | 0.67 | 0.28 |
| the rest: compare the two lists of files, encode the answer, the pipe | 0.21 | 0.20 | 0.21 |
| compare the paths | 0.03 | 0.02 | 0.03 |
| explain the file names | 0.02 | 0.01 | 0.01 |

- **Freshness is 3.0 to 3.4 ms and almost free**: the call waits 0.2 to 0.7 ms for it. It is about 10,000 `stat` calls on 5 threads.
- **Index reads** (terms, outlines) are about 1 ms, **ranking** the other 2.5 ms, more than half of it texts and names.
- **Encoding the answer** and everything else after the ranking: 0.2 ms.

To get clearly below semble's default on galaxy without a pause, the ranking has to shrink, not the freshness check: the names of definitions (1.1 ms, one thread) and the outlines of the candidates (0.6 ms). Reading the outlines on several threads was
tried and gains nothing.

### `grep` and `ast`

| median on t3code | tool of the server | command |
| --- | ---: | ---: |
| `ng grep -e SessionStore` | 12.6 ms | 13.2 ms |
| `ng grep -l -e import` | 34.4 ms | 38.1 ms |
| `ng ast -l ts -p new Set($A)` | 683 ms | 667 ms |

`ng --version` takes 0.5 ms: that is the start of a process.

## What is noise

- `ng mcp` moves by 15 to 45% between rounds, semble by 30 to 60%. Three runs of the latency stage (the first with an earlier version of the server) gave for `ng mcp` 4.7 to 5.0, 4.4 to 4.5 and 4.2 to 4.5 ms, for semble's default 11.9 to 24.2, 6.5 to 8.4 and 4.6
  to 5.0 ms (t3code, juju, galaxy). The table is the last one.
- **semble's p95 is not noise**: some kinds of query take it 50 to 130 ms. In the mean of the 150 calls it needs 48, 25 and 12 ms, `ng mcp` 5.8, 5.3 and 4.9.
- The CPU time of semble is inflated by BLAS threads that spin (029): halve it.
- Rounds 2 to 5 repeat the queries, and the server has their counts by then. The row "round 1 only" is the fair one for new queries: 0.1 to 0.5 ms more.
- The numbers after an edit spread by 4x, because a pause comes before them.

## Not done

- semble and zvec-grep through their own MCP servers. Both add a protocol to what is measured here.
- Calls at the same time: the server answers one after the other.
- An absolute `path` for `grep` and `ast` walks the tree, as on the command line.
- More than one searched directory: the server keeps the last one, so a client that alternates pays about 1 ms more per call.
- The probing client of the newest protocol: tested with hand-written messages, not with an SDK.

## Files

For a new run, use the [server setup and retry steps](../bench/README.md#zvec-grep-server).
Use a separate checkout and copies of the trees for each job. The tables above describe the archived run.

| file | what |
| --- | --- |
| `resident.py` | all measurements, on top of `cost.py` of 029; its docstring has the commands |
| `tables.py` | the tables above from `results/` |
| `results/REPO-STAGE.json` | every sample |
