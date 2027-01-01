---
type: Reference
title: Indexes and settings
description: Choose a private cache and control when searches read or build indexes.
tags: [indexing, cache, environment]
---

# Indexes and settings

Choose a private cache before your first search. Indexes can contain data from hidden and ignored files.
An empty `NG_INDEX_DIR` or `XDG_CACHE_HOME` can put indexes and locks inside your working tree.

Verified `2027-01-01T06:33:44Z` on version `0.1.0`.

## Choose a private cache

Start in the [tutorial directory](first-search.md) with `ng` on your path and no `NG_` variables set.
Check that `$HOME` gives an absolute path outside the source tree. Create a new directory that no one else can access.

```sh
mkdir -m 700 "$HOME/ng-cache" && export NG_INDEX_DIR="$HOME/ng-cache"
```

If creation fails, stop. Choose a new name in both places and try again.
Keep this shell open and build both indexes.

```sh
ng index .
```

Check the paths on standard error. Look for a text index (`.idx`) and a semantic index (`.sem`) in the directory
you chose. The lock file (`.lock`) belongs in the same directory. Check that the tutorial directory contains nothing but `shop.rs`.

```sh
NG_AUTO_INDEX=0 NG_TRACE=0 ng grep -F 'charge(' .
NG_NO_INDEX=0 NG_TRACE= ng grep -F 'charge(' .
```

Each command finds two lines and enables tracing, even with `0` or an empty value.
The first prints `index open` on standard error. The second skips the index and prints `walk and search`.
If the first also walks, check for edits near build time. Once the tree settles, run `ng index`
from the root and repeat the first query. Look for `candidates` when the index answers.

## When searches build

- In a Git repository, a directory search can start a background build. The current query can
  walk files or rank passages in memory while the index builds. Outside Git, build explicitly.
