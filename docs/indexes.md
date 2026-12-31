---
type: Reference
title: Indexes and settings
description: Control index builds, cache location and the files each search can read.
tags: [indexing, cache, environment]
---

# Indexes and settings

The first search in a Git repository can start a background build.
To build both indexes in the foreground, run this command at the repository root.

```sh
ng index .
```

Look for the paths on standard error. A current text index can stay in place.
When another process holds the build lock, the command reports that build and exits with code 0.
Outside Git, run the command yourself or let searches walk the directory.

## What stays on disk

The text index records paths, file metadata, and sequences of three bytes.
Both exact and structural search use it. The semantic index records data about passages,
including vectors. Searches read the result text from the source files.

Each query checks for edits. Searches read changed files and leave out deleted files.
When an ignore file changes or an index fails a checksum, a search can walk the tree
and start a new build. See [the search paths](https://github.com/kvokka/neo-grep/blob/main/ARCHITECTURE.md)
for how each command checks candidates.

A text index can hold data from hidden or ignored files in directories the index visits.
Searching hidden directories or turning off ignore rules can add separate indexes.
The extra index for ignored directories stops at 100,000 files or 1 GiB. Larger searches walk the tree.
Keep cache files private. After closing agents and stopping searches and builds, you can remove
the cache to discard indexes. Removing a shared cache discards indexes for every project in it.
The source files stay in place.

## Environment variables

Set these in the shell or client that launches `ng`. A switch that depends on presence
also takes effect with an empty value. Unset it to restore the default.

### NG_INDEX_DIR

Use this variable to choose a different cache directory. Otherwise `ng` uses the `neo-grep`
directory under `XDG_CACHE_HOME`, falling back to `.cache` under `HOME`.

### NG_AUTO_INDEX

Set this to `0` to stop automatic builds. Existing indexes and explicit builds still work.

### NG_NO_INDEX

Set this to skip indexes during searches. Semantic search builds its data in memory.
This setting leaves existing files in place.

### NG_NO_PREFILTER

Set this to make structural search parse all selected files of the language.

### NG_NO_SPLIT

Set this to keep exact search from splitting a large file across threads.

### NG_TRACE

Set this to print stage timings on standard error. Use them to [diagnose a walk](troubleshooting.md).
