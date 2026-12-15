# 005 — t3code eval set

A labeled query set for measuring code-search accuracy on a large real repository, plus exact-match
and structural checks for result-equality tests.

- Target: `~/proj/work/t3code` at commit `1b86da638c65818b59a5c166a7cd374294b442cd`, read only.
  35,074 tracked files; 24,496 of them are vendored under `.repos/`, the rest (10,578) are the
  product: a TypeScript monorepo with React Native (Swift, Kotlin, C++), Rust and C helpers,
  SQL migrations, GitHub workflows and about 140 markdown documents.
- Files: `queries.jsonl` (240), `exact.jsonl` (30), `structural.jsonl` (15), `validate.py`.
  Sources and generators: `queries_src.py`, `build.py`, `gen_checks.py`, `sample.py`,
  `candidates.txt`.

## Query set

```
{"id", "class", "query", "relevant": [{"path", "start_line", "end_line", "grade"}], "notes"}
```

| class             | count | what it tests |
| ----------------- | ----: | ------------- |
| `nl-code`         |    40 | behaviour described in plain words, no identifier from the target |
| `nl-ident`        |    40 | plain words plus one identifier, as agents write them |
| `symbol`          |    40 | the definition of a named function, class, type or constant |
| `docs`            |    40 | answered by markdown (35) or by a long code comment (5) |
| `config-error`    |    40 | where an error message, env variable, CLI flag, config key, lint message or route is defined; 20 quote the message or name the key, 20 paraphrase it |
| `cross-lang-misc` |    40 | answer in yml, json, sql, sh, ps1, py, c, cpp, rs, kt, swift, zig, qml, graphql, plist, css, js; 4 of them carry typos or abbreviations |

- 392 relevant spans, 294 of them grade 2. Spans per query: 1 span in 133 queries, 2 in 68, 3 in 33, 4 in 6.
- Grade 2 is the answer, grade 1 a clearly useful related location. Every query has a grade-2 span.
- Lines are 1-based and inclusive, counted on `\n` like ripgrep. A span is a whole definition
  (signature to closing brace), a whole markdown section, or the exact lines of a message or key.
  Some definitions are long (up to 615 lines), so score a result as a hit when it overlaps a span,
  not when it lands on `start_line`.
- Grade-2 targets by area: packages 64, apps/server 41, apps/web 33, docs 26, apps/mobile 17,
  apps/mobile-nitro 12, apps/desktop 9, infra 9, .github 8, scripts 8, repository root 6, native 6,
  oxlint plugin 4, evals 3, other 5. Spans cover 264 distinct files.

Run `uv run python validate.py ~/proj/work/t3code` to check paths, ranges, unique ids and print
class counts. Add `--recompute` on a clean checkout of the pinned commit to rerun ripgrep and
ast-grep and compare the expected counts.

## Method

1. **Sampling.** `sample.py` lists the files at the commit, drops vendored code (`.repos/`,
   `vendor/`), generated code (`_generated`, `*.graphql.ts`, `schema/`, `routeTree.gen.ts`,
   files named `generated*`), lock files, minified files, snapshots, `.ndjson` fixtures, i18n
   translation catalogs, binaries and C headers. It groups the rest by their first two path
   components and draws `1.6·√n` files per group with seed 5 (857 candidates). Targets were
   taken from this list in order, skipping files with nothing worth asking about. Docs sections
   were drawn the same way (36 markdown files, seed 5, one section each; 35 used, one was
   already a target). Non-TypeScript files
   came from a separate seeded draw of 60 non-TS files, topped up with files the TypeScript
   targets led to (Swift/Kotlin twins, C++ encoders, SQL migrations for a schema).
2. **Writing.** For each target I read the code, then wrote the query from its meaning. No search
   tool ranked anything before the query text was fixed. `nl-code` queries avoid the target's
   identifiers and, as far as I could, its rare words; a post-check lists the shared words of
   6+ letters per query: 15 queries share none, 12 share one, 12 share two, 1 shares three.
3. **Spans.** `queries_src.py` names each span by a unique anchor string on its first line
   instead of a line number; `build.py` resolves the anchor in `git show <commit>:<path>` and finds
   the end of the block (brace matching that skips strings, comments and regex literals;
   indentation for yml/py; heading level for markdown). A missing or ambiguous anchor stops the
   build. Every resolved span was printed with its first and last line and reviewed; the ones
   the brace matcher could not end (template literals, shell `case` arms, TOML tables) use
   explicit line numbers.
4. **Completeness.** After writing a query I searched the repository with ripgrep for other places
   that answer it: duplicated code in `apps/mobile` and `apps/mobile-nitro`, the same message in
   several validators, docs that describe the code, the env variable behind a CLI flag. Those were
   added as grade 2 when they answer the query and grade 1 when they are related. Where another
   place answers a broader reading, the query was narrowed (for example "web client helper",
   "in the nitro app", "kotlin").

## Exact and structural checks

- `exact.jsonl`: `{"id", "pattern", "flags", "path", "expected_match_lines", "expected_files"}`.
  Computed with `rg --no-config --count <flags> -e <pattern> -- <path>` from the repository root,
  ripgrep 16.0.0. `expected_match_lines` is the sum of the per-file counts (matching lines, not
  matches); `expected_files` is the number of files with a match. Default filters apply:
  `.gitignore` is honoured and hidden paths are skipped, so `.github`, `.agents` and the vendored
  `.repos` are not searched. Mix: 11 regex (one with inline `(?i)`), 9 `-F`, 3 `-F -i`, 2 `-i`,
  3 `-w`, 1 `-w -i`, 1 `-w -F`.
- `structural.jsonl`: `{"id", "lang", "pattern", "path", "expected_matches"}`. Computed with
  `ast-grep run --lang <lang> --pattern <pattern> --json=stream <path>`, ast-grep 0.51.3, counting
  match objects. Languages: ts 10, tsx 3, rust 1, kotlin 1.
- `path` is an extra field the task schema did not list; a check is meaningless without it.

## Known bias and limits

- **LLM-written, by the same reader that chose the answer.** One model (Claude) read each target
  and then wrote the query. Queries lean towards the vocabulary of the code's own comments, which
  favours lexical and embedding search; real agents often ask with less precise or wrong
  vocabulary. `nl-code` reduces this but does not remove it.
- **Single annotator, no adjudication.** Relevance was judged once. Recall of the relevant set
  relies on my ripgrep searches, so a tool may find a correct answer that is not listed, mainly for
  broad `nl-code` queries. Treat precision at 1 as a lower bound and check unlisted top hits by
  hand before calling them wrong.
- **Target distribution.** Sampling by directory with `√n` quotas over-represents small areas
  (docs, native, infra) and under-represents `.tsx` components: only 8 grade-2 spans are in
  `.tsx` files, against 1,753 `.tsx` files in the repo. The comment-answered `docs` queries are
  only 5, because the code base has few comment blocks longer than 8 lines.
- **Typos and abbreviations** are few: 4 queries (xl-005, xl-009 and xl-040 with typos, xl-019
  abbreviated), all in `cross-lang-misc`.
- **Symbol queries** name the symbol exactly; 4 of 40 have two grade-2 definitions (copies in
  the two mobile apps, or in two packages).
- **Excluded locations.** Generated files (`*.graphql.ts`, drizzle `snapshot.json`, i18n
  translation catalogs) and vendored `.repos/` are never relevant, even when they contain the
  queried text. A tool that indexes them is not penalized beyond the rank they take.
- **Pinned commit.** Line numbers are exact only at `1b86da638c`. Re-run `build.py` after moving
  the commit; it fails on anchors that changed.
