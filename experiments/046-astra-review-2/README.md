# 046. Review of indexed search and MCP

Reviewed `c977967..5967817` on Linux aarch64 with GCC 15.2, glibc 2.43, ripgrep 16.0.0 and ast-grep 0.51.3.
These findings describe the reviewed head. Some causes predate the diff. Finding numbers are local to 046.

Run from the repository root. [repro.py](repro.py) prints both sides of each comparison. Pass one or more numbers
to select cases. Finding 15 uses a separate Git command. It confines the commands to two CPUs, uses a separate temporary tree and cache per case and
disables background builds. For grep, `index` in the output means that `NG_TRACE` reached `candidates`.
Cases 13 and 14 use sparse files. Case 13 limits the child to 512 MiB of address space and disables core dumps.

```sh
mise x -- cargo build --release
mise x -- python experiments/046-astra-review-2/repro.py
```

## Reproduced

1. **High. An absolute search prints an excluded file after an exclude rule changes.**
   Run `mise x -- python experiments/046-astra-review-2/repro.py 1`.
   With `gitdir: .admin` in the repository and a relative `commondir`, both commands initially find
   `<repo>/foo:1:needle` from the parent directory. Add `foo` to the parent's `.admin/info/exclude`.
   Indexed grep still prints that line and exits 0. Ripgrep prints nothing and exits 1. The same file leaks into
   `--files`. This needs two possible resolutions of the relative Git path. Ripgrep resolves it from the caller.
   [git_rules](../../src/index.rs#L623) checks from the repository and only sets the working-directory flag if that
   copy already has rules. [covers](../../src/index.rs#L1264) then accepts the other working directory.

2. **Medium. Deleting a named directory hides a search error.**
   Run `mise x -- python experiments/046-astra-review-2/repro.py 2`.
   After deleting `gone/`, `ng grep --files gone` exits 1. With `-u needle gone keep`, it prints
   `keep/file:1:needle` and exits 0. Ripgrep reports `gone: No such file or directory` and exits 2 in both
   cases, preserving the match in `keep`. [candidates](../../src/scope.rs#L356) accepts the old directory
   record. [delta_below](../../src/index.rs#L1425) treats a missing start like a deleted descendant.

3. **Medium. Searching in pieces adds a match for a start anchor.**
   Run `mise x -- python experiments/046-astra-review-2/repro.py 3`.
   A line of 1,100,000 bytes precedes `three`. With `-o '\At|e' .`, ng adds `./a:4:t` to ripgrep's four lines.
   With `--count-matches`, ng prints `./a:5`. Ripgrep and `NG_NO_SPLIT=1` print `./a:4`.
   [search_task](../../src/grep.rs#L500) starts a new slice there and
   [Collect::matched](../../src/grep.rs#L915) evaluates the anchor against that buffer.

4. **High. A symlink replacing a settings directory brings files outside the tree into search.**
   Run `mise x -- python experiments/046-astra-review-2/repro.py 4`.
   Move the indexed tree's `.github` away and put a symlink to a sibling directory in its place.
   Both `ng search xylophone` and MCP return `.github/song.py:1-1` and `1: def xylophone(): pass`
   from that sibling. A fresh `NG_NO_INDEX=1` search prints nothing and exits 1.
   [Rules::list](../../src/search/walk.rs#L190) starts a walk at the remembered path. The walker follows a symlink
   at its start even though it skips symlinks encountered below the root.

5. **Medium. Default semantic search can include copies in Claude worktrees.**
   Run `mise x -- python experiments/046-astra-review-2/repro.py 5`.
   With `!.claude/` in `.gitignore`, indexed search returns `.claude/worktrees/b/file.py:1-1` and the definition.
   A fresh walk returns nothing, exit 1. The [walk](../../src/search/walk.rs#L116) excludes that subtree by default.
   The [file table selection](../../src/search/walk.rs#L170) misses this check when the ignore rule makes the
   directory visible to the text index.

6. **High. A regular file replaced by a FIFO blocks resident search, cancellation and shutdown.**
   Run `mise x -- python experiments/046-astra-review-2/repro.py 6`.
   Warm search, replace its hit with an unwritten FIFO, search again, cancel request 2 and send ping 3.
   No reply arrives within a second. The server remains alive after EOF. A writer releases replies `[2, 3]`.
   Expected only reply 3 without a writer. A fresh walk skips the FIFO and exits 1.
   [with_stored](../../src/search/index.rs#L82) ranks old candidates before joining the freshness check.
   [text](../../src/search/index.rs#L245) blocks opening the FIFO before checking its stamp.
   The [MCP input loop](../../src/mcp.rs#L292) runs resident search synchronously.

7. **High. Each cancelled call waiting for a place retains a thread.**
   Run `mise x -- python experiments/046-astra-review-2/repro.py 7`.
   With four blocked grep children the server has nine threads. Queue and cancel 20 more requests. After a ping
   confirms all cancellations were read, there are 29 threads and still four children. Expected nine threads again.
   [run](../../src/mcp.rs#L275) starts a thread per request before waiting for a place. Cancellation only
   removes its map entry. [run_child](../../src/mcp.rs#L216) spawns a process before checking that entry.
   With the first four calls blocked, the number of waiting threads has no bound in the server.

8. **High. A broken output pipe bypasses child cleanup on disconnect.**
   Run `mise x -- python experiments/046-astra-review-2/repro.py 8`.
   Start a grep on an unwritten FIFO, close the client's read end, send a ping and close stdin. After one second the
   server and one child are still alive. Opening the FIFO releases the server with exit 2 and `Broken pipe`.
   Expected it to terminate the child and exit without a writer. The [write error](../../src/mcp.rs#L294)
   returns before the drain on line 298, leaving the scope to wait for the child thread.

9. **Medium. Fallback MCP search still cuts a result at 1 MiB.**
   Run `mise x -- python experiments/046-astra-review-2/repro.py 9`.
   Two files under the individual size limit produce 1,200,057 bytes from the CLI and from MCP after indexing.
   Before indexing MCP returns 1,048,631 bytes including `[cut after 5 lines: there is more, narrow the search]`.
   Expected the same complete text in both states. [Tool::call](../../src/mcp.rs#L185) lifts the line limit for
   search, but [run_child](../../src/mcp.rs#L239) still applies the byte limit for grep and ast.

10. **Medium. JSON scan results omit the replacement for a rule with a fix.**
    Run `mise x -- python experiments/046-astra-review-2/repro.py 10`.
    Both scans match `foo(abc)` and exit 0. After `charCount`, ng goes straight to `language`. Ast-grep includes
    `"replacement":"bar(abc)","replacementOffsets":{"start":13,"end":21}` there on both runs.
    [match_json](../../src/ast.rs#L474) omits both fields. Printing this suggestion requires no source edit.

11. **High. Reusing an existing temporary file can publish a readable private index.**
    Run `mise x -- python experiments/046-astra-review-2/repro.py 11`.
    Pre-create the four temporary files with mode 0644 and rebuild. The resulting `.idx`, `.hidden`, `.ignored`
    and `.hidden.sem` all have mode 0644. Expected 0600, as for new files. This matters in a traversable cache.
    [create_private](../../src/index.rs#L668) supplies the mode only on creation. Truncation and rename keep the
    old permissions, including for the [semantic index](../../src/search/store.rs#L233).

12. **Medium. The rebuild after a dictionary checksum failure keeps the damaged index.**
    Run `mise x -- python experiments/046-astra-review-2/repro.py 12`.
    Flip the last byte of each text index separately. Grep walks and reports `damaged index dictionary`.
    Run the background command synchronously, `ng index <repo> --only text`. The next query gives the same
    warning for each part. Expected a usable index after the rebuild. The [error path](../../src/scope.rs#L336)
    requests no particular part, and [keeps_text](../../src/main.rs#L127) relies on
    [is_current](../../src/index.rs#L674), which checks the file table without reading the dictionary.

13. **High. A malformed sparse index aborts grep before checksum validation.**
    Run `mise x -- python experiments/046-astra-review-2/repro.py 13`.
    Increase the block table's path length and the sparse file length by 1 GiB. For `.idx`, `.hidden` and
    `.ignored`, the intact control succeeds under the same limit. Each damaged case dies by SIGABRT, the first with
    `memory allocation of 1073741834 bytes failed`. Expected an index warning and the matches from a walk, exit 0.
    [open_part](../../src/index.rs#L1198) checks total file size, then [read_section](../../src/index.rs#L316)
    allocates the declared length before checking whether it makes sense for the row count or verifying the checksum.

14. **Low. The documented 1 GB cutoff for ignored directories counts capped sizes.**
    Run `mise x -- python experiments/046-astra-review-2/repro.py 14`.
    With one ignored sparse file of 1 GiB plus one byte, the ignored index has 279 bytes and
    `-u --files .` uses it. The [README](../../README.md#indexes) says the directory gets no index and the query
    walks. Both commands list the correct path. The [size check](../../src/index.rs#L770) uses
    [weight](../../src/index.rs#L941), capped at 4 MiB per file. This test measures the cutoff only.

15. **Low. Two new comments describe fields without explaining why.**
    Run `mise x -- git diff c977967..5967817 -- src | mise x -- grep -E '^\+ +/// (Of the request|Where the next line starts)'`.
    It prints [“Of the request.”](../../src/mcp.rs#L193) and [“Where the next line starts.”](../../src/grep.rs#L1053).
    [AGENTS.md](../../AGENTS.md#rules) calls for the reason to keep a value or no comment.

16. **Medium. A grep child that finishes reading a named pipe reports a tool error.**
    Run `mise x -- python experiments/046-astra-review-2/repro.py 16`.
    Supply `needle` and close the writer. Both grep commands print `1:needle`, but ng also reports
    `Illegal seek` and exits 2. MCP returns the match with `isError: true`. Ripgrep exits 0. Expected a
    successful tool result. The [buffer retention check](../../src/grep.rs#L556) seeks on a nonseekable file.
    This predates the concurrency change and occurs on the walk, independently of cancellation.

## Checks without a reproduced defect

- Ordinary edits to `.gitignore`, `.ignore`, the global excludes file and `.git/info/exclude` agreed with ripgrep.
  Case 1 needs a relative Git directory and a different caller. I also compared hidden and ignored subtrees,
  overlapping and disjoint paths in one and two repositories, symlinks, `..`, Unicode classes, binary data, context and sorted file lists.
- Replacing the magic with `ngidx007` or truncating a single part gave the walk's matches. Two simultaneous text
  builds produced one writer and one lock refusal. With normal EOF in case 7 the server exited.
- In 24 calls cycling through four indexed directories, MCP agreed with a fresh CLI after edits, renames, ignore
  changes and additions. The fresh walks in cases 4 and 5 explicitly bypass both indexes.
- Compared C, C++, C# and header files, including broken syntax, context, notes, labels, severity, files and ignores.
  The JSON difference in case 10 also appeared on C#.
- `mise x -- cargo tree -i cc` showed the grammars and the tree-sitter runtime. On this host GCC preprocessing
  of tree-sitter 0.27.2's `src/lib.c` with and without `-D__clang__` gave identical bytes with `-E -P`.
  The release binary has a 7,192-byte RELR table.

## Unverified concerns and limits

- I ran the compiled [build script](../../build.rs#L21) with simulated `getconf` output. It omitted the linker
  flag for glibc 2.35 and macOS, emitted it for Linux glibc 2.36, and also emitted it for a Linux musl target
  with 2.43 on the host. The test checks flag selection only. I did not reproduce a build or loader failure.
  Clang, native older glibc, musl, macOS and x86-64 were unavailable here.
- I did not reproduce a zombie, a wrong answer caused by simultaneous writers, or a separate failure at the
  100,000-file threshold. I used sparse fixtures for the byte limit and did not generate a tree of that size.
