# 013 — `ng ast`: structural search that parses only the files that can match

`ng ast` returns what ast-grep 0.51.3 returns. It runs ast-grep's own crates (parser, matcher, rules, suppression
comments), but first derives from the pattern or rule a text condition that every matching file meets, and parses no
other file. ast-grep parses every file of the language first; parsing is 92 % of its CPU time (below).

## Design

1. `src/astquery.rs` turns a pattern or rule into a `Prefilter`: one `LitQuery` over the bytes as they are (`exact`) and
   one over the folded content (`folded`).
2. `folded` goes to the trigram index through `Scope::indexed_past_nul`. Without an index the tree is walked.
3. Each candidate is read and tested in memory: `exact` with `memmem`, then `folded` on a folded copy. Only a survivor is
   parsed and matched, on all cores, the largest file first.
4. `NG_NO_PREFILTER=1` turns 1 to 3 off and parses every file, for a reference result.

For `-p`, the condition also holds the longest text of the pattern (`Pattern::fixed_string`). ast-grep itself drops a file
without that text after the parse, so for `run` this literal is exact by definition, also for an unnamed token.

The crates are pinned to 0.51.3, the version of the installed CLI. 0.51.4 changed the Markdown pattern syntax:
`console.log($$$)` with no language matched 517 paragraphs more on t3code.

## Why each literal is sound

| Literal | Why every match has it | What can go wrong, and what is done |
| --- | --- | --- |
| Named leaf of a pattern (`Effect`, `3`, `größe`) | ast-grep compares its text and no strictness can skip a named goal | `signature` compares no text: no condition |
| Unnamed token of a pattern (`await`, `===`) | `cst` and `smart` (the default) skip no unnamed goal; the other strictnesses can skip it or compare it differently, so there it gives nothing | Only the *kind* is compared, see the three cases below |
| Unnamed token right after `$$$` | none: ast-grep drops these tokens from the pattern | Left out |
| `"text"` with its quotes (JS, TS, TSX) | The text token runs to the first byte that cannot be a part of it | `"text⏎"` parses as the same string, so the end is quote, `\`, CR, LF, NUL or `&` |
| `kind` with a keyword (JS, TS, TSX) | `kind_tokens.py` computes from `grammar.json` the tokens in every production of a kind, aliases included | As for an unnamed token |
| `regex` of a rule | `litquery::from_hir`; the node text is a piece of the file | Same contract as for `ng grep` |
| `has`, `inside`, `precedes`, `follows`, `all` | The related node is in the same file | `stopBy` gives nothing |
| `any` | `Or` of the branches | A branch without a literal makes the whole `Or` empty |
| `not`, `nthChild`, `range`, `matches`, constraints | They only narrow the matches | No condition |

The kind of an unnamed token proves its text in the file except in three cases, each found by a test or in a grammar:

- **The text differs from the kind.** C: `#  define` has the kind `#define`. PHP: `CATCH` has the kind `catch`. So outside
  JS/TS only kinds made of ASCII letters count, and only in the folded condition. `kind_tokens.py` lists all such aliases
  in the bundled grammars: for letters-only kinds the difference is only case.
- **The token is not there at all.** To repair a syntax error tree-sitter inserts a zero-width MISSING node, which
  ast-grep matches by kind. It inserts only a token after which the parser can reduce (`parser.c`,
  `ts_language_has_reduce_action`), so `can_be_missing` looks in the parse tables for such a state after the token (0.1 to
  0.3 ms per token). In TypeScript `new`, `async`, `import`, `export` and `yield` drop out, because each is also an
  expression or an identifier; `await`, `throw`, `catch`, `class`, `interface`, `function` and `===` stay.
- **The index does not know the text.** The trigrams stop at the first NUL byte, as ripgrep does; ast-grep reads on. The
  index now flags such files and `ng ast` always reads them.

### Files that the index did not have

