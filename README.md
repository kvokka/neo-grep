# Code search with neo-grep

Use `ng` to search a codebase from a terminal or an AI coding agent. One binary handles three kinds of queries.

| Command | Finds | Reference tool |
| --- | --- | --- |
| `ng grep` | Lines that match a regular expression or literal | `ripgrep` |
| `ng ast` | Code that matches a syntax pattern or rule | `ast-grep` |
| `ng search` | Code, comments, and documentation that answer a question | `semble`, `zvec-grep` |

Each command runs without a server. The first query starts a background index build in a Git repository.
Later queries compare the index with files on disk to pick up edits.
Agents that use the Model Context Protocol (MCP) can call [`ng mcp`](#ng-mcp).

## Build

You need [mise](https://mise.jdx.dev), a C compiler, and `curl`.

```bash
mise install               # the Rust toolchain and the tools from mise.toml
mise run fetch-models      # two small model files, bundled into the binary
mise x -- cargo build --release
```

Find the binary at `target/release/ng`. Add `target/release` to your `PATH` to run the examples.
If the build reports missing files under `models/`, run `mise run fetch-models`.

The C grammars require `-fno-strict-aliasing -D__clang__`. If you set `CFLAGS`, include both flags.
[Cargo configuration](.cargo/config.toml) supplies the defaults and explains why.

## First search

Run these in a Git repository.

```bash
ng grep 'fn find_root' src
```

```text
src/index.rs:195:pub fn find_root(dir: &Path) -> PathBuf {
```

```bash
ng ast -l rust -p 'pub fn find_root($$$) -> $T { $$$ }' src
```

```text
src/index.rs:195:1: pub fn find_root(dir: &Path) -> PathBuf {
    dir.ancestors().find(|d| d.join(".git").exists()).unwrap_or(dir).to_path_buf()
}
```

```bash
ng search -k 2 'where is the index checked for freshness'
```

Each result starts with `path:start-end` and includes numbered lines.
Result *n* gets up to 40 / *n* lines of context. The first two get up to 40 and 20 lines.
A longer match keeps its full chunk.

Run `ng index` to build the index before the first query.

## `ng grep`

Run `ng grep [FLAGS] PATTERN [PATH...]`. See `ng grep --help` for supported ripgrep flags.
An unsupported flag produces an error.

Expect the same lines and exit status as `rg -n`, with these differences from ripgrep.

- Line numbers default to on, even in a pipe. Use `-N` to hide them.
- Indexed searches print files in path order. The order in ripgrep varies between runs.
- The index breaks ties in `--sort modified`, `accessed`, and `created` by path.
- JSON output with `--json` omits the final `summary` record.
- Without a path, `ng grep` searches the current directory. It never reads standard input.
- The `-a` flag takes precedence over `-uuu` in either order. Ripgrep uses the last flag.

## `ng ast`

Run `ng ast -p PATTERN [-l LANG] [PATH...]` for a pattern or `ng ast scan --inline-rules YAML [PATH...]` for rules.
The commands return the matches of ast-grep 0.51. Use `--json=stream` for its JSON Lines format.
When ast-grep varies the order of metavariables or labels, `ng ast` sorts metavariables by name and rule labels by position.

Other differences from ast-grep include the following.

- Plain output shows `path:line:column: text of the match`. The reference tool prints `path:line:` and the whole source line.
- The command rejects `--rewrite` and `-U` and ignores `sgconfig.yml`.
- With `-A`, `-B`, or `-C`, `ng ast` counts a line break at the end of a match.
  Version 0.51 of ast-grep drops that break and undercounts later line numbers by one.
- A missing rule file gives exit code 8 for `ng ast scan` and 6 for ast-grep.
  Omitting the rule gives 2 and 3 respectively.

## `ng search`

Run `ng search [-k K] [--names NAMES] [--hidden] [--json] QUERY [PATH]` to rank chunks of code, documentation, and configuration.
Use a question, keywords, or a symbol name. Put `--` before a query that starts with `-`.

| Flag | Effect |
| --- | --- |
| `-k K` | Return up to `K` results. The default gives five. |
| `--names NAMES` | Add names that the answer probably contains. See [guessed names](#guessed-names). |
| `--hidden` | Include hidden directories. The default includes hidden files and selected directories such as `.github`. |
| `--json` | Print one JSON object per result with `path`, `start_line`, `end_line`, and `score`. |

The search skips lock files and files over 1 MB.

### Guessed names

A question in plain words can miss code that uses other words. Guess 5 to 10 strings that the code might contain,
such as names of types and functions, library calls, settings, or error messages. Pass them in one argument.

```bash
ng search --names 'tokenBucket rateLimiter retryAfter "too many requests"' 'slow down a client that asks too often'
```

A guess counts half as much as a word of the question. Wrong guesses can hide the answer, so leave out names from
another topic. If the question contains an identifier such as `getUser`, the search ignores the guesses.

## `ng mcp`

Register `ng mcp` as an MCP server over standard input and output.
In Claude Code, run the following command with the path to your binary.

```bash
claude mcp add ng -- /path/to/ng mcp
```

For other clients, add the command to their configuration file.

```json
{ "mcpServers": { "ng": { "command": "/path/to/ng", "args": ["mcp"] } } }
```

The server searches its starting directory and resolves relative paths from there.

| Tool | Arguments | Returns |
| --- | --- | --- |
| `search` | `query`, `names`, `path`, `k`, `hidden` | What `ng search` prints |
| `grep` | `pattern`, `path`, `ignore_case`, `fixed_strings`, `word`, `context`, `glob`, `type`, `files_with_matches`, `count`, `multiline`, `hidden`, `max_results` | What `ng grep` prints |
| `ast` | `pattern`, `lang`, `path` | What `ng ast` prints |

Each tool requires its first argument. The rest take defaults.
The `grep` and `ast` tools report truncation at 1,000 lines or 1 MiB. Set `max_results` to change the line limit for `grep`.
The first 16 KiB of warnings follow the results.

The server keeps the search index open between `search` calls and uses about 50 MB of memory.
Each call checks for edits. Up to four child processes handle `grep` and `ast` concurrently.
Cancel a request with `notifications/cancelled` to end the call without a response.

## Indexes

Run `ng index [--only text|semantic] [--hidden] [--no-ignore] [DIR]` to build or rebuild indexes.
Outside a Git repository, run this command yourself. Otherwise each search walks the tree.

The cache directory defaults to `$XDG_CACHE_HOME/neo-grep` or `~/.cache/neo-grep`.
It holds a text index for `ng grep` and `ng ast`, plus a semantic index for `ng search`.
The default setup leaves the repository untouched.

- **Hidden directories.** A search with `--hidden` or inside a hidden directory such as `.github` adds an index for hidden directories, including `.git`.
- **Ignored directories.** A search with `-u` or `--no-ignore` adds an index for directories such as `node_modules`.
  Past 100,000 files or 1 GiB, `ng` skips that index and walks the tree for `-u`.
  Later rebuilds refresh the extra indexes alongside the main index.
- **File contents.** Flags such as `-g` and `-t` can select ignored or hidden files such as `.env` in directories the index visits.
  For exact search, the index stores sequences of three bytes for those files and grants read access to the owner alone.

Each query compares sizes, timestamps, and inodes with the disk.
It reads new and changed files and drops deleted files.
A change to an ignore file triggers a walk and a background rebuild.
A checksum failure triggers the same recovery and a diagnostic on standard error.

## Environment variables

| Variable | Effect |
| --- | --- |
| `NG_INDEX_DIR` | Directory for index files |
| `NG_AUTO_INDEX=0` | Never start a background build |
| `NG_NO_INDEX` | Skip the indexes. Exact search scans files and semantic search works in memory. |
| `NG_NO_PREFILTER` | `ng ast` parses every file of the language, as ast-grep does |
| `NG_NO_SPLIT` | `ng grep` searches a large file on one thread |
| `NG_TRACE` | Print the time of each stage to standard error |

## Limits

- Testing covers Linux on Arm64. A non-UTF-8 path or unreadable directory prevents indexing and forces a walk.
- The flags `--no-ignore-vcs`, `--no-ignore-parent`, `-L`, `-d`, and `--max-filesize` force a walk.
- Linux builds link glibc statically when `libc.a` exists. Install `libc6-dev` on Debian or Ubuntu, or `glibc-static` on Fedora.
  Without it, the measured overhead reached 1.3 MB and 0.2 ms per run.
  Dynamic builds with glibc 2.36 or newer require that version or later at runtime.
- Searching one large file by name costs more CPU time than ripgrep's memory mapping.
  See [the measurements](BENCHMARKS.md) for wall time with context, multiline matches, and long lines,
  including unbounded patterns such as `foo\w*`, `-o`, and `-v`.
- The binary takes about 67 MB, including language parsers and two model tables.

## How it works

Read [the architecture guide](ARCHITECTURE.md) for index freshness, search paths, and the server.

## Measurements

The [benchmark report](BENCHMARKS.md) compares results, speed, and memory use with ripgrep, ast-grep, semble, and zvec-grep.
It records the baseline, trade-offs, and known defects.
Find methods and results in the [experiment journal](experiments/JOURNAL.md).
See `experiments/NNN-topic/README.md` for details.
