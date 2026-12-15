# 026 — The flags that agents pass by habit

`ng grep` now takes ripgrep's common flags, and `ng ast` takes `scan --rule`, `--selector`, `--strictness` and context.
In all comparisons below `ng grep` prints the bytes of ripgrep 16.0.0 and exits with its code. No speed was measured.

## Evidence

| Check | Size | Differences |
| --- | --- | --- |
| `tests/oracle.rs`: argument lists against `rg -n`, each with the index, with `NG_NO_SPLIT` and with `NG_NO_INDEX`. Lists for the index run again with `--sort path`, where the order of the lines counts too | 468 lists, 333 of them for the index | 0 |
| `fuzz.py` of 015 with the new flags: up to 4 random flags per list, files that are big, binary, CRLF or have long lines | 32,400 comparisons, 5,422 answered by the index | 0 |
| `tests/ast.rs` against `ast-grep` 0.51.3: JSON records, context text, exit code | 1,016 argument lists, 919 with matches, each with the index and without | 0 |
| Output to a terminal, `ng grep` against `rg -n` | 10 lists | 0 |

Seeds of the fuzzer, with the rounds of each: 100000, 200000, 300000, 400000 (40), 1000000 to 5000000 in steps of 1000000
(60), 6000000 and 7000000 (40). In the last seven runs about 45 % of the comparisons have output, and about 27 % end with exit code 2. The first four seeds
ran before the fuzzer preferred flags that the index serves.

The fuzzer found no difference, so it led to no fix. That the oracle can fail was checked with four deliberate bugs: the
index keeps its filter for `-v` and `--files-without-match`, `-M` is off by one, `--crlf` ends the separator as usual, and
the files of the index stay in text order. It caught all four.

## Flags of `ng grep`

"Index": the index picks the files, unless another flag or a path needs the walk. "Split": a big file is searched in pieces.

| Flag | Files from | Split | Note |
| --- | --- | --- | --- |
| `-n` | index | on | default; the last of `-n` and `-N` counts |
| `-H`, `-I`, `-0` | index | on | |
| `--no-heading` | index | on | |
| `--heading` | index | off | |
| `--color never`, `auto` | index | on | `auto` is off in a pipe; the split is always off on a terminal |
| `--color always`, `ansi` | index | off | |
| `--colors` | index | on | has an effect with color only |
| `-s`, `-x` | index | on | the last of `-i`, `-S`, `-s` counts, and of `-w`, `-x` |
| `-v` | index, every file is a candidate | on | |
| `-M` | index | on | |
| `--max-columns-preview` | index | off | |
| `-q` | index | on | the search stops at the first match |
| `--files-without-match` | index, every file is a candidate | off | |
| `--passthru` | index, every file is a candidate | off | |
| `--trim`, `-r`, `--vimgrep`, `-b`, `--crlf` | index | off | |
| `--no-messages`, `--line-buffered` | index | on | the second has no effect: the output of a file is written at once |
| `--iglob` | index | on | the index applies the same `Override` as for `-g` |
| `--sort path`, `--sortr path` | index | on | the walk, when it is needed, searches on one thread as ripgrep does |
| `-d`, `-L`, `--no-ignore-vcs`, `--no-ignore-parent`, `--max-filesize` | walk | off | they change which files are searched |

Before this change only these turned the split off: `--json`, `-o`, `--column`, `--count-matches`, `-U`, `-m`, context and
a terminal. They still do. The walk never splits a file.

Also fixed: `-e`, `-r`, `-g` and `--iglob` take a value that starts with `-`, as in `-e -foo`. Colors show on a terminal,
as in ripgrep.

## Flags of ripgrep that stay unsupported

`ng grep` refuses each of them with exit code 2.

| Flag | Why |
| --- | --- |
| `--stats` | cannot be equal: ripgrep counts the files and bytes it read, the index exists to read fewer, and two lines are run times |
| `-P`, `--engine`, `--auto-hybrid-regex`, `--no-pcre2-unicode`, `--pcre2-version` | needs PCRE2, a C library |
| `--sort` and `--sortr` by `modified`, `accessed`, `created` | not asked for; `modified` is the first one to add, because file-listing tools use it |
| `-E` | the index holds the bytes as they are, and only a walk could decode them; rare |
| `-z`, `--pre`, `--pre-glob` | start other programs |
| `-f`, `--in`, `--in0` | patterns and paths from a file: `-e` and arguments do the same |
| `-p` | an alias for `--color always --heading -n` |
| `-G`, `--glob-case-insensitive`, `--sort-files` | other spellings of `-g '!…'`, `--iglob`, `--sort path` |
| `--binary` | part of `-uuu` |
| `--include-zero` | rare |
| `--type-add`, `--type-clear`, `--type-list` | rare: `-g` does the same for one search |
| `--ignore-file`, `--ignore-file-case-insensitive`, `--no-ignore-dot`, `--no-ignore-exclude`, `--no-ignore-files`, `--no-ignore-global`, `--no-require-git`, `--one-file-system` | rare; `--no-ignore`, `--no-ignore-vcs` and `--no-ignore-parent` cover the usual cases |
| `--context-separator`, `--field-context-separator`, `--field-match-separator`, `--path-separator` | the output is for a program that expects the usual form |
| `--null-data`, `--stop-on-nonmatch`, `--max-bytes`, `--no-unicode` | rare, and each changes what matches |
| `--hyperlink-format`, `--hostname-bin` | for people at a terminal |
| `--mmap`, `--block-buffered`, `--dfa-size-limit`, `--regex-size-limit` | tune ripgrep itself |
| `--no-config` | `ng` reads no configuration file |
| `--debug`, `--trace`, `--no-ignore-messages` | messages of ripgrep itself; `NG_TRACE` has those of `ng` |
| `--generate`, `--version` | not a search |
| `--no-hidden`, `--ignore`, `--no-trim` and the other 38 negations | undo a configuration file |

## `ng ast`

- `scan --rule FILE` (`-r`): globs in `files` and `ignores` are relative to the directory of the file, and a rule without an
  id is named after the file, as in ast-grep.
- `run --selector KIND` and `--strictness LEVEL`. The prefilter already knew every strictness.
- `run -A`, `-B`, `-C`: `lines` and `charCount` of the JSON output grow. The text output is then the one that ast-grep
  prints into a pipe. Without context the text format stays `path:line:column: match`. `scan` has no context flags:
  ast-grep's JSON ignores them there, and its text is a drawn report.
- `--rewrite`, `-U` and `--interactive` are refused with a message.

## What does not hold

- `ng grep --json` still lacks ripgrep's last record, and stdin is still not read.
- `--hidden` still walks the tree. Claude Code's Grep tool passes it, so the index does not help there.
- Context text of `ng ast` differs from ast-grep's after a match that ends with a line break, such as a Markdown heading or
  a `#define`. ast-grep drops the line break, so its line numbers are too low from there on. `ng` prints the right ones.
- `ng ast scan` exits with 8 for a rule file that does not exist, ast-grep with 6. Without any rule it is 2 against 3.
- `ng ast` does not read `sgconfig.yml`, so a rule file cannot use the shared rules of a project.