ast-grep, given a language, also reads the hidden files of that language (`.coderabbit.config.ts`), but not hidden
directories: in the `ignore` crate a file type that selects a file overrides the hidden filter. `rg -t ts` does the same,
and `ng grep -t ts` with an index missed such files. The index now lists hidden files in a table of their own, and
`Scope` adds them when a type or a glob selects them. Two more errors of the shared scope code came up: `ng grep X .`
found nothing with an index (the prefix `.` matched no path; fixed), and a positive `-g` glob overrides `.gitignore` in
ripgrep, which the index still cannot follow (not fixed).

## Correctness

- `compare.py` on t3code: 222 queries (17 `sg`, 15 of experiment 005, 190 of the fixture set), 0 differences
  (`results/compare-t3code.tsv`). Compared are exit code, file, range, text, lines, rule and meta-variables, for ast-grep
  and for `ng ast` with the index, without the index and without the prefilter. The run found two real differences on the
  way: the Markdown one above and the hidden files.
- `tests/ast.rs` (in CI): 191 patterns and rules (`tests/fixtures/ast/queries.jsonl`) on a small tree with damaged,
  CRLF, BOM, NUL, Latin-1 and empty files. Output and exit code are equal with the index, without it, and without the
  prefilter, and the counts equal those of ast-grep 0.51.3.
- Fuzzing (`matches_in_damaged_sources_meet_the_condition`): cuts and insertions in 11 sources of 7 languages; each match
  of a pattern and each node with a claimed token must meet the condition. 5,000 rounds in CI, 5,000,000 by hand without a counterexample.
  An earlier long run found a real hole that 188 hand-written queries had missed: the lexer takes a NUL byte for the end of the
  file, so `"effect\0⏎"` matches `"effect"`. It is in the condition and in the test tree now.
  The test is not blind: it fails within seconds when only the closing quote is accepted as the end of a string, and
  when MISSING tokens are trusted.

## Speed

t3code, medians of 10 runs, ast-grep and `ng ast` back to back in one hyperfine run (`003/run.sh`). Other agents kept the
load average of the 9 cores at 12 to 17, so single wall times move; the ratios and the CPU times are what counts.

With a built index (`results/indexed`):

| id | matches | ast-grep wall ms | CPU ms | MiB | ng wall ms | CPU ms | MiB | wall gain | CPU gain | same |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| sg01 | 6 | 1490 | 8841 | 176 | 22 | 57 | 29 | 66.5x | 154.0x | yes |
| sg02 | 60 | 2484 | 15049 | 348 | 130 | 934 | 92 | 19.1x | 16.1x | yes |
| sg03 | 95 | 290 | 2169 | 40 | 113 | 820 | 39 | 2.6x | 2.6x | yes |
| sg04 | 106333 | 1389 | 10391 | 174 | 824 | 5332 | 144 | 1.7x | 1.9x | yes |
| sg05 | 26892 | 1352 | 9852 | 170 | 789 | 6216 | 187 | 1.7x | 1.6x | yes |
| sg06 | 1479 | 1165 | 8840 | 166 | 274 | 2096 | 112 | 4.2x | 4.2x | yes |
| sg07 | 886 | 1277 | 9560 | 175 | 693 | 5452 | 185 | 1.8x | 1.8x | yes |
| sg08 | 9 | 1319 | 10209 | 170 | 36 | 113 | 33 | 36.8x | 90.3x | yes |
| sg09 | 3012 | 1202 | 9120 | 174 | 400 | 3069 | 184 | 3.0x | 3.0x | yes |
| sg10 | 946 | 1281 | 9420 | 174 | 1060 | 5598 | 185 | 1.2x | 1.7x | yes |
| sg11 | 899 | 504 | 2228 | 40 | 302 | 1338 | 38 | 1.7x | 1.7x | yes |
| sg12 | 0 | 2156 | 10502 | 163 | 1743 | 7402 | 139 | 1.2x | 1.4x | yes |
| sg13 | 4489 | 1609 | 12430 | 165 | 565 | 4605 | 171 | 2.8x | 2.7x | yes |
| sg14 | 164 | 1972 | 13519 | 163 | 804 | 5169 | 174 | 2.5x | 2.6x | yes |
| sg15 | 1004 | 2030 | 13062 | 168 | 627 | 4992 | 139 | 3.2x | 2.6x | yes |
| sg16 | 48 | 406 | 2934 | 41 | 45 | 246 | 32 | 9.0x | 11.9x | yes |
| sg17 | 1 | 1922 | 13535 | 158 | 148 | 304 | 41 | 13.0x | 44.6x | yes |

