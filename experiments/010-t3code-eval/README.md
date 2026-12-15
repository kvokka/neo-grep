# 010 — t3code eval harness and competitor baselines

`experiments/bench/t3.py` scores a search tool on the 240 labeled queries of
[005-t3code-evalset](../005-t3code-evalset/README.md) (t3code at `1b86da638c`). Usage is in
[bench/README.md](../bench/README.md#t3code-query-set-t3py). Result files: `bench/results/t3-<tool>-<scope>.json`
(summary, cost, and per query the metrics and the top 10 hits).

## Metrics

| metric | definition |
| --- | --- |
| file level | a target is a file with a relevant span (its highest grade); a hit covers it when the paths are equal |
| span level | a target is a labeled span; a hit covers it when the paths are equal and the line ranges overlap. A hit without lines never counts |
| `ndcg10` | each target earns `grade / log2(rank + 1)` at the first hit that covers it, divided by the ideal order of the grades, capped at 1 |
| `r5`, `r10` | share of the targets (both grades) covered by the top 5, 10 |
| `mrr10`, `s1` | 1 / rank of the first hit that covers any target; whether that is rank 1 |
| `lines top 5`, `lines top 10` | mean number of lines in the returned ranges: what an agent pays for |
| `r100L` | span recall inside the first 100 returned lines; the hit that crosses the budget is cut |
| `cov5` | share of the grade-2 lines that the top 5 returns: an overlap of one line is not the whole answer |

Differences from `bench.py`: gains are graded, and one hit that covers two spans earns both, because 005 nests spans
(a message line inside its function). Overlap alone rewards huge chunks, so read `ndcg10` together with the lines,
or use `r100L`, which needs no second number.

## Baselines (fair scope: no `.repos/`)

| tool | file NDCG@10 | file R@5 | file R@10 | file MRR | file S@1 | span NDCG@10 | span R@5 | span R@10 | span MRR | span S@1 | r100L | cov5 | lines top 5 | lines top 10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ripgrep OR-of-words | .088 | .117 | .129 | .074 | .042 | - | - | - | - | - | - | - | - | - |
| semble 0.9.1, default (code only) | .527 | .570 | .643 | .512 | .425 | .438 | .448 | .495 | .441 | .375 | .470 | .347 | 78 | 158 |
| semble 0.9.1, `--content all` | **.647** | **.704** | **.811** | .620 | .500 | .549 | **.573** | **.650** | .540 | .442 | **.615** | .441 | 74 | 153 |
| zvec-grep 0.3.1, whole entities | .642 | .674 | .716 | **.644** | **.579** | **.569** | **.573** | .614 | **.597** | **.537** | .557 | **.593** | 804 | 1235 |
| zvec-grep 0.3.1, printed lines (`--preview short`, its default) | .642 | .674 | .716 | .644 | .579 | .535 | .534 | .567 | .577 | .525 | .567 | .397 | **36** | **69** |
| semble default, with `.repos/` (its real default scope) | .507 | .548 | .599 | .497 | .421 | .426 | .439 | .471 | .433 | .375 | .455 | .346 | 326 | 940 |

Per class, `file NDCG@10 / span NDCG@10 / span recall@5 / lines in top 5`:

| tool | config-error | cross-lang-misc | docs | nl-code | nl-ident | symbol |
| --- | --- | --- | --- | --- | --- | --- |
| ripgrep | .022 / - | .000 / - | .000 / - | .000 / - | .000 / - | .505 / - |
| semble default | .508 / .318 / .344 / 85 | .462 / .393 / .396 / 78 | .093 / .048 / .037 / 75 | .252 / .161 / .154 / 78 | .954 / .862 / .879 / 77 | .891 / .848 / .875 / 79 |
| semble all | .522 / .332 / .365 / 77 | .595 / .504 / .517 / 76 | .705 / .599 / .708 / 66 | .218 / .150 / .117 / 69 | .954 / .862 / .879 / 77 | .890 / .848 / .850 / 79 |
| zvec-grep entities | .643 / .497 / .531 / 542 | .310 / .268 / .250 / 1180 | .730 / .651 / .692 / 677 | .194 / .150 / .146 / 1329 | .988 / .900 / .854 / 451 | .988 / .946 / .963 / 648 |
| zvec-grep printed | .643 / .383 / .402 / 37 | .310 / .214 / .196 / 36 | .730 / .631 / .667 / 38 | .194 / .140 / .121 / 39 | .988 / .900 / .854 / 38 | .988 / .946 / .963 / 29 |
| semble default + `.repos/` | .483 / .294 / .319 / 87 | .417 / .357 / .362 / 86 | .093 / .048 / .037 / 93 | .186 / .134 / .158 / 128 | .972 / .875 / .879 / 78 | .892 / .850 / .875 / 1486 |

Reading:

1. **The numbers to beat: span NDCG@10 0.569 / file 0.647, at no more than ~75 returned lines in the top 5.**
   semble `all` and zvec-grep tie overall and are strong in different classes.
2. `symbol` and `nl-ident` are nearly solved (file NDCG .89-.99). The headroom is `nl-code` (span NDCG .15 for both
   tools), then `config-error` and `cross-lang-misc`.
3. zvec-grep's entity score is bought with lines: 804 in the top 5 against 74. 7.8% of its top-5 hits are longer than
   200 lines (the longest is 17,383). On what it prints, it drops to .535; in 9 queries it names the right entity but
   prints other lines of it.
4. The ripgrep floor (files by total match count) is close to zero on a repository of this size, although it scores 0.593 on semble's
   small repositories: lock files, patches, generated schemas and 10k-line files win every multi-word query. It says
   nothing about how an agent uses `rg`, which picks one rare word at a time.

### Scope

| tool | default scope on t3code | fair number |
| --- | --- | --- |
| ripgrep | 10,415 files; hidden paths skipped, so neither `.repos/` nor `.github`, `.agents` | fair scope = default. With `--hidden` (10,558 files) the score is identical |
| semble default | 30,251 files, 21,055 of them in `.repos/`; no markdown, yaml, json | the run without `.repos/` (9,196 files) |
| semble all | adds markdown, yaml, toml, xml, patch; **json is in none of its content types** | 9,518 files. The run with `.repos/` (31,813 files) was not made |
| zvec-grep | 9,778 files; hidden paths and some default-ignored dirs skipped, so no `.repos/`, `.github`, `.agents` | default = fair; it cannot find the answers in hidden files unless it indexes with `--hidden` |

The fair scope is a clone without `.repos/` (`t3.py sync`). semble gets no benefit from `.repos/` (-0.02 file NDCG);
nl-code drops most (.252 to .186).

### Cost

| tool | index build | p50 / p95 per query | peak RSS |
| --- | ---: | ---: | ---: |
| ripgrep | none | 86 / 195 ms (process) | 35 MB |
| semble default, fair | 28 s | 45 / 268 ms in process | 2.6 GB |
| semble all, fair | 128 s | 45 / 273 ms in process | 2.6 GB |
| semble default + `.repos/` | 119 s | 98 / 632 ms in process | 5.0 GB |
| zvec-grep | 153 s (from 002, idle machine) | 27 / 53 ms (CLI to daemon) | daemon 1.1 GB; build 2.14 GB (002) |

These runs shared the machine (load average 25-37 on 9 cores), so times are upper bounds and the build times are not
comparable with each other: 001 measured 55 s for the same default build on a quieter machine. Use the 001, 002 and
003 tables for speed. A semble CLI call costs 0.6 s at best and 4.4 s on t3code with `.repos/` (001); the numbers here are in-process
API calls.

## Why they miss

`failures.py` (output in `failures.json`). A miss = no relevant span in the top 10. First cause that applies:

| cause | meaning | semble default | semble all | zvec-grep |
| --- | --- | ---: | ---: | ---: |
| not-indexed | no chunk of any target file | 43 | 4 | 15 |
| wrong-part | right file in the top 10, other lines | 29 | 30 | 15 |
| outranked | the target is at rank 11-100 | 12 | 13 | 16 |
| vocabulary | deeper, target shares at most 1/3 of the query's content words | 12 | 12 | 19 |
| diluted | deeper, although more than 1/3 of the words are there | 5 | 3 | 4 |
| **misses of 240** | | **101** | **62** | **69** |

Misses by class (not-indexed / wrong-part / outranked / vocabulary / diluted):

| class | semble default | semble all | zvec-grep |
| --- | --- | --- | --- |
| config-error | 0 / 12 / 1 / 1 / 1 | 0 / 11 / 2 / 0 / 1 | 2 / 4 / 1 / 0 / 1 |
| cross-lang-misc | 11 / 2 / 2 / 0 / 1 | 4 / 3 / 2 / 0 / 1 | 9 / 3 / 8 / 0 / 1 |
| docs | 32 / 3 / 0 / 0 / 2 | 0 / 5 / 0 / 0 / 0 | 4 / 3 / 0 / 0 / 0 |
| nl-code | 0 / 6 / 9 / 11 / 1 | 0 / 5 / 9 / 12 / 1 | 0 / 3 / 7 / 19 / 2 |
| nl-ident | 0 / 3 / 0 / 0 / 0 | 0 / 3 / 0 / 0 / 0 | 0 / 1 / 0 / 0 / 0 |
| symbol | 0 / 3 / 0 / 0 / 0 | 0 / 3 / 0 / 0 / 0 | 0 / 1 / 0 / 0 / 0 |

1. **Wrong part of the right file** is semble's first cause once docs are indexed (30 of 62). It is worst in files
   that hold many similar small definitions: three of the 11 `config-error` cases want different flags of
   `apps/server/src/cli/config.ts`. semble packs neighbours into anonymous 750-character chunks, and its file
   saturation (0.3 per further chunk of a file) pushes the second chunk of the right file out of the list.
2. **Files that are not indexed.** semble's default loses 43 queries (markdown, yaml, json); `--content all` still has
   no json (`assetlinks.json`, `metadata.json`, `nitro.json`, `.task-cache.json`). zvec-grep loses 15 to hidden files
   (`.github/workflows`, `.agents/skills`, `.pnpmfile.cjs`) and to `apps/web/deps/`.
3. **Vocabulary gap**, all in `nl-code`: the query says "drop leftover per-repository preferences at boot", the code
   says `ProjectSettingsOverrideSweep`. Neither static embedding bridges it; zvec-grep misses 31 of 40, semble 27.
4. **Outranked.** In missed queries 22% of zvec-grep's top 5 are user docs that paraphrase the feature and 14% are
   one- or two-line entities (constants, getters). 19% of all its top-5 hits are one or two lines long. semble:
   docs 11%, tests and evals 6%. Tests, generated files and fixtures are a minor cause for both (9% + 3% and 6% + 3%).
5. **Partly found.** zvec-grep misses at least one of the labeled spans in 46 more queries, semble `all` in 46 too: mostly
   `config-error` (the flag, its env variable and its default sit in different places).

More examples with the wanted and the returned location: `failures.json`.

## Limits

- The set has one annotator and LLM-written queries (005). With 240 queries a difference below about 0.03-0.04 in
  overall NDCG is noise (paired bootstrap in 012); with 40 per class expect about 0.08.
- `outranked` uses the tool's ranking at k = 100. semble's candidate pool grows with k, so a rank there can differ
  from the rank at k = 10.
- The vocabulary/diluted split is a word-overlap heuristic (5-letter prefixes, camelCase split), not a judgement.
- zvec-grep was scored on the index built in 002. Its `main` branch splits identifiers in FTS and is not released.