- Exact and structural searches share a text index for the repository. Naming a file directly
  bypasses it. Some [options force a walk](troubleshooting.md#a-search-walks).
  The first semantic search can build both indexes. Its semantic index covers the directory you searched.
- Each query checks for edits. It reads changed files and drops deleted files. Changes to ignore rules
  or a failed checksum can trigger a walk and a rebuild. If a build fails, later queries can still walk.
- Run `ng index .` at the root to build both indexes there. It can keep a current text index.
  Omit the path to rebuild the text index at the repository root.

If you see `ng: another process is building the index` on standard error, the command exits with code 0
without waiting or writing an index. This also applies when two directories share the same output.
A background build stops without printing this message and the search continues. The lock file stays after the builder exits.
After an interruption, run the build again. Leave the lock file and any unfamiliar files in place.

## What stays on disk

The text index stores paths, file metadata, and sequences of three bytes. The semantic index stores
passage data, including vectors. Searches read result text from the source files.
Searching hidden or ignored directories can add separate indexes. The extra index for ignored directories
stops at 100,000 files or 1 GiB. If the tree exceeds either limit, the builder writes an empty marker and searches walk the tree.

If a build fails, `ng index` exits with code 2. Check standard error for each outcome.

- Each `written to` line names a replacement that stays in place even if another index fails.
  The semantic build can finish after a text failure. A text failure can skip the hidden and ignored indexes.
  The ignored index also depends on the hidden index when you build both.
- A failed write, flush or rename leaves the previous copy of that index in place.
  If cleanup also fails, the error reports both problems.
- The builder can read the source again if it can’t reuse semantic data.
  After an output error, check space and permissions, then repeat the command.
  To retry one writer, use `ng index --only text` or `ng index --only semantic` with the same directory and flags.

Leave partial files in place during a retry.
An interruption can leave a private file as large as the index beside it.
Each retry uses a new name starting with `.ng-`. The name alone can’t tell you who created a file.
Never use a `.ng-` prefix or `.tmp` suffix alone to decide whether to remove a file or link.

On Linux, [check index recovery](install.md#check-index-recovery) with the disposable installation.
Its `RECOVERY` block tests a failed write to both indexes and an interruption during a semantic write.
Keep the file size limits inside those checks.

After closing agents and stopping searches and builds, you can delete the index and lock files.
Removing the entire cache discards indexes for every project in it. Keep the directory
unless you created it for this purpose. Never delete a source directory that contains cache files.

## Environment variables

Set these in the shell or client that launches `ng`. Changes apply to new processes.
Use `unset` followed by the variable name to restore its default. Changing paths leaves old caches in place.

### NG_INDEX_DIR

`NG_INDEX_DIR` takes precedence over `XDG_CACHE_HOME` and `HOME`. A nonempty relative path starts
in the directory where you run `ng`. The value `0` names a directory called `0`. Launch later searches
from the same place to reuse a relative cache, including a background build.

An empty value gives bare filenames. If you start at the repository root, `ng` writes the lock and indexes there.
From a subdirectory, the lock stays there but a text or combined build writes indexes at the root.
Later searches from that subdirectory look for the index beside the lock. They miss the root index
and can start another build each time. This applies to explicit and automatic builds.
`ng index --only semantic` writes the semantic index in the starting directory.

With `NG_INDEX_DIR` empty, the first `ng index` in a subdirectory can leave a root search walking the tree.
Creating a lock changes its directory. A new lock or a recent Git ignore rule such as `.git/info/exclude`
can leave `ng` unsure which files belonged in the index at build time.
With `NG_TRACE=1`, look for `index open` followed by `walk and search` on standard error.

Semantic search can report `read the semantic index` and then `walk: the text index has no list`.
Publishing the indexes also changes the root directory’s timestamp. Leave time between successive builds.
Waiting alone can’t change the timestamps in that index. Keep the locks and leave the tree unchanged
for more than two seconds. Run `ng index` again from the same subdirectory, then repeat the search
from the root with `NG_AUTO_INDEX=0` and `NG_TRACE=1`. Look for `candidates` after `index open`.

Use `unset NG_INDEX_DIR` to return to the cache under `XDG_CACHE_HOME` or `HOME`.

### XDG_CACHE_HOME

With `NG_INDEX_DIR` unset, this directory path supplies the parent of `neo-grep`.
An empty value selects `./neo-grep` in the launching directory. A relative path such as `0`
selects `./0/neo-grep`. Unset `XDG_CACHE_HOME` to use the home directory.

### `HOME`

With both cache variables unset, `ng` uses `$HOME/.cache/neo-grep`.
An empty or missing `HOME` selects `./.cache/neo-grep`. A value of `0` selects `./0/.cache/neo-grep`.
Restore your original absolute home directory after testing. Git ignore settings can also depend on it.

### NG_AUTO_INDEX

The exact value `0` stops automatic builds. Leave the variable unset or use any other value,
including an empty string or `false`, to keep automatic builds on. Searches can still use existing indexes.
Explicit builds still work.

### NG_NO_INDEX

By default, searches use available indexes. Any value, including an empty string or `0`,
disables index reads and automatic builds during searches, regardless of `NG_AUTO_INDEX`.
Text and syntax searches scan files. Semantic search works in memory.
Explicit builds still work. Unset `NG_NO_INDEX` to use indexes again.

### NG_NO_PREFILTER

By default, structural search skips files that can't match. Any value, including an empty string
or `0`, bypasses the text index and the literal filter for structural search.
It parses selected files of the language. File selection rules still apply.
Unset `NG_NO_PREFILTER` to restore filtering.

### NG_NO_SPLIT

Exact search can split a large file across threads. Any value, including an empty string or `0`,
keeps each file on one thread even with `-j`. Different files can still run in parallel.
Unset `NG_NO_SPLIT` to restore splitting.

### NG_TRACE

By default, `ng` omits timings. Any value, including an empty string or `0`, prints stage timings
in milliseconds on standard error. Use them to [diagnose a walk](troubleshooting.md#a-search-walks).
Unset `NG_TRACE` to turn them off.