Without an index (`NG_NO_INDEX=1`, `results/no-index`):

| id | matches | ast-grep wall ms | CPU ms | MiB | ng wall ms | CPU ms | MiB | wall gain | CPU gain | same |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| sg01 | 6 | 1736 | 9450 | 168 | 58 | 143 | 28 | 30.0x | 66.0x | yes |
| sg02 | 60 | 2302 | 13617 | 354 | 150 | 926 | 91 | 15.3x | 14.7x | yes |
| sg03 | 95 | 320 | 2128 | 40 | 127 | 801 | 36 | 2.5x | 2.7x | yes |
| sg04 | 106333 | 1530 | 10088 | 168 | 726 | 5180 | 142 | 2.1x | 1.9x | yes |
| sg05 | 26892 | 1492 | 10294 | 179 | 843 | 5907 | 186 | 1.8x | 1.7x | yes |
| sg06 | 1479 | 1343 | 9124 | 173 | 570 | 2590 | 111 | 2.4x | 3.5x | yes |
| sg07 | 886 | 2174 | 9639 | 166 | 1084 | 5300 | 183 | 2.0x | 1.8x | yes |
| sg08 | 9 | 2435 | 10152 | 168 | 72 | 166 | 32 | 33.9x | 61.2x | yes |
| sg09 | 3012 | 1386 | 9605 | 171 | 430 | 2922 | 183 | 3.2x | 3.3x | yes |
| sg10 | 946 | 1318 | 10074 | 168 | 896 | 5972 | 183 | 1.5x | 1.7x | yes |
| sg11 | 899 | 401 | 2200 | 40 | 261 | 1210 | 36 | 1.5x | 1.8x | yes |
| sg12 | 0 | 1567 | 9934 | 164 | 1125 | 7868 | 137 | 1.4x | 1.3x | yes |
| sg13 | 4489 | 2218 | 13056 | 170 | 953 | 5025 | 170 | 2.3x | 2.6x | yes |
| sg14 | 164 | 1699 | 11974 | 169 | 519 | 4192 | 173 | 3.3x | 2.9x | yes |
| sg15 | 1004 | 1941 | 12647 | 170 | 1001 | 5628 | 138 | 1.9x | 2.2x | yes |
| sg16 | 48 | 482 | 3097 | 41 | 69 | 280 | 30 | 6.9x | 11.1x | yes |
| sg17 | 1 | 1848 | 13581 | 162 | 111 | 530 | 48 | 16.6x | 25.6x | yes |

Against the gates:

- At least 20x in wall time on the selective queries: met by sg01 (66x) and sg08 (37x). Not met by sg17 (13x, though 45x
  in CPU time): of its 36 candidates one test file of 747 KB takes about 100 ms to parse on one thread and decides the
  wall time. Not met by sg03, sg06, sg07 and sg12, see below.
- No query is slower than ast-grep; the closest are sg10 and sg12 (1.2x).
- The byte test alone does most of the work, because the parse of the survivors dominates. The index saves the read of
  the other files: 57 ms against 143 ms of CPU on sg01, 22 ms against 58 ms of wall time.
- Memory: 16 to 27 % of ast-grep's on sg01, sg02, sg08 and sg17, but 4 to 10 % more on sg05, sg07, sg09, sg10, sg13 and
  sg14. Likely causes, not measured apart: the largest files are parsed first and so at the same time, and the output is
  kept until the end to print it in path order.

### Why 20 times is out of reach for sg03, sg06, sg07 and sg12

Parsing is the cost: all 76 MB of `.ts` take 8.0 s of CPU to parse and 0.6 s to match `Effect.fail(new $E($$$))`. So the
gain is bounded by the share of the bytes that is still parsed. `measure/` computes it for an oracle that opens only the
files with a match, and for an oracle that parses only the matching top-level statements:

