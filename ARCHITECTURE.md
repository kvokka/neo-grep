# Architecture

How `ng` answers each kind of query. [BENCHMARKS.md](BENCHMARKS.md) has what this design gains and what it costs.

`ng` has three searches and a server. They share one thing: an index on disk that is checked against the disk before
every answer.

| command | answers like | finds the candidate files by | then |
| --- | --- | --- | --- |
| `ng grep` | ripgrep | trigrams of the literals that a match must contain | searches them with ripgrep's libraries |
| `ng ast` | ast-grep | trigrams of the text that a match must contain | parses them with ast-grep's libraries |
| `ng search` | semble, zvec-grep | terms of the query in an index of chunks | ranks files, then chunks |
| `ng mcp` | – | – | serves the three to an agent |

## The index and its freshness

One index per repository, in `$XDG_CACHE_HOME/neo-grep`, readable by its owner only. Hidden directories and ignored
directories have index files of their own, built when a query first asks for them (`--hidden`, `-u`).

The text index ([src/index.rs](src/index.rs)) holds:

- **A table of files and directories.** For each path a stamp: kind, device, inode, size, change time and
  modification time. Every file that holds ignore rules is recorded too.
- **Trigrams.** For every three bytes that occur, the list of files that have them. Letters are folded to lower case.
- A dictionary that is cut into blocks. On open only the header, the small tables and the first entry of each block
  are read. The rest is fetched with `read_at` when a query needs it. Every part has a checksum.

Before an answer the index is compared with the disk by `stat` alone:

1. A file with ignore rules changed: the list of files is in doubt. The query walks the tree, and a rebuild starts in
   the background.
2. A directory changed: it is listed again, and new files join the candidates.
3. A file changed: it is searched directly, whatever its trigrams say.
4. A file that was modified less than two seconds before the build is not trusted, because a second change can leave
   the same stamp.

The first query in a repository has no index. It walks the tree as ripgrep does and starts the build in the
background. Outside of a repository nothing is built by itself: run `ng index` there.

## `ng grep`

[src/grep.rs](src/grep.rs), [src/litquery.rs](src/litquery.rs), [src/scope.rs](src/scope.rs).

1. **From the pattern to a condition.** The regular expression is parsed, and a condition on literals is derived that
   every matching file meets, such as "has `foo` and (`bar` or `baz`)". This is the construction of Russ Cox for a
   trigram index. A pattern such as `.*` gives no condition, and the index then narrows nothing.
2. **From the condition to candidates.** The literals are cut into trigrams, and their lists of files are intersected
   and united. A rare word leaves a handful of files.
3. **ripgrep's filters from the index.** Types, globs, hidden and ignored files are decided from the table, in
   ripgrep's order of precedence, without a walk.
4. **The search itself.** Trigrams only say that a file can match. The matches come from ripgrep's own crates: the same
   regex engine, searcher and printer. That is why the output is the same.
5. **Parallel work.** Eight threads at most. A file of 1 MiB or more is cut at line ends into pieces of 60 KiB that are
   searched on all cores. Up to sixteen small files are one task. The output is put together in the order of the
   paths, and no thread holds a lock while it writes.

Without an index, or for a query that the index cannot answer, `ng grep` walks the tree with the walker that ripgrep
uses. `--no-ignore-vcs`, `--no-ignore-parent`, `-L`, `-d` and `--max-filesize` always walk.

A file that the user names is searched without the index. ripgrep maps such a file into memory. `ng` reads it, because
a memory map needs `unsafe`: in pieces on several cores when the output is plain, as a stream on one thread for flags
such as context, and whole only when the answer depends on the whole file (`-U` over a line break, `\A`, `\z`).

## `ng ast`

[src/ast.rs](src/ast.rs), [src/astquery.rs](src/astquery.rs).

1. **From the pattern to a text condition.** The named parts that a match must contain are taken from the pattern or
   rule. `useEffect($$$)` can only match a file with the text `useEffect`. A rule gives a condition that is built from
   its parts.
