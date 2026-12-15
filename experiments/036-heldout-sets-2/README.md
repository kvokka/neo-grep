# 036: a third pair of held-out sets, `gravitino` (Java) and `velox` (C++)

**Tuning sets since [043](../043-tune-gravitino-velox/README.md): `gravitino` and `velox` have had their run, and their queries, labels and failures may be read.** Until then they were held out. This page names no query, only classes and ids.

150 labeled queries each, 25 per class, with the method, the classes, the grades and the format of [025](../025-fair-labels/README.md). The pool was blind and had `ng`, semble default, semble with all content and zvec-grep in it from the start.

1. **On these sets `ng` (recipe 031) ties with the best other tool.** All 300 queries: file NDCG@10 +.023 [-.002, +.048], span +.021 [-.008, +.050], both against zvec-grep. On the four earlier sets it won both by about +.07 ([034](../034-blind-judging/README.md)).
2. **It loses two comparisons, both on `velox` to semble with all content**: `docs` at span level, -.160 [-.282, -.047], which does not rest on a single query, and `config-error` at file level, -.081 [-.170, -.001], which does.
3. **It wins `cross-lang-misc`** at span level, +.055 [+.004, +.107], mostly on `gravitino`. Against semble default and against the lines that zvec-grep prints it wins the span level on both sets.
4. Symbols tie with zvec-grep on both sets and levels, `nl-code` stays near the floor for every tool.
5. **Exact and structural search: the same output on 90 of 90 checks.** `ng grep` takes a third of the wall time and a quarter of the CPU of ripgrep. `ng ast` takes 40% of the wall time and a third of the CPU of ast-grep on `gravitino`, but on `velox` the same wall time and 16% more CPU, with a quarter of the memory.

The referee did not change, tune or debug neo-grep. Binary: `main` at `ba1ee9b`, recipe 031. semble 0.9.1, zvec-grep 0.3.1, ripgrep 16.0, ast-grep 0.51.

## Repositories

