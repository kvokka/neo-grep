---
type: Guide
title: Choose a search
description: Decide when to use a literal, a pattern, a rule or a question.
tags: [search, patterns, ranking]
---

# Choose a search

Start with what you know. Try each query in the [tutorial directory](first-search.md).

| What you know | What to run |
| --- | --- |
| A spelling, even in a comment | `ng grep -F 'charge(' shop.rs` |
| The syntax of a call | `ng ast -l rust -p 'charge($A)' shop.rs` |
| The job the code does | `ng search -k 1 'where do we charge an order' .` |

Before searching your own repository, [choose a private cache](indexes.md#choose-a-private-cache).
Directory searches can start a background build. Use `ng grep --files .` to check
[which files text search sees](troubleshooting.md#missing-files).

## From ripgrep

A regular expression can find both spellings with and without a space before the opening parenthesis.

```sh
ng grep 'charge\s*\(' shop.rs
```

Both the comment and the call match. Use `-F` for a literal. Line numbers stay on in a pipe.
Pass `-N` to hide them. Without paths, the command searches the current directory.
It never takes the file contents from standard input.

For scripts that read ripgrep JSON, expect one difference in the records.
`ng grep --json` omits the final summary. Indexed results come in path order.
Use ripgrep itself for PCRE2 patterns such as lookaround.

## From ast-grep

Use `$A` for one node and `$$$` for a sequence. If the language varies, omit `-l`
to try each file’s language. To give the check a name and severity, supply a YAML rule.

```sh
ng ast scan --inline-rules '{id: charge, language: Rust, rule: {pattern: "charge($A)"}, severity: warning}' shop.rs
```

The rule finds the call on line 3. A warning leaves the scan successful.
A rule with severity `error` changes the [exit code](commands.md#exit-codes) when it matches.
A scan needs a rule file or inline rules. It ignores `sgconfig.yml`.
For rewrites, use ast-grep itself.

## From a question

A search ranks passages. To help it find code that uses other words, give it names you expect to see.

```sh
ng search -k 1 --names 'charge checkout order' 'where does payment happen' .
```

The first result includes the whole `checkout` function. In a larger tree, try five to ten guesses,
including types, calls, and settings. Each guess gets half the weight of a query term.
Remove guesses that pull results toward another topic. If you include an identifier such as `getUser`
in the query, `ng` ignores guesses.

The [benchmark report](https://github.com/kvokka/neo-grep/blob/main/BENCHMARKS.md)
compares these searches with other tools. Check the workload before using the numbers.
Reading a large file can cost more CPU time than ripgrep’s memory mapping.
