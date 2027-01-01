# Code search with neo-grep

![neo-grep](docs/public/mark.svg)

Use `ng` to search a codebase from a terminal or an AI coding agent.
Start with a question when you don’t know the name. Once you find a call,
search for its syntax to skip comments that mention it.

[Install ng](docs/install.md) · [First search](docs/first-search.md) · [User guides](https://kvokka.github.io/neo-grep/)

| Command | Finds | Reference tool |
| --- | --- | --- |
| `ng grep` | Lines that match a regular expression or literal | `ripgrep` |
| `ng ast` | Code that matches a syntax pattern or rule | `ast-grep` |
| `ng search` | Code, comments, and documentation that answer a question | `semble`, `zvec-grep` |

Each command runs without a server. A directory search in a Git repository can start a background build.
[Choose a private cache](docs/indexes.md#choose-a-private-cache) before searching.
Indexes can contain data from ignored files. Empty cache paths can put files in your working tree.
Agents that use the Model Context Protocol (MCP) can call [`ng mcp`](#ng-mcp).

## Build

On Linux, install Git, [mise](https://mise.jdx.dev/getting-started.html), a C compiler, curl, and standard shell utilities including `sha256sum`.
After you trust the checkout, `mise install` supplies Rust, Cargo, and the other tools in `mise.toml`.
Review the checkout before running `mise trust`.
See [installation](docs/install.md) for how to clone the repository and use `ng` outside it.
If a download stops, [check the error and retry](docs/install.md#retry-a-download).

```sh
mise trust
mise install
mise run fetch-models
mise x -- cargo build --locked --release
export PATH="$PWD/target/release:$PATH"
ng --version
```

## Test prerequisites

To run `mise run check`, use an unprivileged Linux account and a temporary filesystem that enforces mode `000`
on files and directories. Install `script` from util-linux on your search path. It must support `-qec`
and have access to a pseudo-terminal. See [how to repeat the checks](engineering/docs/check-review.md#required-checks).

## First search

In an empty directory outside Git, create a Rust file and find the payment call.
The first command overwrites `shop.rs` if it exists.

```sh
cat > shop.rs <<'RUST'
fn checkout() {
    // charge(order) after validation
    charge(order);
}
RUST
ng ast -l rust -p 'charge($A)' shop.rs
```

```text
shop.rs:3:5: charge(order)
```

The pattern matches the call on line 3 and skips the comment. [Compare the three searches](docs/first-search.md)
on the same file or see [commands and exit codes](docs/commands.md).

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
Each result starts with `path:start-end` and includes numbered lines.
Result *n* gets up to 40 / *n* lines of context. A longer match keeps its full chunk.

### Guessed names

A question in plain words can miss code that uses other words. Guess 5 to 10 strings that the code might contain,
such as names of types and functions, library calls, settings, or error messages. Pass them in one argument.

```bash
ng search --names 'tokenBucket rateLimiter retryAfter "too many requests"' 'slow down a client that asks too often'
```

A guess counts half as much as a word of the question. Wrong guesses can hide the answer, so leave out names from
another topic. If the question contains an identifier such as `getUser`, the search ignores the guesses.

## `ng mcp`

[Connect an agent](docs/agents.md) to `ng mcp` over standard input and output.
In Claude Code, run the following command with `ng` on the client’s search path.

```bash
claude mcp add ng -- ng mcp
```

For other clients, add the command to their configuration file.

```json
{ "mcpServers": { "ng": { "command": "ng", "args": ["mcp"] } } }
```

The server resolves relative paths from its starting directory. Clients can also request other paths
that the server can read. Check the [access and cache settings](docs/agents.md) before connecting.

| Tool | Arguments | Returns |
| --- | --- | --- |
| `search` | `query`, `names`, `path`, `k`, `hidden` | What `ng search` prints |
| `grep` | `pattern`, `path`, `ignore_case`, `fixed_strings`, `word`, `context`, `glob`, `type`, `files_with_matches`, `count`, `multiline`, `hidden`, `max_results` | What `ng grep` prints |
| `ast` | `pattern`, `lang`, `path` | What `ng ast` prints |

Each tool requires its first argument. The rest take defaults.
The `grep` and `ast` tools report truncation at 1,000 lines or 1 MiB. Set `max_results` to change the line limit for `grep`.
The first 16 KiB of warnings follow the results.

The server checks for edits on each `search` call. It can answer directly with a usable semantic index
and keeps up to three search scopes open. The directory and the `hidden` setting define a scope.
See [memory use between calls](BENCHMARKS.md#a-tool-that-stays-in-memory).

Without a usable index, `search` runs in a child process. These searches share four slots with `grep` and `ast`.
Set `NG_NO_INDEX` to any value to force this fallback and prevent automatic builds. This includes `0`.

To [cancel a call](docs/agents.md#cancel-a-call), send `notifications/cancelled` with the original ID in
`params.requestId`. If the server processes it while the child call waits or runs, it drops the call without a reply.
A direct search can reply before the server reads the cancellation. Match replies by ID and ignore unwanted results.

## Indexes

Check the [cache location](docs/indexes.md#ng_index_dir) before running
`ng index [--only text|semantic] [--hidden] [--no-ignore] [DIR]`.
Outside Git, run this command yourself to enable index reuse.
The text index serves `ng grep` and `ng ast`. The semantic index serves `ng search`.

- **Hidden directories.** A text or syntax search with `--hidden` or inside a hidden directory such as `.github` can add an index for hidden directories, including `.git`.
- **Ignored directories.** A search with `-u` or `--no-ignore` can add an index for directories such as `node_modules`.
  Past 100,000 files or 1 GiB, `ng` skips that index and walks the tree for `-u`.
  Later rebuilds refresh the extra indexes alongside the main index.
- **File contents.** Flags such as `-g` and `-t` can select ignored or hidden files such as `.env` in directories the index visits.
  For exact search, the index stores sequences of three bytes for those files and grants read access to the owner alone.

Each query compares sizes, timestamps, and inodes with the disk.
It reads new and changed files and drops deleted files.
A change to an ignore file or a checksum failure can trigger a walk and a
[background rebuild](docs/indexes.md#when-searches-build).

## Environment variables

See [settings and defaults](docs/indexes.md#environment-variables) for each variable and the
`XDG_CACHE_HOME` and `HOME` fallbacks. Unset a switch to reset it.
`NG_AUTO_INDEX` checks for the value `0`. Any value, even `0` or an empty string,
enables the other switches.

| Variable | Effect |
| --- | --- |
| `NG_INDEX_DIR` | Directory for indexes and locks. Use a private absolute path. |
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