| set | repository | commit | stars | tracked files | mostly | also |
| --- | --- | --- | ---: | ---: | --- | --- |
| `gravitino` | [apache/gravitino](https://github.com/apache/gravitino) | `3eaac5d5bb` (2026-12-15) | 3.5k | 10,562 | Java (5,821) | Python 900, SQL 523, JavaScript 333, md 241, Gradle 115, sh 89, Rust 21 |
| `velox` | [velox-foundation/velox](https://github.com/velox-foundation/velox) (was facebookincubator/velox) | `dece0818eb` (2026-12-15) | 4.4k | 7,170 | C++ (3,193 `.cpp`, 2,236 `.h`) | Python 201, rst 169, md and mdx 93, CMake 59, CUDA 78, sh 38 |

Both are Apache-2.0, developed daily, not forks, and neither is among semble's 63 repositories or a dependency of one.

**Why C++:** agents meet C++, C# and Kotlin, and no set had one of them. C# is close to Java, which two sets now cover. In C++ a name has two places, a declaration in the header and a definition in the source, and macros declare options and tests. No earlier set asks a tool to tell these apart.

Not targets: generated and copied code (`velox/external`, the TPC generators, the Arrow writer, Lemire), test data, licences.

## Result

NDCG@10 with all labels. Paired bootstrap over queries, 95%, 100,000 draws. **Won**: the whole interval is above zero, **lost**: below. The best other tool is the one with the highest mean. Every pair of tools: [scores.txt](results/scores.txt).

### File level

| queries | neo-grep | semble default | semble, all content | zvec-grep, entities | zvec-grep, printed | neo-grep minus the best other | |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `gravitino` | **.484** | .385 | .427 | .453 | .453 | +.031 [-.000, +.063] zvec-grep | tie |
| `velox` | .438 | .390 | **.447** | .423 | .423 | -.008 [-.047, +.030] semble-all | tie |
| **both, 300** | **.461** | .388 | .437 | .438 | .438 | +.023 [-.002, +.048] zvec-grep | tie |
| config-error | **.452** | .386 | .431 | .410 | .410 | +.021 [-.046, +.087] semble-all | tie |
| cross-lang-misc | **.129** | .055 | .084 | .046 | .046 | +.046 [-.003, +.097] semble-all | tie |
| docs | .249 | .111 | **.311** | .282 | .282 | -.062 [-.152, +.028] semble-all | tie |
| nl-code | .032 | .045 | **.048** | .037 | .037 | -.016 [-.062, +.024] semble-all | tie |
| nl-ident | **.937** | .848 | .855 | .894 | .894 | +.043 [-.001, +.100] zvec-grep | tie |
| symbol | **.967** | .882 | .892 | .958 | .958 | +.010 [-.013, +.035] zvec-grep | tie |
| `gravitino` config-error | **.522** | .346 | .398 | .467 | .467 | +.054 [-.049, +.173] zvec-grep | tie |
| `gravitino` cross-lang-misc | **.115** | .030 | .041 | .038 | .038 | +.074 [+.013, +.154] semble-all | **won** |
| `gravitino` docs | .296 | .109 | **.305** | .269 | .269 | -.009 [-.111, +.093] semble-all | tie |
| `gravitino` nl-code | .020 | **.036** | .030 | .024 | .024 | -.016 [-.071, +.028] semble | tie |
| `gravitino` nl-ident | **.967** | .915 | .912 | .945 | .945 | +.022 [-.015, +.059] zvec-grep | tie |
| `gravitino` symbol | **.982** | .876 | .876 | .974 | .974 | +.009 [-.004, +.032] zvec-grep | tie |
| `velox` config-error | .383 | .426 | **.464** | .352 | .352 | -.081 [-.170, -.001] semble-all | **lost** |
| `velox` cross-lang-misc | **.144** | .081 | .127 | .054 | .054 | +.017 [-.055, +.081] semble-all | tie |
| `velox` docs | .202 | .112 | **.317** | .296 | .296 | -.115 [-.256, +.033] semble-all | tie |
| `velox` nl-code | .043 | .053 | **.066** | .051 | .051 | -.023 [-.105, +.050] semble-all | tie |
| `velox` nl-ident | **.907** | .781 | .798 | .843 | .843 | +.064 [-.016, +.170] zvec-grep | tie |
| `velox` symbol | **.953** | .889 | .908 | .942 | .942 | +.011 [-.031, +.057] zvec-grep | tie |

### Span level

| queries | neo-grep | semble default | semble, all content | zvec-grep, entities | zvec-grep, printed | neo-grep minus the best other | |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `gravitino` | **.414** | .297 | .315 | .398 | .360 | +.016 [-.022, +.054] zvec-grep | tie |
| `velox` | **.385** | .286 | .336 | .359 | .331 | +.026 [-.017, +.069] zvec-grep | tie |
| **both, 300** | **.400** | .292 | .326 | .379 | .345 | +.021 [-.008, +.050] zvec-grep | tie |
| config-error | **.352** | .276 | .292 | .329 | .266 | +.023 [-.050, +.101] zvec-grep | tie |
| cross-lang-misc | **.127** | .051 | .072 | .043 | .029 | +.055 [+.004, +.107] semble-all | **won** |
| docs | .156 | .089 | **.231** | .159 | .143 | -.074 [-.167, +.016] semble-all | tie |
| nl-code | .024 | .020 | **.027** | .018 | .015 | -.002 [-.032, +.029] semble-all | tie |
| nl-ident | .807 | .581 | .588 | **.809** | .718 | -.002 [-.089, +.088] zvec-grep | tie |
| symbol | **.931** | .734 | .743 | .914 | .902 | +.017 [-.018, +.057] zvec-grep | tie |
| `gravitino` config-error | .380 | .229 | .224 | **.386** | .320 | -.006 [-.098, +.085] zvec-grep | tie |
| `gravitino` cross-lang-misc | **.115** | .030 | .027 | .038 | .025 | +.077 [+.022, +.145] zvec-grep | **won** |
| `gravitino` docs | **.212** | .083 | .201 | .102 | .089 | +.011 [-.119, +.143] semble-all | tie |
| `gravitino` nl-code | .014 | .015 | **.016** | .009 | .004 | -.002 [-.033, +.022] semble-all | tie |
| `gravitino` nl-ident | .806 | .616 | .613 | **.906** | .784 | -.099 [-.213, +.006] zvec-grep | tie |
| `gravitino` symbol | **.957** | .811 | .810 | .949 | .940 | +.008 [-.045, +.075] zvec-grep | tie |
| `velox` config-error | .324 | .322 | **.360** | .272 | .212 | -.037 [-.123, +.052] semble-all | tie |
| `velox` cross-lang-misc | **.139** | .071 | .117 | .048 | .033 | +.022 [-.052, +.089] semble-all | tie |
| `velox` docs | .100 | .095 | **.260** | .216 | .196 | -.160 [-.282, -.047] semble-all | **lost** |
| `velox` nl-code | .035 | .024 | **.037** | .026 | .026 | -.002 [-.054, +.055] semble-all | tie |
| `velox` nl-ident | **.807** | .545 | .563 | .711 | .652 | +.095 [-.026, +.228] zvec-grep | tie |
| `velox` symbol | **.905** | .658 | .676 | .880 | .864 | +.026 [-.020, +.075] zvec-grep | tie |

`semble-all` is semble with all content, `zvec-grep` its whole entities.

### Success at 1, recall and size

| set | metric | neo-grep | semble default | semble, all content | zvec-grep, entities | zvec-grep, printed | neo-grep minus the best other |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| `gravitino` | file S@1 | **.487** | .327 | .360 | .433 | .433 | +.053 [+.000, +.107] tie |
| | span S@1 | **.393** | .247 | .267 | .373 | .353 | +.020 [-.040, +.080] tie |
| | file R@10 | .522 | .461 | **.527** | .506 | .506 | |
| | span R@5 | **.427** | .314 | .325 | .417 | .368 | |
| | r100L | **.429** | .319 | .326 | .376 | .391 | |
| | lines in top 5 | 89 | 92 | 85 | 368 | 40 | |
| `velox` | file S@1 | **.420** | .373 | **.420** | .407 | .407 | +.000 [-.053, +.053] tie |
| | span S@1 | **.373** | .273 | .313 | .353 | .340 | +.020 [-.033, +.073] tie |
| | file R@10 | .499 | .445 | **.528** | .478 | .478 | |
| | span R@5 | **.391** | .293 | .346 | .364 | .334 | |
| | r100L | **.395** | .296 | .357 | .334 | .353 | |
| | lines in top 5 | 95 | 144 | 134 | 394 | 38 | |

### How firm

[check.txt](results/check.txt), 200,000 draws with three seeds. "Single queries": in how many cases the bound reaches zero when one query is left out.

| comparison | | better / worse / equal queries | single queries |
| --- | --- | --- | --- |
| `velox` docs, span, against semble-all | -.160 [-.282, -.047] lost | 1 / 10 / 14 | 0 of 25 |
| `velox` config-error, file, against semble-all | -.081 [-.169, -.001] lost | 6 / 8 / 11 | 7 of 25 |
| `gravitino` cross-lang-misc, file, against semble-all | +.074 [+.013, +.154] won | 6 / 1 / 18 | 0 of 25 |
| `gravitino` cross-lang-misc, span, against zvec-grep | +.077 [+.022, +.145] won | 7 / 0 / 18 | 0 of 25 |
| both cross-lang-misc, span, against semble-all | +.055 [+.005, +.108] won | 11 / 2 / 37 | 6 of 50 |
| `gravitino`, file, against zvec-grep | +.031 [-.000, +.063] tie | 33 / 22 / 95 | - |

With 10,000 draws, as in 034, the last line has its lower bound at +.000 and would count as won. With 200,000 it is -.0004. That is why this round draws more.

**Other labels, the same picture.** With the first labels only, with only the grade 2 of the pool, or without the first labels that the judge refuses, all 300 queries stay a tie at both levels (file +.019 to +.021, span +.019 to +.025). The win of `cross-lang-misc` at span level is a tie in the first two.

## Method

1. **Draw** as in 021: a file uniformly (seed 21), then a place in it, candidates in order, a skip only when there is nothing to ask (constructor, getter, a name like `rows`, a message with ten identical copies, a file copied from elsewhere). 3 of 25 targets of the code classes are tests, 4 of 25 `docs` targets are comments.
   For `velox`, `repos.py` learned where a C++ definition begins and ends. Options are drawn from the `*Config.h` files (9 of 12) and from gflags (3). That pattern was corrected once, before any `velox` query was written.
2. **Queries** from the code, 10 per set with typos, 13 messages and 12 paraphrased options in `config-error`. They were reworded for word overlap only, then committed (`2977a63`) before any search tool ran on the trees. sha256 of `queries.jsonl`: `gravitino` `e0de16ab…`, `velox` `cdc513b8…`.
3. **Further places** with ripgrep: copies and full second answers are grade 2, related places grade 1. In C++ the definition with the body is 2, the bare declaration 1.
4. **Pool.** The whole top 5 of all five outputs, 750 results each per set, **labeled places included**. Overlapping results are one candidate: 3,711. The pool, the brief and the rules of `join` were committed (`022c57e`) before the judging, the verdicts (`835c981`) before the sources were joined.
5. **One form.** Path, lines and the whole definition or section around the result, shuffled within the query. Nothing is cut at a labeled place, unlike 034. A definition over 240 lines shows its best window.
6. **Only what is new counts.** The judge names the lines of the answer. If they touch a first label, nothing is added. 11 of the 85 new labels are in a file that already had one, and each is a definition or passage of its own: the artefact of 034 did not come back.
7. **The judges.** 36 runs of `claude-opus-5-5` at high effort, each with one file of the pool, its repository and [judge.md](judge.md). They saw neither sources nor labels, nor that some places had a label. Their transcripts show that none opened another directory of this project. Two looked into the verdict file of another part, for its form. **None recognised a source.**

| | `gravitino` | `velox` |
| --- | ---: | ---: |
| spans / grade 2, first labels | 245 / 171 | 251 / 175 |
| spans / grade 2, with the pool | 285 / 181 | 296 / 192 |
| files with a span, with the pool | 257 | 250 |
| queries with more than one span, with the pool | 57% | 65% |
| natural-language queries without a word of the target, of 112 | 64 | 64 |

## Calibration of the judges

| best first label in the candidate | now 0 | now 1 | now 2 |
| --- | ---: | ---: | ---: |
| none, 3,489 | 3,405 | 58 | 26 |
| grade 1, 41 | 8 | 18 | 15 |
| grade 2, 181 | 6 | 8 | **167** |

| accepted or not, first labels against the judge | the same | kappa | same grade |
| --- | ---: | ---: | ---: |
| all, 3,711 | 97.4% | .80 | 96.7% |
| `gravitino` / `velox` | 97.5 / 97.2% | .79 / .80 | 97.0 / 96.5% |
| from neo-grep / semble / semble-all / zvec-grep / printed | 95.6 / 97.9 / 97.1 / 96.7 / 96.4% | .83 / .89 / .86 / .86 / .85 | 94.8 / 97.2 / 96.1 / 95.9 / 95.6% |

- The judge accepts 175 of the 181 places with grade 2. The 6 others are a method of a long class or a paragraph of a long page whose whole is the label: a hit there counts for the span score, the judge says it does not answer.
- Most of the disagreement is the 84 accepted candidates without a first label. (The 85th new label lies beside a first label in the same candidate.) Finding them is what the pool is for, so kappa is lower than the .92 of 034, where the earlier labels were already completed.
- **A second judge** read one part of each set again, 210 candidates, and its transcript shows that it did not open the first verdicts: the same grade 210 times. The judgment repeats. It is the same model, so this does not show that it is right.

## What each system brought

Every candidate counts for each system that returned it. "Only it": no other family (neo-grep, semble, zvec-grep) returned it.

| set | system | candidates | hold a first label | new, grade 2 | new, grade 1 | only it |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `gravitino` | neo-grep | 710 | 91 | 6 | 19 | 11 |
| | semble default | 748 | 68 | 1 | 11 | 2 |
| | semble, all content | 748 | 73 | 2 | 10 | 2 |
| | zvec-grep, entities | 707 | 82 | 5 | 14 | 9 |
| | zvec-grep, printed | 707 | 83 | 5 | 15 | 10 |
| `velox` | neo-grep | 711 | 100 | 8 | 19 | 6 |
| | semble default | 750 | 77 | 7 | 9 | 4 |
| | semble, all content | 750 | 87 | 12 | 16 | 7 |
| | zvec-grep, entities | 717 | 92 | 12 | 11 | 6 |
| | zvec-grep, printed | 717 | 92 | 12 | 12 | 7 |

| file / span NDCG@10, all 300 | first labels | with the pool |
| --- | --- | --- |
| neo-grep | .446 / .395 | .461 / .400 |
| semble default | .382 / .289 | .388 / .292 |
| semble, all content | .419 / .318 | .437 / .326 |
| zvec-grep, entities | .425 / .371 | .438 / .379 |
| zvec-grep, printed | .425 / .342 | .438 / .345 |

## Exact and structural search

30 ripgrep and 15 ast-grep checks per set, written before any `ng` run there. Run by [023](../023-heldout-exact/README.md)'s `run.py`, which now records peak RSS: the fastest of three runs, back to back, text index built before, load 5 to 10 on 9 cores. Per check: [results-023.tsv](results-023.tsv).

| | checks | same output | wall lower | CPU lower | RSS lower | total wall | total CPU | largest RSS |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |
| `ng grep` against ripgrep, `gravitino` | 30 | 30 | 29 | 27 | 30 | 384 to 143 ms | 1,218 to 328 ms | 26 to 25 MB |
| `ng grep` against ripgrep, `velox` | 30 | 30 | 30 | 30 | 30 | 338 to 97 ms | 846 to 193 ms | 27 to 23 MB |
| `ng ast` against ast-grep, `gravitino` | 15 | 15 | 15 | 15 | 13 | 2,224 to 883 ms | 18,354 to 6,440 ms | 48 to 47 MB |
| `ng ast` against ast-grep, `velox` | 15 | 15 | 9 | 7 | 15 | 4,944 to 4,863 ms | 28,287 to 32,843 ms | 615 to 141 MB |

On `velox` six of the 15 structural checks take `ng ast` longer, the worst, over the whole C++ tree, 1,919 against 1,408 ms. No earlier set had C++. The one `ng grep` check that is slower is `gravitino-ex-16`, 19.4 against 17.3 ms.

### Cost of semantic search

| system | set | index, wall | index, CPU | index, peak RSS | on disk | query p50 / p95 | RSS while querying |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| neo-grep | `gravitino` | 1.9 s | 11.2 s | 204 MB | 46 MB | 7.5 / 12.1 ms | 170 MB, with the index build |
| | `velox` | 4.1 s | 29.4 s | 231 MB | 48 MB | 6.2 / 8.3 ms | 195 MB, with the index build |
| semble default | `gravitino` | 11.6 s | - | 1,643 MB | in memory | 8.2 / 112.7 ms | 1,643 MB |
| | `velox` | 24.6 s | - | 2,093 MB | in memory | 10.2 / 103.1 ms | 2,093 MB |
| semble, all content | `gravitino` | 10.4 s | - | 1,805 MB | in memory | 6.8 / 103.0 ms | 1,805 MB |
| | `velox` | 22.0 s | - | 2,184 MB | in memory | 16.8 / 125.6 ms | 2,184 MB |
| zvec-grep | `gravitino` | 142.1 s | 301.8 s | 2,352 MB | 1.1 GB | 29.6 / 45.5 ms | daemon 896 MB |
| | `velox` | 120.8 s | 244.3 s | 1,878 MB | 724 MB | 40.0 / 60.6 ms | daemon 1,365 MB |

A by-product, not a speed claim: one run each on a shared machine. neo-grep and zvec-grep start a process per query, semble runs in process.

## Limits

1. **One model wrote the queries, the first labels and the verdicts.** The judges were separate runs without the labels, but they share its errors. No person checked a label.
2. **Only the top 5 is judged, NDCG looks at 10.** Unlabeled places at rank 6 to 10 count as wrong, for every tool. A later recipe has results that nobody judged: its score is a lower bound until they go through the same pool.
3. **25 queries per class and set.** One class on one set is known to about ±.1, one set to ±.04, both to ±.025. A tie here is not proof of equality. 42 comparisons at 95% and no correction: about two of them fall outside zero by chance alone, and there are five, three of them about `cross-lang-misc`.
4. **Many queries are out of reach.** For 41 queries of `gravitino` and 51 of `velox` no tool has a labeled file in its top 10, most of them in `nl-code` and `cross-lang-misc`. These queries avoid the words of the target on purpose. They pull every mean down and every difference towards zero.
5. **Do not read the gap to the earlier sets as a regression or as overfitting.** The recipe is the same, but the repositories, the languages and the author's session differ. It can be either of them or the draw.
6. **Grade 1 is soft**: the judge keeps it for 18 of 41, raises 15 and drops 8.
7. **A hit anywhere in a labeled definition counts**, as in 021 and 025, also when the lines shown do not answer. It favours long results, and a pool candidate is judged as the whole definition, not as the lines that a tool showed. `r100L` above is the check: there neo-grep leads on both sets.
8. **Hidden files.** zvec-grep skips them by default. Four targets of `velox` are in `.github/`, `.claude/` or a dot file, one in `docs` and three in `cross-lang-misc`.
9. semble reads no json and no file over 1 MB. ripgrep by number of matches, a baseline of 021 and 025, was not run: it was not asked for.
10. **Blind to the source, not to the form.** A whole definition hides the cut, but a path can still hint: semble default has no documents. The judges worked inside this project and could know its name.
11. The referee read the READMEs of 021, 025 and 034, and by accident the journal entry of 035. It saw neo-grep's means with the first labels before the judging, and no label changed after that.

## Files

From this directory, with `P="mise x -- uv run --project ../bench --with numpy python"`.

| file | what |
| --- | --- |
| `gravitino/`, `velox/` | `queries.jsonl` (first labels), `queries-fair.jsonl` (with the pool, `by: pool-036`; the harness uses it), `exact.jsonl`, `structural.jsonl` |
| `queries_gravitino.txt`, `queries_velox.txt` | the hand-written source, resolved by 021's `build.py` |
| `run.sh`, `results/<tool>-<set>.json` | the runs, scored with all labels |
| `$P pool.py build` / `join` / `selftest` | the pool into `_cache/036`; verdicts to labels, `pooled_<set>.jsonl` (every candidate with sources and grade) and [join.txt](results/join.txt) |
| `judge.md`, `verdicts/`, `verdicts-again/` | the brief, one line per candidate, the second judge |
| `$P scores.py`, `$P check.py` | [scores.txt](results/scores.txt), [check.txt](results/check.txt) |

A frozen recipe is run with `NG_BIN=<ng> mise x -- uv run t3.py run neo-grep --scope gravitino` (and `velox`) from `experiments/bench`. Its unjudged results are those that touch neither a label nor a candidate of `pooled_<set>.jsonl`.