| id | Literals of `ng ast` select | Oracle: files | Oracle: best possible gain | Oracle: top-level statements |
| --- | ---: | ---: | ---: | ---: |
| sg03 | 39.7 % | 14.5 % | 6.9x | 6.8 % |
| sg06 | 25.2 % | 18.3 % | 5.5x | 7.1 % |
| sg07 | 59.6 % | 25.1 % | 4.0x | 12.4 % |
| sg12 | 86.0 % | 0.0 % | no match at all | 0.0 % |

Even a perfect choice of files gives 7x, 5x and 4x on sg03, sg06 and sg07. `$A === $A` matches nothing, but `===` is in
86 % of the bytes, and the condition has no way to say that the two sides are equal.

## Rejected

- **A stored set of node kinds per file.** It costs a parse of every file: 8.7 s of CPU for `.ts` plus 1.3 s to walk the
  trees, against about 3.5 s for the whole `ng index` (6,429 distinct sets in 6,857 files, about 50 bytes each). Share of
  the bytes that is still parsed:

  | Query | Literals | Kind set |
  | --- | ---: | ---: |
  | sg13 `kind: interface_declaration` | 49 % | 44 % |
  | sg12 `$A === $A` | 86 % | 89 % |
  | sg14 `kind: catch_clause` + `has` | 45 % | 17 % |
  | `$F($$$)`, `$A.$B` | 100 % | 99 % |

  The gate was a factor of 2 on the queries without a literal; it is 1.1 and 1.0. It wins 2.5x on `catch_clause` only,
  because `.catch(` is a common method. The keyword table covers the rest for free.
- **The longest text of the pattern as the condition for rules**: unsound, see MISSING and `relaxed`/`signature`.
- **The order or distance of the tokens in the text**: unsound as it stands. ast-grep skips ERROR nodes between two
  tokens of a pattern, and an ERROR node holds any text.
- **A case-sensitive test alone**: the condition from a regex and from PHP keywords is known only up to case.

## Open: one binary with `ng search`

`ng search` and ast-grep want different grammars, and the C symbols of a grammar exist once per binary:

- `tree-sitter` 0.26 and 0.27 cannot be linked together. `ng search` passes its fixture parity test on 0.27.
- `tree-sitter-kotlin-ng` (search) and `tree-sitter-kotlin-sg` (ast-grep) both define `tree_sitter_kotlin`. The linker
  keeps the first one without a word, and `ng ast` then parses Kotlin with the wrong grammar: the rule `kind:
  simple_identifier` is an error (68,740 matches on t3code in ast-grep). Haskell 0.23/0.24 collide in the same way.

Either `ng search` takes ast-grep's grammars (chunk borders in Kotlin, Haskell and PHP can then differ from semble's), or
one side loses these languages. The Kotlin queries of the test fail until that is decided. Branch `t3/ast-on-main` has
the merge with everything else done.

## Next step with numbers

One bit per file, "has no ERROR node", makes the order of the tokens usable: between two neighbouring tokens there can be
only blanks, comments and unnamed tokens. 48 of the 6,858 `.ts` files have an ERROR node. A regex for the neighbouring
tokens selects nearly what the oracle selects: sg07 25.0 % of the bytes (oracle 25.1 %, now 59.6 %), sg10 13.4 % (13.4 %, now
66.9 %), sg14 17.9 % (the kind set: 17.4 %, now 44.5 %). It needs the same parse of every file, in its own index file. Beyond
that only stored trees can skip the parse of files that do match.

## Reproduce

```sh
cargo build --release && (cd ~/proj/work/t3code && ng index)
NG_SG="$PWD/target/release/ng ast" ONLY='^sg' ../003-exact-structural-baselines/run.sh name
./compare.py "$PWD/../../target/release/ng" ~/proj/work/t3code ../003-exact-structural-baselines/queries.tsv \
  ../005-t3code-evalset/structural.jsonl ../../tests/fixtures/ast/queries.jsonl
./kind_tokens.py
./selected.py ~/proj/work/t3code
(cd measure && cargo build --release) && (cd ~/proj/work/t3code && measure-013 ts && measure-013 tsx)
NG_FUZZ_ROUNDS=2000000 cargo test --release damaged
```

`compare.py` ran without the query `meta-root` (`$A`): it prints every node of the corpus.
