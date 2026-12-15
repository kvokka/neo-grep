# 042: a fourth pair of held-out sets, `orchard` (C#) and `flow` (PHP), 210 queries each

**Held out. Do not open the queries, the pools or the verdicts of this directory to design, tune or debug a feature, and do not look up single failures. A frozen recipe gets one run.** This page names no query, only classes and ids.

210 labeled queries each, 35 per class, with the method of [036](../036-heldout-sets-2/README.md): the classes, the grades, the format, the brief of the judges and the rules of the pool are the same. A set of 210 knows its file score to about ±.03, 036 with 150 to ±.04.

1. **`ng` (recipe 040) wins both sets and the pair.** All 420 queries, against semble with all content: file NDCG@10 +.045 [+.023, +.067], span +.092 [+.065, +.120].
2. **`orchard` is firm, `flow` is not.** `orchard` +.051 [+.022, +.082] file and +.112 [+.073, +.153] span hold with every set of labels tried. `flow` +.038 [+.006, +.070] and +.048 [+.005, +.092] become ties with the first labels only, and also without the tests that the judge accepted as an answer to a class name ([how firm](#how-firm)).
3. **The wins come from names.** `nl-ident` +.089 [+.030, +.153] and `symbol` +.080 [+.031, +.137] file. `config-error` wins at file level by a hair (+.057 [+.002, +.113]), and that rests on single queries.
4. **No lead without a name in the query.** `docs`, `cross-lang-misc` and `nl-code` tie with semble with all content on the pair, at both levels. `orchard` `nl-code` at file level is lost, -.025 [-.056, -.001], on seven queries that differ at all.
5. **Exact and structural search: the same output on 90 of 90 checks.** `ng grep` takes half the wall time and 29% of the CPU of ripgrep, `ng ast` 48% of the wall time and 37% of the CPU of ast-grep. One kind of C# query is slower, by about 30% in wall time and CPU.

The referee did not change, tune or debug neo-grep. Binary: `main` at `a3d3a15`, recipe 040, one binary for the whole round (sha256 `5bdbaec4…`). semble 0.9.1, zvec-grep 0.3.1, ripgrep 16.0, ast-grep 0.51.

## Repositories

| set | repository | commit | stars | tracked files | mostly | also |
| --- | --- | --- | ---: | ---: | --- | --- |
| `orchard` | [OrchardCMS/OrchardCore](https://github.com/OrchardCMS/OrchardCore) | `382bc1cb20` (2026-12-15) | 8.2k | 13,482 | C# (6,810) | Razor 2,209, JavaScript 975, TypeScript 544, md 403, csproj 267, json 407, SCSS 218, Vue 77 |
| `flow` | [flow-php/flow](https://github.com/flow-php/flow) | `cf6b313abe` (2026-12-15) | 0.9k | 8,858 | PHP (6,803) | md 617, yaml 197, phpt 126, Rust 97, Twig 75, JavaScript 49, Python, Terraform |

OrchardCore is BSD-3-Clause, flow is MIT. Both are developed daily, not forks, and neither is among semble's 63 repositories or a dependency of one.

**Why C# and PHP.** Of the six candidates these two are in the top ten languages of GitHub and near the top of the Stack Overflow survey; Kotlin, Ruby, Swift and Scala are not. That is from memory, not looked up for this round. Agents that work on business software meet C# and PHP first.

Looked at and not taken: Sylius (PHP, its documentation is mostly one README copied per package), shopware (PHP, 31,404 files, 7,726 of them changelog snippets), filament (PHP, needs Laravel, which is in semble's benchmark), symfony/ai (PHP, young and smaller, 5,169 files).

Not targets: generated code (the protobuf and Thrift classes of `flow`), built and vendored assets (`wwwroot/`, `Assets/Vendor/` of `orchard`), translations, lock files, changelogs. They stay in the trees, so every tool can return them.

## Result

NDCG@10 with all labels. Paired bootstrap over queries, 95%, 200,000 draws. **Won**: the whole interval is above zero, **lost**: below. The best other tool is the one with the highest mean. `semble-all` is semble with all content, `zvec-grep` its whole entities. Every pair of tools: [scores.txt](results/scores.txt).

### File level

| queries | neo-grep | semble default | semble, all content | zvec-grep, entities | zvec-grep, printed | neo-grep minus the best other | |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `orchard` | **.508** | .369 | .457 | .363 | .363 | +.051 [+.022, +.082] semble-all | **won** |
| `flow` | **.506** | .389 | .469 | .446 | .446 | +.038 [+.006, +.070] semble-all | **won** |
| **both, 420** | **.507** | .379 | .463 | .405 | .405 | +.045 [+.023, +.067] semble-all | **won** |
| config-error | **.533** | .384 | .447 | .476 | .476 | +.057 [+.002, +.113] zvec-grep | **won** |
| cross-lang-misc | **.156** | .108 | .124 | .116 | .116 | +.032 [-.021, +.088] semble-all | tie |
| docs | .425 | .091 | **.436** | .351 | .351 | -.011 [-.068, +.042] semble-all | tie |
| nl-code | .059 | .042 | **.068** | .062 | .062 | -.009 [-.037, +.015] semble-all | tie |
| nl-ident | **.898** | .766 | .809 | .562 | .562 | +.089 [+.030, +.153] semble-all | **won** |
| symbol | **.973** | .884 | .893 | .862 | .862 | +.080 [+.031, +.137] semble-all | **won** |
| `orchard` config-error | **.506** | .372 | .439 | .466 | .466 | +.040 [-.035, +.118] zvec-grep | tie |
| `orchard` cross-lang-misc | **.166** | .072 | .098 | .100 | .100 | +.066 [+.002, +.139] zvec-grep | **won** |
| `orchard` docs | .404 | .078 | **.412** | .351 | .351 | -.009 [-.085, +.062] semble-all | tie |
| `orchard` nl-code | .050 | .006 | **.075** | .065 | .065 | -.025 [-.056, -.001] semble-all | **lost** |
| `orchard` nl-ident | **.931** | .813 | .836 | .349 | .349 | +.095 [+.020, +.183] semble-all | **won** |
| `orchard` symbol | **.993** | .873 | .881 | .848 | .848 | +.113 [+.033, +.212] semble-all | **won** |
| `flow` config-error | **.560** | .396 | .454 | .486 | .486 | +.074 [-.005, +.155] zvec-grep | tie |
| `flow` cross-lang-misc | .147 | .144 | **.150** | .132 | .132 | -.003 [-.086, +.081] semble-all | tie |
| `flow` docs | .446 | .104 | **.459** | .350 | .350 | -.013 [-.101, +.064] semble-all | tie |
| `flow` nl-code | .069 | **.078** | .062 | .058 | .058 | -.009 [-.060, +.033] semble | tie |
| `flow` nl-ident | **.865** | .718 | .782 | .776 | .776 | +.083 [-.006, +.177] semble-all | tie |
| `flow` symbol | **.953** | .895 | .906 | .876 | .876 | +.048 [-.006, +.101] semble-all | tie |

### Span level

| queries | neo-grep | semble default | semble, all content | zvec-grep, entities | zvec-grep, printed | neo-grep minus the best other | |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| `orchard` | **.452** | .290 | .340 | .310 | .179 | +.112 [+.073, +.153] semble-all | **won** |
| `flow` | **.442** | .328 | .368 | .393 | .350 | +.048 [+.005, +.092] zvec-grep | **won** |
| **both, 420** | **.447** | .309 | .354 | .352 | .264 | +.092 [+.065, +.120] semble-all | **won** |
| config-error | **.424** | .274 | .291 | .419 | .177 | +.006 [-.060, +.074] zvec-grep | tie |
| cross-lang-misc | **.151** | .104 | .116 | .092 | .089 | +.035 [-.020, +.092] semble-all | tie |
| docs | **.303** | .072 | .259 | .193 | .173 | +.043 [-.023, +.116] semble-all | tie |
| nl-code | .038 | .025 | .036 | **.041** | .036 | -.003 [-.044, +.033] zvec-grep | tie |
| nl-ident | **.801** | .560 | .597 | .526 | .427 | +.204 [+.115, +.296] semble-all | **won** |
| symbol | **.962** | .819 | .826 | .840 | .684 | +.122 [+.056, +.193] zvec-grep | **won** |
| `orchard` config-error | **.421** | .249 | .267 | .403 | .099 | +.018 [-.061, +.100] zvec-grep | tie |
| `orchard` cross-lang-misc | **.159** | .072 | .090 | .058 | .055 | +.068 [+.000, +.149] semble-all | **won** |
| `orchard` docs | **.260** | .056 | .249 | .224 | .208 | +.011 [-.063, +.091] semble-all | tie |
| `orchard` nl-code | .022 | .006 | **.040** | .030 | .018 | -.019 [-.045, +.002] semble-all | tie |
| `orchard` nl-ident | **.866** | .552 | .578 | .305 | .127 | +.288 [+.143, +.439] semble-all | **won** |
| `orchard` symbol | **.983** | .807 | .814 | .842 | .565 | +.141 [+.060, +.234] zvec-grep | **won** |
| `flow` config-error | .428 | .299 | .315 | **.434** | .256 | -.007 [-.110, +.102] zvec-grep | tie |
| `flow` cross-lang-misc | **.143** | .136 | .142 | .126 | .123 | +.001 [-.080, +.083] semble-all | tie |
| `flow` docs | **.346** | .088 | .269 | .161 | .138 | +.076 [-.030, +.197] semble-all | tie |
| `flow` nl-code | **.055** | .044 | .031 | .053 | .053 | +.002 [-.078, +.070] zvec-grep | tie |
| `flow` nl-ident | .736 | .569 | .616 | **.747** | .726 | -.011 [-.144, +.123] zvec-grep | tie |
| `flow` symbol | **.941** | .831 | .837 | .839 | .804 | +.103 [+.004, +.215] zvec-grep | **won** |

### Success at 1, recall and size

| set | metric | neo-grep | semble default | semble, all content | zvec-grep, entities | zvec-grep, printed | neo-grep minus the best other |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| `orchard` | file S@1 | **.490** | .362 | .424 | .310 | .310 | +.067 [+.019, +.114] won |
| | span S@1 | **.438** | .281 | .329 | .248 | .143 | +.110 [+.057, +.167] won |
| | file R@10 | **.564** | .397 | .527 | .457 | .457 | |
| | span R@5 | **.471** | .303 | .344 | .328 | .185 | |
| | r100L | **.484** | .304 | .371 | .317 | .235 | |
| | lines in top 5 | 86 | 79 | 61 | 117 | 43 | |
| `flow` | file S@1 | **.490** | .405 | .448 | .424 | .424 | +.043 [-.005, +.095] tie |
| | span S@1 | **.410** | .343 | .348 | .381 | .329 | +.029 [-.038, +.095] tie |
| | file R@10 | **.579** | .416 | .542 | .516 | .516 | |
| | span R@5 | **.463** | .326 | .389 | .412 | .369 | |
| | r100L | **.473** | .325 | .388 | .395 | .397 | |
| | lines in top 5 | 89 | 222 | 168 | 171 | 37 | |

### How firm

[check.txt](results/check.txt), 200,000 draws with three seeds: every comparison that is not a tie keeps its outcome with each seed. "Single queries": in how many cases the outcome is gone when one query is left out.

| comparison | | better / worse / equal queries | single queries |
| --- | --- | --- | --- |
| both, file, against semble-all | +.045 [+.023, +.067] won | 127 / 72 / 221 | - |
| both `nl-ident`, file, against semble-all | +.089 [+.030, +.153] won | 27 / 13 / 30 | 0 of 70 |
| both `symbol`, file, against semble-all | +.080 [+.031, +.137] won | 20 / 4 / 46 | 0 of 70 |
| both `config-error`, file, against zvec-grep | +.057 [+.002, +.113] won | 29 / 21 / 20 | **19 of 70** |
| `orchard` `nl-code`, file, against semble-all | -.025 [-.056, -.001] lost | 2 / 5 / 28 | **5 of 35** |
| `orchard` `cross-lang-misc`, file, against zvec-grep | +.066 [+.002, +.139] won | 7 / 3 / 25 | **7 of 35** |
| `orchard` `cross-lang-misc`, span, against semble-all | +.068 [+.000, +.149] won | 7 / 3 / 25 | **10 of 35** |
| `flow` `symbol`, span, against zvec-grep | +.103 [+.004, +.215] won | 11 / 6 / 18 | **8 of 35** |

Read the five in bold as ties that happened to fall on one side.

**Other labels.** The pool brought more new labels here than in 036 (205 against 85), and more of them for `ng` than for any other tool. So this matters:

| neo-grep minus the best other, file / span | `orchard` | `flow` | both |
| --- | --- | --- | --- |
| all labels | +.051 won / +.112 won | +.038 won / +.048 won | +.045 won / +.092 won |
| of the pool only grade 2 | +.051 won / +.109 won | +.041 won / +.044 won | +.046 won / +.089 won |
| without the first labels that the judge refuses | +.054 won / +.115 won | +.037 won / +.048 won | +.046 won / +.094 won |
| without tests accepted for an asked name | +.049 won / +.109 won | **+.026 tie / +.044 tie** | +.038 won / +.087 won |
| the first labels only | +.054 won / +.113 won | **+.015 tie / +.027 tie** | +.035 won / +.078 won |
| without the new labels that only `ng` brought (unfair to it on purpose) | +.045 won / +.102 won | **+.013 tie / +.026 tie** | +.029 won / +.078 won |

Some judges took the unit test of a class as an answer to a query that is only the name of the class (candidates 3482, 3573, 5071), others did not (4591, 1717). 24 of the 32 new labels in test files are in the top 5 of `ng`, 20 in that of zvec-grep, 4 in semble's. The brief allows a test "of exactly the asked behaviour" and does not say what that means for a bare name.

## Method

1. **Draw** as in 021 and 036: a file uniformly (seed 21), then a place in it, candidates in order, a skip only when there is nothing to ask. 4 of 35 targets of the code classes are tests, 6 of 35 `docs` targets are comments. `repos.py` learned where a C# and a PHP definition begins and ends, by counting brackets. Options come from `*Options.cs`, `*Settings.cs` and `appsettings.json` of `orchard`, and from the CLI commands, bundles and `*Options.php` of `flow`.
2. **Queries** written from the code, 14 per set with typos, 18 messages and 17 paraphrased options in `config-error`. They were reworded for word overlap only, then committed (`8d0d50f`) before any search tool ran on the trees. sha256 of `queries.jsonl`: `orchard` `5f225b8a…`, `flow` `81e3a24e…`.
3. **Further places** with ripgrep: copies and full second answers are grade 2, related places grade 1.
4. **Pool.** The top 5 of all five outputs, 1,050 results each per set, labeled places included: 5,229 candidates. Pool, hashes and rules were committed (`c62d6bc`) before the judging, the verdicts (`ed3a531`, `22187d7`) before the sources were joined. No verdict and no query changed after that. **No score was looked at before the verdicts were in**: the runs wrote their tables to a log.
5. **One form.** The whole definition, section or block around a result, as 036, and for files of other languages as 041. Shuffled within the query, nothing cut at a labeled place.
6. **The judges.** 52 runs of `claude-opus-5-5` at high effort, one file of about 100 candidates each, with the brief of 036 ([judge.md](../036-heldout-sets-2/judge.md)) word for word. Each had a directory of its own outside of the project and a link to the repository. Their transcripts show no other directory opened, and the whole input read except two stretches of one upgrade table (207 and 106 lines) and a few lines at the edges of pieces. **None recognised a source.**
7. **Second judge.** 8 more runs, per set 24 queries with a new label and 12 others, 865 candidates, without the first verdicts. It changes nothing.

| | `orchard` | `flow` |
| --- | ---: | ---: |
| spans / grade 2, first labels | 326 / 242 | 269 / 233 |
| spans / grade 2, with the pool | 428 / 284 | 372 / 292 |
| files with a span, with the pool | 356 | 344 |
| queries with more than one span, first labels / with the pool | 34 / 51% | 22 / 50% |
| natural-language queries without a word of the target, of 157 | 91 | 90 |

| queries of 35 without a word of the target | nl-code | nl-ident | docs | config-error | cross-lang-misc | symbol |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `orchard` | 27 | 26 | 10 | 13 | 15 | 0 |
| `flow` | 26 | 29 | 8 | 14 | 13 | 0 |

## Calibration of the judges

| best first label in the candidate | now 0 | now 1 | now 2 |
| --- | ---: | ---: | ---: |
| none, 4,946 | 4,742 | 104 | 100 |
| grade 1, 27 | 5 | 10 | 12 |
| grade 2, 256 | 6 | 9 | **241** |

| accepted or not, first labels against the judge | the same | kappa | same grade |
| --- | ---: | ---: | ---: |
| all, 5,229 | 95.9% | .70 | 95.5% |
| `orchard` / `flow` | 95.9 / 95.9% | .70 / .69 | 95.5 / 95.4% |
| from neo-grep / semble / semble-all / zvec-grep / printed | 93.0 / 97.3 / 94.7 / 94.9 / 94.8% | .73 / .85 / .76 / .76 / .76 | 92.3 / 97.1 / 94.3 / 94.3 / 94.2% |

- The judge accepts 250 of the 256 places with grade 2. Of the 6 others, three are my errors or close to it: a twin class with another message, a class whose name exists twice, a description that is not the asked file. The other three are a part of the label without the answer in it.
- kappa is lower than in 036 (.80) because the first labels were less complete: 204 accepted candidates had none. Finding them is what the pool is for.

| second judge against the first | candidates | accepted or not: the same | kappa | same grade |
| --- | ---: | ---: | ---: | ---: |
| all | 865 | 97.8% | .91 | 97.0% |
| 48 queries with a new label | 571 | 96.8% | | 95.6% |
| 24 other queries | 294 | 99.7% | | 99.7% |

Of the 76 new labels that the second judge saw, it accepts 68: all 41 of grade 2, 27 of 35 of grade 1.

## What each system brought

Every candidate counts for each system that returned it. "Only it": no other family (neo-grep, semble, zvec-grep) returned it.

| set | system | candidates | hold a first label | new, grade 2 | new, grade 1 | only it |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `orchard` | neo-grep | 987 | 123 | 31 | 38 | 14 |
| | semble default | 1,050 | 93 | 15 | 13 | 4 |
| | semble, all content | 1,050 | 100 | 28 | 35 | 10 |
| | zvec-grep, entities | 1,042 | 93 | 23 | 29 | 11 |
| | zvec-grep, printed | 1,042 | 93 | 23 | 29 | 11 |
| `flow` | neo-grep | 1,001 | 119 | 42 | 24 | 26 |
| | semble default | 1,047 | 100 | 13 | 9 | 8 |
| | semble, all content | 1,048 | 114 | 21 | 22 | 17 |
| | zvec-grep, entities | 1,021 | 111 | 31 | 18 | 14 |
| | zvec-grep, printed | 1,021 | 110 | 31 | 18 | 14 |

## Exact and structural search

30 ripgrep and 15 ast-grep checks per set, written before any `ng` run there. Run by [023](../023-heldout-exact/README.md)'s `run.py`: the fastest of three runs, back to back, text index built before. Per check: [results-023.tsv](results-023.tsv). **The machine was busy, load 20 to 30 on 9 cores**: compare the two columns of a row, not a row with another round.

| | checks | same output | wall lower | CPU lower | RSS lower | total wall | total CPU | largest RSS |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- | --- |
| `ng grep` against ripgrep, `orchard` | 30 | 30 | 29 | 30 | 30 | 834 to 440 ms | 2,355 to 725 ms | 122 to 44 MB |
| `ng grep` against ripgrep, `flow` | 30 | 30 | 30 | 29 | 29 | 488 to 204 ms | 1,332 to 339 ms | 62 to 10 MB |
| `ng ast` against ast-grep, `orchard` | 15 | 15 | 13 | 13 | 15 | 4,158 to 1,827 ms | 26,310 to 9,658 ms | 1,114 to 192 MB |
| `ng ast` against ast-grep, `flow` | 15 | 15 | 15 | 15 | 15 | 1,891 to 1,060 ms | 10,118 to 3,858 ms | 209 to 182 MB |

The three checks with a longer wall time, again with 30 runs each, median, load 23 to 31:

| check | wall, baseline and `ng` | CPU, baseline and `ng` | |
| --- | --- | --- | --- |
| `orchard-ex-27` | 94.6 and 99.3 ms | 119 and 96 ms | same wall time |
| `orchard-st-05` | 102.2 and 103.1 ms | 136 and 134 ms | same |
| `orchard-st-11` | 307.5 and 398.6 ms | 573 and 745 ms | **`ng ast` is slower** |

The third asks for a call that is in most files of its directory, 2,327 matches.

### Cost of semantic search

| system | set | index, wall | index, CPU | index, peak RSS | on disk | query p50 / p95 | RSS while querying |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| neo-grep | `orchard` | 4.7 s | 23.9 s | 491 MB | 47 MB | 20.5 / 44.5 ms | 479 MB, with the index build |
| | `flow` | 1.6 s | 7.0 s | 223 MB | 29 MB | 7.0 / 12.1 ms | 197 MB, with the index build |
| semble default | `orchard` | 16.4 s | - | 1,804 MB | in memory | 6.5 / 85.9 ms | 1,804 MB |
| | `flow` | 5.5 s | - | 909 MB | in memory | 4.3 / 56.9 ms | 909 MB |
| semble, all content | `orchard` | 18.5 s | - | 1,957 MB | in memory | 9.5 / 102.7 ms | 1,957 MB |
| | `flow` | 7.3 s | - | 1,029 MB | in memory | 7.0 / 64.1 ms | 1,029 MB |
| zvec-grep | `orchard` | 55.6 s | 111.5 s | 1,769 MB | 406 MB | 19.3 / 27.1 ms | daemon 666 MB |
| | `flow` | 113.7 s | 242.4 s | 2,208 MB | 838 MB | 22.0 / 33.8 ms | daemon 1,140 MB |

A by-product, not a speed claim: one run each on a shared machine with a load of 7 to 20. neo-grep and zvec-grep start a process per query, semble runs in process. On `orchard` a query of `ng` takes three times as long as on any set before.

## Limits

1. **One model wrote the queries, the first labels and the verdicts.** The judges were separate runs without the labels, but they share its errors, and so does the second judge. No person checked a label.
2. **zvec-grep 0.3.1 reads C# as plain text**: its own help lists `.cs` under "plain-text chunks", without symbols. PHP it parses. That is the tool as it ships, not a fault of the harness, and it explains its .349 in `nl-ident` on `orchard` and the .127 of its printed lines, which are the first ten of a file, the `using` lines. The margin over zvec-grep on `orchard` says nothing about a language it parses. The best other tool there is semble.
3. **The win on `flow` depends on labels that came from the pool**, see [how firm](#how-firm). A result that only `ng` returned was judged as blind as the others, but 26 such labels carry a difference of .038.
4. **The judges were not of one mind about tests of a named class.** For the next round the brief should say it.
5. **Only the top 5 is judged, NDCG looks at 10.** Unlabeled places at rank 6 to 10 count as wrong, for every tool. A later recipe has results that nobody judged: its score is a lower bound until they go through the same pool.
6. **35 queries per class and set.** One class on one set is known to about ±.08, on both sets to ±.055. 42 comparisons at 95% and no correction: two of them fall outside zero by chance alone. 19 are outside, five of those hang on single queries.
7. **Many queries are out of reach.** For 56 queries of `orchard` and 57 of `flow` no tool has a labeled file in its top 10, 50 of them in `nl-code` and 43 in `cross-lang-misc`. They pull every mean down and every difference towards zero.
8. **Some first labels are wrong.** The two in the calibration above were left as they are, because a label that changes after the runs is worse than a wrong one. Without them the outcomes of the sets, the pair and the six classes stay.
9. **`cross-lang-misc` on `flow`** asks in 8 of 35 queries for one of the 152 small yaml files that describe the samples of the website, and in 8 for a test of a PHP extension. That is what the draw by file gives there, not what people ask most.
10. **Hidden files.** zvec-grep skips them by default. Six targets of `orchard` are in `.agents/` or `.scripts/`, all in `docs`.
11. zvec-grep failed on 4 binary CSV fixtures of `flow` and calls its index "not ready", but answers. semble reads no json and no file over 1 MB. ripgrep by number of matches was not run: it was not asked for.
12. **Blind to the source, not to the form.** A whole definition hides the cut, but a path can still hint: semble default has no documents.
13. The difference to the other sets is not only the language: the repositories, the draw and the session of the author differ too.
14. The referee read the READMEs of 021, 025, 036 and 041, and the entries 037 to 041 of the journal. It opened some results of zvec-grep on `orchard` after the join, to see whether its low score was a fault of the harness.

## Files

From this directory, with `P="mise x -- uv run --project ../bench --with numpy python"`. Needs `experiments/_data` and `_cache`.

| file | what |
| --- | --- |
| `orchard/`, `flow/` | `queries.jsonl` (first labels), `queries-fair.jsonl` (with the pool, `by: pool-042`; the harness uses it), `exact.jsonl`, `structural.jsonl` |
| `queries_orchard.txt`, `queries_flow.txt` | the hand-written source, resolved by 021's `build.py` |
| `run.sh`, `results/<tool>-<set>.json` | the runs, scored with all labels |
| `results-023.tsv` | the exact and structural checks |
| `$P pool.py build` / `again` / `join` / `selftest` | the pool into `/tmp/judge-042`, the sample of the second judge, verdicts to labels, `pooled_<set>.jsonl` (every candidate with sources and grade) and [join.txt](results/join.txt) |
| `pool.sha256` | the files of the judges and the hidden sources |
| `verdicts/`, `verdicts-again/` | one line per candidate, first and second judge |
| `$P scores.py`, `$P check.py` | [scores.txt](results/scores.txt), [check.txt](results/check.txt) |

A frozen recipe is run with `NG_BIN=<ng> mise x -- uv run t3.py run neo-grep --scope orchard` (and `flow`) from `experiments/bench`. Its unjudged results are those that touch neither a label nor a candidate of `pooled_<set>.jsonl`.
