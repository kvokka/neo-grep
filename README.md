# neo-grep

`ng` is one binary that searches a code base in three ways:

| Command | Finds | Stands in for |
| --- | --- | --- |
| `ng grep` | Lines that match a regex or a literal | ripgrep |
| `ng ast` | Code that matches a syntax pattern or rule | ast-grep |
| `ng search` | Code, comments and documentation that answer a question | semble, zvec-grep |

It is written for AI coding agents: every command is a short-lived process, needs no server, and answers in
milliseconds on a repository that has an index. The index is built in the background on first use and is checked
against the disk on every query, so a result never describes a file as it was before your last edit. An agent that takes
its tools from the Model Context Protocol (MCP) can use [`ng mcp`](#ng-mcp) instead.

## Build

You need [mise](https://mise.jdx.dev) and a C compiler.

```bash
mise install               # the Rust toolchain and the tools from mise.toml
mise run fetch-models      # two small model files, bundled into the binary
mise x -- cargo build --release
```

The binary is `target/release/ng`. If the build stops with a message about `models/`, run `mise run fetch-models`.

The C grammars must be compiled with `-fno-strict-aliasing -D__clang__`. `.cargo/config.toml` sets both flags and says
why. If you set `CFLAGS` yourself, add them.

## First search

Run these in a Git repository.

```bash
ng grep 'fn find_root' src
```

```text
src/index.rs:307:pub fn find_root(dir: &Path) -> PathBuf {
```

```bash
ng ast -l rust -p 'pub fn find_root($$$) -> $T { $$$ }' src
```

```text
src/index.rs:307:1: pub fn find_root(dir: &Path) -> PathBuf {
    dir.ancestors().find(|d| d.join(".git").exists()).unwrap_or(dir).to_path_buf()
}
```

```bash
ng search -k 2 'where is the index checked for freshness'
```

Each result is a line `path:start-end`, then the lines with their numbers. The first result has up to 40 lines of
context around the chunk that matched, the second up to 20, the n-th up to 40 / n. A longer chunk is shown whole.

The first query in a repository walks the tree as ripgrep does and starts `ng index` in the background. Later
queries use the index. To build it yourself, run `ng index` in the repository.

## `ng grep`

`ng grep [FLAGS] PATTERN [PATH...]` takes ripgrep's flags with ripgrep's meaning. `ng grep --help` lists the ones
it accepts. A flag that it does not accept is an error, never a silent difference.

For the flags it accepts, the output is the output of `rg -n`: the same lines, the same exit status. Known
differences:

- Line numbers are on by default, also in a pipe. `-N` turns them off.
- With the index, files are printed in path order. ripgrep's order changes from run to run.
- With the index, `--sort modified`, `accessed` and `created` put files with the same time in path order.
- `--json` prints no final `summary` record.
- With no path argument, `ng grep` searches the current directory. It never reads standard input.
- `-a` wins over `-uuu` in either order. In ripgrep the later of the two wins.

## `ng ast`

`ng ast -p PATTERN [-l LANG] [PATH...]` and `ng ast scan --inline-rules YAML [PATH...]` return the matches that
ast-grep 0.51 returns. `--json=stream` prints them in ast-grep's JSON Lines format, byte for byte where ast-grep
itself prints the same twice: it orders two or more metavariables or labels of a match differently from run to run,
`ng ast` orders metavariables by name, and the labels of a rule's `labels` by position.

Known differences:

- Without `--json`, a match is one line `path:line:column: text of the match`. ast-grep prints `path:line:` and the
  whole source line.
- `ng ast` does not rewrite code: `--rewrite` and `-U` are errors.
- Project configuration (`sgconfig.yml`) is not read.
- With `-A`, `-B` or `-C`, a match that ends with a line break prints its real line numbers. ast-grep 0.51 drops
  that line break and numbers the following lines one too low.
- `ng ast scan` exits with 8 when the rule file does not exist (ast-grep: 6) and with 2 when no rule is given
  (ast-grep: 3).

## `ng search`

`ng search [-k K] [--hidden] [--json] QUERY [PATH]` ranks the chunks of all text files under `PATH`: code,
documentation, configuration. The query can be a question, a few keywords or a symbol name. If the query begins
with `-`, put `--` before it.

| Flag | Effect |
| --- | --- |
| `-k K` | Number of results. Default: 5 |
| `--hidden` | Also search every hidden directory. By default only hidden files and a few settings directories such as `.github` are searched |
| `--json` | One JSON object per result: `path`, `start_line`, `end_line`, `score` |

Files larger than 1 MB and lock files are not searched.

## `ng mcp`

`ng mcp` is an MCP server on standard input and output. It needs no configuration: register the command `ng mcp` with
your client. In Claude Code:

```bash
claude mcp add ng -- /path/to/ng mcp
```

Other clients take the same command in their configuration file:

```json
{ "mcpServers": { "ng": { "command": "/path/to/ng", "args": ["mcp"] } } }
```

The server searches the directory that the client starts it in. It has three tools:

| Tool | Arguments | Returns |
| --- | --- | --- |
| `search` | `query`, `path`, `k`, `hidden` | What `ng search` prints |
| `grep` | `pattern`, `path`, `ignore_case`, `fixed_strings`, `word`, `context`, `glob`, `type`, `files_with_matches`, `count`, `multiline`, `hidden`, `max_results` | What `ng grep` prints |
| `ast` | `pattern`, `lang`, `path` | What `ng ast` prints |

Only the first argument of each is required. `grep` and `ast` return at most 1,000 lines and 1 MB, and say so when there is
more. `max_results` of `grep` changes the number of lines. Of their warnings, such as one per unreadable file, the first
16 KB follow the results.

A relative `path` starts at the directory of the server.

`search` runs in the server, which keeps the index open between calls and takes about 50 MB of memory. Every call compares
the index with the disk as the command does, so it sees an edit made a moment before. `grep` and `ast` run as a child
process each, up to four at a time, so a slow one does not hold up the calls after it. A call that the client cancels
(`notifications/cancelled`) ends at once and gets no answer.

## Indexes

`ng` keeps two files per repository in `$XDG_CACHE_HOME/neo-grep` (default `~/.cache/neo-grep`): one for `ng grep`
and `ng ast`, one for `ng search`. Nothing is written into the repository.

The first search with `--hidden`, or in a hidden directory such as `.github`, adds one with the files in hidden
directories, `.git` included. The first search with `-u` or `--no-ignore` adds one with the files in ignored directories
such as `node_modules`. From then on each is rebuilt with the first. Ignored directories with more than 100,000 files or
1 GB in them get no index, and a search with `-u` then walks the tree.

- **Freshness.** Every query compares the size, times and inode of each indexed file and directory with the disk.
  A changed or new file is read directly for that query. A deleted file is dropped. A change of an ignore file
  makes the query walk the tree, and starts a rebuild.
- **Damage.** Every part of an index carries a checksum. If one does not match, the query walks the tree, says so
  on standard error, and starts a rebuild.
- **Repositories only.** The background build starts only in a directory tree that has `.git`. Elsewhere, run
  `ng index` yourself, or `ng` walks the tree on every query.
- **What the index holds.** The index of `ng grep` covers ignored and hidden files in the directories it visits,
  for example `.env`, because `-g` and `-t` can select them. It stores which three-byte sequences each file has,
  not the text, and the file is readable by its owner only.

`ng index [--only text|semantic] [--hidden] [--no-ignore] [DIR]` builds or rebuilds them.

## Environment variables

| Variable | Effect |
| --- | --- |
| `NG_INDEX_DIR` | Directory for index files |
| `NG_AUTO_INDEX=0` | Never start a background build |
| `NG_NO_INDEX` | Ignore the indexes: `ng grep` scans as ripgrep does, `ng search` works in memory |
| `NG_NO_PREFILTER` | `ng ast` parses every file of the language, as ast-grep does |
| `NG_NO_SPLIT` | `ng grep` searches a large file on one thread |
| `NG_TRACE` | Print the time of each stage to standard error |

## Limits

- Built and tested on Linux (aarch64) only.
- File names that are not UTF-8, and a directory that cannot be read, keep a repository from getting an index:
  every query then walks the tree.
- `--no-ignore-vcs`, `--no-ignore-parent`, `-L`, `-d` and `--max-filesize` are not served by the index. They are as fast as
  ripgrep, not faster.
- On Linux `ng` is linked with a static glibc when the build has `libc.a` (Debian and Ubuntu: part of `libc6-dev`, Fedora:
  `glibc-static`). Without it every run takes 1.3 MB more memory and 0.2 ms more time, and a binary built with glibc 2.36
  or later needs that at run time too.
- One named file of more than a few MB takes more CPU time than with ripgrep, which maps it into memory. `ng` searches it on
  several cores, so it still answers faster in most cases. Not with context (`-C`), with `-U` over a line break, and when
  the file is a single line and the pattern has no longest match (`foo\w*`) or `-o` or `-v` is given.
- The binary is about 67 MB: it carries a parser for every language that `ng ast` knows and two model tables.

## Measurements

Every method that was tried, with its numbers against ripgrep, ast-grep, semble and zvec-grep, has an entry in
[experiments/JOURNAL.md](experiments/JOURNAL.md). The details of each are in `experiments/NNN-topic/README.md`.

One binary against all four tools on a quiet machine: [047](experiments/047-final-measurement/README.md), and
[048](experiments/048-named-paths/README.md) for what changed in the exact path after it. A result counts as won only
if its interval over repeats excludes a tie. Not won at that state:

- Accuracy by class on held-out sets: `docs` and `nl-code` are ties with the best other tool, `cross-lang-misc` on one
  pair of sets too. Every held-out set as a whole is won.
- `ng search` as one process per query against a semble that stays in memory: a tie or 1 to 3 ms slower on two of three
  trees. `ng mcp` is the mode to compare with a resident tool, and wins on all three.
- A walk without an index that prints little or nothing: a tie with ripgrep, about 0.7 ms behind on one query.
- A named file of 4 to 200 MB: 1.1 to 2.4 times the CPU time of ripgrep, which maps the file. With `-C2` it is 1.1 to 1.4
  times slower, with `-U` up to 2.6 times: [050](experiments/050-named-files/README.md).