2. **Candidates** from the same trigram index, filtered by language.
3. **The bytes are checked before the parse.** If a file does not contain the text, tree-sitter does not run on it.
4. **Parse and match** are done by ast-grep's own crates, with one set of grammars in the binary. That is why the
   matches and the JSON are the same.

Nearly all of the gain is that most files are never parsed.

`ng ast` does not rewrite code and does not read `sgconfig.yml`.

## `ng search`

[src/search/](src/search). Every weight and constant of the ranking is in
[src/search/recipe.rs](src/search/recipe.rs).

### Building the index

For every file ([chunk.rs](src/search/chunk.rs), [encode.rs](src/search/encode.rs)):

1. **Chunks.** The file is cut along its definitions (a function, a class, a section of a document) into chunks of
   whole lines, 750 bytes at most.
2. **Terms.** Identifiers are split into words (`getUserName` gives `get`, `user`, `name`), words are stemmed, and the
   joined form is kept too.
3. **Fields.** A term counts by where it stands: the name of a definition weighs most, a comment less, code least.
4. **One dense vector per file**, from the static model blink-code-16M-int8, and an outline: the definitions with their
   lines.

The index ([store.rs](src/search/store.rs), [segment.rs](src/search/segment.rs)) has the terms with their lists, the
outlines and the vectors. It has no text. Terms are sorted and cut into blocks of about 4 KB.

### Answering a query

[rank.rs](src/search/rank.rs).

1. **Terms of the query**, split and stemmed in the same way. A word that the index does not know is corrected if a
   near word exists.
2. **BM25F over chunks.** Only the blocks with the terms of the query are read. The result is a pool of the 128 best
   chunks and the 64 best files.
3. **The candidates are read:** their outlines from the index, and from the disk the text of the 64 best chunks.
4. **The text is scored by Shimmer**, a static sparse model: a sum of one row of a table per token. No neural network
   runs at query time.
5. **Files are ranked** by a weighted sum of fourteen properties: the best BM25F score, how dense the terms are, the
   score of the text, how near the vector of the file is to the query, how well the names of its definitions fit the
   query, its language, whether it is a test, the depth and the words of its path, and others. Some of them are
   switched off when the query says where to look.
6. **Rules for a symbol.** When the query is a name, the definition comes first and the file that defines it comes
   before the files that use it. A name in another style is found too: `getUser` finds `get_user`.
7. **The answer.** The best chunks of the best files. The first result is shown with up to 40 lines around the chunk
   that matched, the second with up to 20, the n-th with up to 40 / n.

Both models are tables inside the binary, converted by [build.rs](build.rs) and used in place.

A file that changed since the build is encoded at query time and laid over the index, so the next query shows an
edit. When many files have changed, a rebuild starts in the background.

## `ng mcp`

[src/mcp.rs](src/mcp.rs). A Model Context Protocol server on standard input and output, with the tools `search`,
`grep` and `ast`.

- **`search` runs inside the server.** The server keeps the index files open and their tables parsed between calls,
  for the last three directories. The freshness check runs next to the ranking. If it finds a difference, the result
  is thrown away and the query runs again with the changed files laid over.
- **`grep` and `ast` run as child processes**, four at a time. More calls wait in a queue. A large answer then cannot
  grow the server: it is cut at 1,000 lines or 1 MB, and says so.
- **A call that the client cancels** ends its child process and gets no answer. When the input ends, every child that
  still runs is ended.

## Rules that shape the code

- **No `unsafe`.** So no memory map: files and indexes are read with `read_at`, and the models are part of the binary.
- **The other tool is the oracle.** `ng grep` must print what ripgrep prints, and `ng ast` must find what ast-grep
  finds. Tests and fuzzers compare with the real binaries.
- **A damaged or stale index must not change a result.** Every part is verified when it is read, and a doubt leads to
  a walk.
- **Tiny models only.** Both models are lookups in a table.
