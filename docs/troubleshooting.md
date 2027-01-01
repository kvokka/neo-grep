---
type: Guide
title: Troubleshooting
description: Check file selection, missing matches, query errors and unexpected index rebuilds.
tags: [troubleshooting, search, file-selection]
---

# Troubleshooting

Start with a file you expect to match. List the files that exact search can see in the current directory.

```sh
ng grep --files .
```

In the [first search](first-search.md), the list includes `./shop.rs`.
If the file appears, check the pattern. Otherwise check the path and ignore rules.

## Missing files

For text and syntax searches, try `--hidden` for a dotfile or `--no-ignore` for an ignored directory.
A glob or file type can also select a file in a directory the search already visits.
Review what those options expose before sharing results with an agent.

Semantic search takes a directory. It includes hidden files and some settings directories such as
`.github` by default. `ng` skips lock files, minified JavaScript, and files larger than 1,000,000 bytes.
It also skips version control directories such as `.git` even with `--hidden`.
Use exact search on a specific file to check its contents.

## A pattern fails

An unmatched opening parenthesis can make a regular expression invalid. Try `-F` to match the exact text.
To keep a shell from expanding a syntax pattern, put it in single quotes.
Check the language with `-l` and use a complete expression as the pattern.
Read the [exit codes](commands.md#exit-codes) before treating empty output as a failed command.

## A query returns nothing

An empty question produces `ng: the query is empty`. Use a nonempty query and a positive result count.
With a count of zero, `ng` skips all results. For a query that starts with a hyphen,
put `--` before the query. A ranking can miss the right passage.
Try a [guessed name](queries.md#from-a-question) or check a known spelling with text search.

## A search walks

Set [NG_TRACE](indexes.md#ng_trace) and check standard error. An explicit file path bypasses the text index.
Flags such as `-L`, `-d` and `--max-filesize` also require a walk.
If the trace keeps showing a walk, check [the cache path](indexes.md#ng_index_dir) and unset
`NG_NO_INDEX`. Even `NG_NO_INDEX=0` skips the index.
After a checksum diagnostic, run `ng index` from the repository root to rebuild.
If the build fails, check read access to the tree and write access to the cache.
