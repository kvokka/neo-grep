# 015 — Fixes for the exact-search review (014)

`ng grep` now prints what `rg -n` prints in every case we could construct, from the index and by the walk. No speed was
measured: the machine was loaded, and this change is about correctness only.

## Evidence

| Check | Size | Differences |
| --- | --- | --- |
| `tests/oracle.rs`: argument lists against ripgrep 16.0.0, each with the index, with `NG_NO_SPLIT` and with `NG_NO_INDEX` | 207 lists | 0 |
| `tests/oracle.rs`: 10 argument lists after each of 35 edits on disk, on a fresh index, and 13 of the edits on one index | 480 comparisons | 0 |
| `tests/exact_review.rs`: the scenarios of 014 with the expected output written out; all 25 tests fail on 90a599d | 25 tests | 0 |
| `index.rs`: each byte of a small index damaged in two ways, and each length cut | every byte | no wrong answer |
| `fuzz.py`: random trees, ignore files, flags and edits, seeds 0 to 3000 and 5000 to 8000 in steps of 1000, 100 rounds each | 24,000 comparisons, 8,677 answered by the index, 3,898 of them after edits | 0 |
| t3code (10k files): 42 queries from the root, `apps` and `apps/server` | 126 comparisons | 0 |

The tests check that the index answers where it should, so a test cannot pass on the walk by accident.

## Findings

| # | Finding | State | Cost in coverage |
| --- | --- | --- | --- |
| 1 | Smart case | fixed | none |
| 2 | `-U` after a NUL byte | fixed | the index gives the file list, all files are searched |
| 3 | Byte order mark at a piece edge | fixed | none |
| 4 | `-j0` | fixed | none |
| 5 | Spelling of a root | fixed for `.`, `./`, `dir`, `./dir` and `dir/` | walk: `a//b`, `a/.`, `..`, absolute paths, files, roots inside one another |
| 6 | Roots that the default walk skips | falls back to the walk | ignored, hidden and symlinked roots, also as the current directory |
| 7 | `-t`, `-T`, `-g` | fixed, exact on the index | walk: a positive glob that matches a skipped directory |
| 8 | `.rgignore` | fixed | none |
| 9, 22 | Rule files | fixed | one walk and a rebuild after any change of a rule |
| 10 | Same size and time | fixed | none |
| 11 | Gone and retyped paths | fixed | walk after a directory turned into something else |
| 12 | Build with a hole | falls back to the walk | the whole tree, while a directory is unreadable |
| 13 | Names that are not UTF-8 | falls back to the walk | the whole tree, while such a name is in a searched directory |
| 14, 20, 25 | Damaged index | fixed | walk and a rebuild |
| 15 | Binary files | fixed | none |
| 16 | Order of flags | fixed | none |
| 17 | Context | fixed | none |
| 18 | JSON summary | documented in `--help` | none |
| 19 | Errors | fixed | none |
| 21 | Blank line between files on a terminal | fixed | none |
| 23 | Case-insensitive file systems | a root in another spelling goes to the walk; not tested | — |
| 24 | Build lock | fixed | none |
| 26 | Metadata work per query | not fixed, but `stat` uses short relative paths and changed directories are listed in one batch | — |
| 27 | Posting lists | fixed: shortest first, stop on empty, nothing is read twice | — |
| 28 | Memory of the split search | not fixed | — |

### Common queries that still walk

- `-g 'apps/**'` when a skipped directory such as `apps/web/node_modules` is below. The glob brings it back, and
  ripgrep does search it. `-g 'apps/**/*.ts'`, and `ng grep PATTERN apps`, use the index.
- `-g '*'` and `-g '.*'`, which match `.git`.
- `--hidden`, `--no-ignore`, `-u`, and files as arguments, as before.
- Every query right after an ignore file, a `.git` or a global rule changed, until the background build is done. An
  index that was built while files were created in a directory of the tree is replaced the same way.
- From a subdirectory, when git's global excludes file has a rule with a slash that could match there. Such a rule is
  relative to the current directory. `**/name`, and `a/b` when there is no `a` in the current directory, do not count.

## Decisions that changed

- **16, `--json`.** ripgrep takes the last one of `--json`, `-c`, `-l`, `--count-matches` and `--files`, so `-c --json`
  prints JSON. `ng` does the same. The brief had the counts always win over `--json`.
- **10, rule files.** Their stamps follow symlinks, because ripgrep reads the rules through them.
- **9, more inputs than listed.** `.jj` turns on git rules like `.git` does. A linked worktree has its exclude file in
  the main repository. With a relative `gitdir:`, the rules apply only to a process started in the worktree root.
- **10, change time.** The 2 s rule stays for the modification time. The change time has a limit of 20 ms: no program
  can set it, and the kernel writes it with a tick of at most 10 ms.

## Found on the way

- ripgrep maps files into memory when all arguments are files (at most 10), and then finds a NUL byte in fewer places.
  `ng` reads such a file whole. A file of 256 MiB or more is streamed and can differ in the binary message.
- ripgrep exits with 2 when the filters leave no file to search. So does `ng`.
- ripgrep does not search the file that its output goes to. Neither does `ng`.
- ripgrep is not deterministic for a file with a match before a NUL byte when another file has a line over 64 KiB. How
  much it prints before it stops depends on the buffer of the thread. `ng` has the same library and the same effect.
- The index file has mode 0600. It now covers ignored files like `.env`, and trigrams tell their content.

## Limits

- `ng` never reads stdin. Without a path ripgrep does when stdin is a pipe or a file.
- The exclude file of a nested repository that is deleted during the second that a build takes goes unseen.
- A network file system with a clock that is more than 2 s behind can hide an edit made during a build.
