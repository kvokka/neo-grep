# 033. Review of `ng mcp` and resident search

Reviewed `942af3b..34ffcb9` on Linux. Run the following from the repository root as a non-root user. Each case uses
its own temporary tree and index. The numbers below are arguments to `repro.py`. Omit them to run cases 1 through 9.

```sh
mise x -- cargo build --release
mise x -- timeout 30 python experiments/033-astra-review-mcp/repro.py
```

## Reproduced

1. **High. Renaming the server's working directory can hide a replacement file.**
   Run `mise x -- python experiments/033-astra-review-mcp/repro.py 1`.
   Start inside `a`, search `..`, rename `a` to `b`, then create a new `a/file.py`. Searching `..` for `xylophone`
   returns `No matches` repeatedly. A fresh process from `b` returns `a/file.py:1-1` and `1: def xylophone(): pass`.
   [walk.rs](../../src/search/walk.rs#L117) reuses a text index by its file stamp. Its
   [cached prefix](../../src/index.rs#L965) still says `a/`, so [on_disk](../../src/index.rs#L1201) checks the
   stamp of `b/file.py` when validating `a/file.py`. The old, non-racy stamp allows reuse of the wrong terms.

2. **Medium. A search loses results when the semantic index is absent.**
   Run `mise x -- python experiments/033-astra-review-mcp/repro.py 2`.
   With 1,500 lines of `x`, the first answer ends at line 995 of the file with `[cut after 1000 lines: there is more,
   narrow the search]`. Both the fresh CLI and the same server after `ng index` return all 1,507 output lines.
   [Tool::call](../../src/mcp.rs#L164) applies the child output limits to fallback searches. The
   [documented limits](../../README.md#ng-mcp) cover only grep and ast.

3. **Medium. A Unicode definition loses the name score for an identical stem.**
   Run `mise x -- python experiments/033-astra-review-mcp/repro.py 3`.
   Query `kk` against `def KK(): pass` (two U+212A Kelvin signs). The [probe](stem.rs) calls the project's
   [full stemmer](../../src/search/words.rs#L54) and gets `["kk"]` for both inputs. The score is 2.8235020632.
   Expected 5.4735020632, as for `def KK(): pass`. The missing 2.65 is the [definition weight](../../src/search/recipe.rs#L71).
   [start](../../src/search/stem.rs#L34) now retains both letters of a two-letter stem. The
   [byte mask](../../src/search/rank.rs#L556) rejects 0x414 against required 0x800 before the non-ASCII exception.
   The previous filter used zero letters for this stem.

4. **High. A killed child reports success with no matches.**
   Run `mise x -- python experiments/033-astra-review-mcp/repro.py 4`.
   Kill only the test's grep child while it waits for input. The server returns `isError: false` and `No matches`.
   Expected a tool error indicating abnormal termination. [run_child](../../src/mcp.rs#L202) treats a missing
   exit code as success even when the server did not request truncation.

5. **Medium. Invalid request envelopes receive successful responses.**
   Run `mise x -- python experiments/033-astra-review-mcp/repro.py 5`.
   A ping with `jsonrpc: "1.0"`, an object ID or a null ID receives `result: {}`. A scalar `initialize.params`
   produces a successful 2025-11-25 handshake. Expected invalid request or invalid params errors.
   [answer](../../src/mcp.rs#L236) checks only that the method is a string and the ID key exists.
   See [MCP messages](https://modelcontextprotocol.io/specification/2026-07-28/basic#messages).

6. **Medium. The modern protocol accepts incomplete metadata and legacy methods.**
   Run `mise x -- python experiments/033-astra-review-mcp/repro.py 6`.
   `server/discover` declaring 2026-07-28 without `clientCapabilities` succeeds. The
   [required metadata rules](https://modelcontextprotocol.io/specification/2026-07-28/basic#per-request-protocol-fields)
   require `-32602`. With full modern metadata, `ping` returns `{}` and `initialize` silently returns 2025-11-25.
   Those methods were [removed](https://modelcontextprotocol.io/specification/2026-07-28/changelog) from the modern
   revision. Expected method errors for modern requests. [answer](../../src/mcp.rs#L241) checks the version against
   one list, then serves the same methods for every version.

7. **High. A FIFO blocks cancellation and all subsequent requests.**
   Run `mise x -- timeout 5 python experiments/033-astra-review-mcp/repro.py 7`.
   Name an unwritten FIFO as the grep path, cancel request 1, then send discovery request 2. No response arrives
   within one second. Supplying one line to the FIFO releases replies 1 and 2. Expected only reply 2 without
   needing a writer. The [stdio cancellation rules](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/stdio#cancellation)
   forbid further messages for a cancelled request. The [request loop](../../src/mcp.rs#L215) is blocked in
   [child output](../../src/mcp.rs#L195) and [discards notifications](../../src/mcp.rs#L240).

8. **Medium. The limits on grep answers omit diagnostics and UTF-8 expansion.**
   Run `mise x -- python experiments/033-astra-review-mcp/repro.py 8`.
   One matching line containing invalid UTF-8 returns 3,145,777 bytes of decoded text. A directory with unreadable
   files produces 4,602 lines and 1,125,361 bytes. Expected at most 1,000 lines and 1 MiB of text plus a cut notice.
   [run_child](../../src/mcp.rs#L189) drains stderr into an unrestricted vector, then
   [appends it and replaces invalid bytes](../../src/mcp.rs#L206) after limiting raw stdout.

9. **Medium. The resident cache retains entire long queries even on misses.**
   Run `mise x -- python experiments/033-astra-review-mcp/repro.py 9`.
   On a one-file tree the same process used 13,428 KiB RSS after 400 repeats of one 100,002-letter query,
   52,352 KiB after 400 distinct queries of the same length, and 55,204 KiB after 100 short queries.
   Expected the [roughly 1 MB cache](../../src/search/segment.rs#L24) to stay near that budget.
   [definers](../../src/search/segment.rs#L251) copies even absent stems. [forget](../../src/search/segment.rs#L232)
   limits entry count per segment without bounding key bytes. The test stops below the entry limit
   and measures only retention within that limit.

10. **Low. Two new comments only restate their fields.**
    Run `mise x -- git diff 942af3b..34ffcb9 -- src/index.rs src/search/store.rs | mise x -- grep -E '^\+ +/// Of'`.
    The comments [“Of that file.”](../../src/index.rs#L271) and [“Of the file that it is in.”](../../src/search/store.rs#L50)
    give no reason for storing a stamp. [AGENTS.md](../../AGENTS.md#rules) asks comments to give the reason or be omitted.

## Checks without a reproduced defect

- 336 comparisons with fresh CLI calls covered edits, additions, deletions, renames, changed ignores, hidden scopes,
  alternating roots, symlinks, a non-Git tree, rebuilt indexes, damaged text indexes and absent semantic indexes.
  Case 1 separately moves the server's working directory.
- The [published revision](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning) confirms the
  modern handshake was removed. Python MCP SDK 2.3.0 negotiated 2026-07-28 in auto mode and 2025-11-25 in legacy
  mode. Listing tools and calling grep worked in both.
- No flag injection reproduced through a leading dash in the pattern, path, glob, type or language. No separate
  stdout/stderr deadlock reproduced. After 100 truncated grep calls, the server had no child processes left.
- `mise run check` ran 86 tests. The two benchmark-dependent parity tests were ignored by the suite.
