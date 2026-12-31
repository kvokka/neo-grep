---
type: Reference
title: Commands and exit codes
description: Choose a command, interpret its output and handle a search that returns nothing.
tags: [cli, output, exit-codes]
---

# Commands and exit codes

Run `ng --help` to list commands. Add `--help` after a command for its arguments and defaults.

| Command | Result |
| --- | --- |
| `ng grep` | Matching lines, with line numbers by default |
| `ng ast` or `ng ast run` | The path, line, column and text of each syntax match |
| `ng ast scan` | Matches of rules from a file or inline YAML |
| `ng search` | Ranked passages with paths and line ranges |
| `ng index` | [Cache files](indexes.md) and their paths on standard error |
| `ng mcp` | A [Model Context Protocol server](agents.md) on standard input and output |

## Machine output

Each search command can print JSON Lines with one object per line.
Use the [shop example](first-search.md) to compare their records.

| Command | What to read |
| --- | --- |
| `ng grep --json charge shop.rs` | The event type and its data, including matches and their line numbers |
| `ng ast --json=stream -l rust -p 'charge($A)' shop.rs` | The matched text, zero-based range and the value of `A` under `metaVariables.single` |
| `ng search --json -k 1 'where do we charge an order' .` | The path, inclusive `start_line` and `end_line` starting at one, and a ranking score |

Semantic search returns up to five results by default. Use the score to compare results of one query.
Read the source at the reported range to see the code.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | A match, a successful scan, or successful completion of another command |
| 1 | No search result, or a scan that found a rule violation with severity `error` |
| 2 | An argument or execution error, including a scan without a rule |
| 8 | A pattern or rule that the structural search couldn’t load, including a missing rule file |

In scripts, a quiet text search with `-q` can succeed on a match despite a read error.
A syntax pattern with an explicit language can parse with errors. If it finds nothing,
the command can warn on standard error and return 0.
Check the diagnostic before you [change the search](troubleshooting.md).
