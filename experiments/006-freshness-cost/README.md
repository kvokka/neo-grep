# 006 — cost of the index freshness check and of reading an index without mmap

Question: an indexed query must first learn that the index still matches the disk. Is that check cheap enough that an
indexed `ng grep` can beat a full ripgrep scan, with no daemon and no mmap?

Run: `cargo build --release && ./target/release/freshness-cost ~/proj/work/t3code` (medians of 21 runs, warm cache).

Corpus: t3code at 1b86da638c. ripgrep sees 10,415 files (238 MB) in 1,008 directories; the other tracked files are
hidden or ignored.

| Step | Time |
| --- | --- |
| `rg useEffect` (full scan, 9 threads) | 25 to 30 ms |
| `ng grep useEffect` (same engine, no index) | 25 to 30 ms, same 1,386 lines |
| `rg --files` | 11 to 13 ms |
| gitignore-aware parallel walk, `ignore` crate, 9 threads | 10.1 ms |
| `stat` of all 10,415 known files, 1 thread | 5.0 ms |
| `stat` of all known files, 9 threads | 1.0 ms |
| `stat` of all 1,008 known directories, 1 thread | 0.45 ms |
| `stat` of files and directories, 9 threads | 1.1 ms |
| `fs::read` of an 8 / 32 / 64 MB file | 0.9 / 4.2 / 8.6 ms |
| 100 `pread` calls of 4 KB at scattered offsets | 0.03 ms |

Conclusions:

1. The walk is a third of ripgrep's time on this repo. An index that needs a walk to check freshness saves little.
2. Freshness without a walk costs 1 ms: store (path, mtime, size) for every file and (path, mtime) for every
   directory, and `stat` them in parallel. A changed directory mtime means an entry was added, removed or renamed in
   it, so only that directory is listed again. A changed file is searched directly and marked for reindex. Ignore
   files (`.gitignore`, `.ignore`, `.rgignore`) are in the file table, so a rule change is seen as a file change.
3. Never read the whole index. A 64 MB read costs 8.6 ms, more than the whole budget. Keep a small header and
   dictionary (under 1 MB) and fetch posting lists with `read_at` (`std::os::unix::fs::FileExt`, safe code).
4. Budget for an indexed exact query on this repo: about 1 ms process start, 1 ms freshness, under 1 ms index
   lookup, then verification of the candidate files only. Target: under 5 ms for a selective pattern, against 25 to
   30 ms for ripgrep.
