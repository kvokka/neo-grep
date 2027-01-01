# Architecture

Search commands share an on-disk index. Each query checks for edits before returning results.
See [the benchmarks](BENCHMARKS.md) for costs and trade-offs.

| Command | Candidate selection | Final step |
| --- | --- | --- |
| `ng grep` | Trigrams from literals that a match must contain | Search with ripgrep's libraries |
| `ng ast` | Trigrams from text that a match must contain | Parse and match with ast-grep's libraries |
| `ng search` | Query terms in an index of chunks | Rank files and then chunks |
| `ng mcp` | Dispatch to a search tool | Return the result over standard output |

## The index and its freshness

The [builder](src/index/build.rs) creates index files with mode `0600`.
The [cache directory](docs/indexes.md#choose-a-private-cache) and lock files can have wider permissions.
Each repository gets its own index. Hidden and ignored directories get separate files on demand with
`--hidden` and `-u`.

Explicit and background builds lock a file named for the repository before changing directories.
With [an empty cache path](docs/indexes.md#ng_index_dir), the lock file stays in the starting directory.
Writers that publish at the repository root also lock the root directory itself.
This protects the same output across launch directories without creating another file.
Other repositories can still build in the same cache. The process holds the locks through the last rename.
An interruption releases the locks.

Each writer creates a private file beside its destination. Before renaming the file over that one output
or removing it after a failure, the writer checks that its device and inode match those of the open file.
The same rule covers the [semantic index](src/search/store.rs) and the empty marker for an oversized
ignored tree. If the [store](src/search/store.rs) can’t prepare segments from the old index, it tries
again from source. It publishes the result once. The [command](src/main.rs) reports each outcome
and runs the semantic build even after a text failure. A storage error leaves the previous output in place. Later builds leave
[interrupted writes](docs/indexes.md#what-stays-on-disk) alone.

The [text index](src/index.rs) uses three structures.

- The [file table](src/index/table.rs) stores the kind, device, inode, size, change time, and modification
  time for each path. It tracks files with ignore rules too.
- The [postings](src/index/postings.rs) list the files that contain each three-byte sequence after case folding.
- The dictionary groups entries into blocks. Opening the index reads the header, small tables, and first entry of
  each block. Queries fetch other blocks with `read_at` and verify checksums as they go.

The [freshness check](src/index/freshness.rs) starts with `stat` calls.

1. A change to an ignore file invalidates the file selection. The query can walk the tree and request a rebuild.
2. For a changed directory, the query lists its contents again and adds new files to the candidates.
3. For a changed file, the query searches the file regardless of its trigrams.
4. Edits near build time can leave identical timestamps. The query checks files with modification times
   within two seconds before the build even when their stamps match.

Without an index, a directory query can start a [background build](src/index/build.rs)
in a Git repository. See [build conditions](docs/indexes.md#when-searches-build).

## `ng grep`

1. The [pattern parser](src/grep/pattern.rs) derives a [literal condition](src/litquery.rs) from the regular expression.
   Russ Cox's trigram approach gives conditions such as `foo AND (bar OR baz)`. A pattern like `.*` keeps all files.
2. The index splits literals into trigrams and combines their postings by intersection and union.
3. The [scope](src/scope.rs) applies file types, globs, and hidden and ignored file rules in ripgrep's order.
4. The [workers](src/grep/worker.rs) run ripgrep's regex engine and searcher on the candidates.
   The [printer](src/grep/printer.rs) formats the matches.
5. The [scheduler](src/grep/schedule.rs) uses up to eight threads.
   It can group up to 16 small files or split a file of at least 1 MiB into [pieces](src/grep/piece.rs)
   of about 60 KiB at line boundaries. Threads preserve path order and release locks before writing.

When the index can't answer, `ng grep` uses ripgrep's walker.
The flags `--no-ignore-vcs`, `--no-ignore-parent`, `-L`, `-d`, and `--max-filesize` force a walk.

An explicit file path bypasses the index. Ripgrep maps files into memory.
Rust requires `unsafe` for that operation, so `ng` reads the bytes.
Plain output supports parallel reads. Context flags use one thread to stream the file.
A match that depends on file boundaries, such as `-U` across a line break, `\A`, or `\z`, can require a full read.

## `ng ast`

The [structural prefilter](src/astquery.rs) extracts the text that a pattern or rule requires.
`useEffect($$$)` requires the literal `useEffect`. Compound rules combine conditions from their parts.

The [structural search](src/ast.rs) selects files by language and checks their bytes before parsing.
A missing literal saves a tree-sitter parse. The ast-grep libraries parse and match the remaining candidates
with the grammars in the binary. The [JSON formatter](src/ast/json.rs) converts matches to records.
The command ignores `sgconfig.yml` and rejects rewrites.

## `ng search`

The [ranking recipe](src/search/recipe.rs) defines weights and limits.
The [build script](build.rs) converts the two static models to tables for use in place inside the binary.

### Building the index

The [chunker](src/search/chunk.rs) groups whole lines around definitions such as functions, classes, or document sections.
It targets up to 750 bytes for code and 500 for Markdown. A long line can exceed the target.

The [encoder](src/search/encode.rs) splits identifiers into words. It keeps stems and joined forms.
`getUserName` yields `get`, `user`, and `name`. Definition names weigh more than comments,
which weigh more than code.

The [store](src/search/store.rs) writes [segments](src/search/segment.rs) with sorted terms in blocks of about 4 KiB.
Each file contributes an [outline](src/search/segment/outline.rs) of definitions and line numbers
and one dense vector from `blink-code-16M-int8`. The index leaves the full source text on disk in the original files.

### Answering a query

1. The [query parser](src/search/rank/query.rs) splits and stems terms as the encoder does.
   It can correct an unknown word when it finds a close match.
   [Guessed names](README.md#guessed-names) add terms at half weight to BM25F, Shimmer, and the query vector, without correction.
   The other features read the question alone. A question with an identifier drops the guesses.
2. [Candidate selection](src/search/rank/candidates.rs) reads blocks for the query terms.
   BM25F scoring selects the top 128 chunks and the top 64 distinct files.
3. The search reads candidate outlines from the index and the text of the top 64 chunks from disk.
   Shimmer scores text by summing sparse table rows for tokens. The query runs without a neural network.
4. The [ranker](src/search/rank.rs) combines 14 features. It uses the best BM25F score and term density. Other features include
   text score, vector similarity, definition names, language, test status, path depth, and path words.
   A query that specifies where to look can disable some features.
5. A symbol query favors the definition over references and the defining file over callers.
   Name matching crosses styles, so `getUser` finds `get_user`.
6. The ranker returns the best chunks from the best files. Result *n* gets up to 40 / *n* lines of context.

For edits since the build, search encodes the changed files at query time and overlays them on the index.
Enough changes trigger a background rebuild.

## `ng mcp`

The [Model Context Protocol server](src/mcp.rs) uses standard input and output.

- [`search::resident`](src/search/mod.rs) tries the semantic index on the input thread.
  `Resident` keeps indexes and parsed tables for up to three recent [scopes](src/search/walk.rs).
  Each includes the directory, repository root and `hidden` setting.
  [Freshness checks](src/search/index.rs) run alongside ranking. An edit makes the query run again with the changes.
- If `resident` returns `None`, the server delegates to `ng search`. Setting `NG_NO_INDEX` to any value makes the child search in memory and prevents automatic builds. This includes `0`. Otherwise the server can use a new index on a later call.
  Fallback searches, `grep` and `ast` share four child slots. Further child calls wait in a queue.
  The default output limits of 1,000 lines or 1 MiB apply to `grep` and `ast`.
- A [cancellation](docs/agents.md#cancel-a-call) removes a queued call or stops a running child by ID and suppresses
  its reply. The input thread writes a direct answer before reading the next message.
  End of input clears the queue and stops the remaining children.

## Correctness checks

Tests and fuzzers compare `ng grep` with ripgrep and `ng ast` with ast-grep using the reference binaries.
Damage or stale data must never change an answer. When a checksum fails or the index can't establish freshness,
the query can fall back to a walk.
