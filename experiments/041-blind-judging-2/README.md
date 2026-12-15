# 041: blind judgment of what recipe 040 returns and nobody had seen

**Held out. Do not open the pool, the verdicts or the queries behind them to design, tune or debug a feature, and do not look up single failures.** This page names no query, only classes and ids.

040 left 250 results in the held-out top 5 without a verdict: `iggy` 64, `galaxy` 53, `gravitino` 70, `velox` 63. They counted as wrong. This round judged them blind, as 034 and 036 did.

1. **The lower bound was exact enough: 7 of the 250 are accepted (2.8%)**, one of them at a place that has a label already. 6 new labels, 2 of grade 2. No NDCG@10 of neo-grep moves by more than .001 on a set.
2. **No outcome changes**, in none of the 98 comparisons with the best other tool (seven groups of sets, six classes in each, two levels).
3. **`gravitino` and `velox` stay ties.** `gravitino` at file level +.027 [-.003, +.059] → +.029 [-.002, +.060], both sets together +.022 [-.003, +.047] → +.023 [-.003, +.048]. The unjudged results were not the reason for the ties.
4. `iggy`, `galaxy` and all four sets together stay won at both levels: +.048 [+.028, +.069] file and +.050 [+.028, +.071] span over 600 queries.
5. **The two losses on `velox` stay**: `docs` at span level, and `config-error` at file level. The second depends on the seed of the bootstrap and is better read as a tie ([check](#how-firm)).
6. **The judge agrees with the earlier verdicts**: 99.2% of 651 hidden ones, kappa .93. A second judge agrees with the first on 99.3% of 300, kappa .95.

The referee did not change, tune or debug neo-grep and ran no search. Recipe 040 as stored by [040](../040-symbol-repair/README.md), semble 0.9.1 and zvec-grep 0.3.1 as stored by 034 and 036.

## Result

"Before" and "after" score the same stored runs, without and with the labels of this round. Paired bootstrap over queries, 200,000 draws, 95%. **Won**: the whole interval is above zero, **lost**: below. The best other tool is the one with the highest mean of the four other columns,
`semble-all` is semble with all content. Every class of every single set, and neo-grep against each tool: [scores.txt](results/scores.txt).

### File NDCG@10, before → after

| queries | neo-grep (040) | semble default | semble, all content | zvec-grep, entities | zvec-grep, printed | neo-grep minus the best other, before | | after | |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **all four** | .476 → .475 | .378 → .377 | .422 → .420 | .428 → .427 | .428 → .427 | +.048 [+.027, +.068] zvec-grep | **won** | +.048 [+.028, +.069] zvec-grep | **won** |
| **iggy + galaxy** | .492 → .492 | .369 → .369 | .407 → .405 | .418 → .418 | .418 → .418 | +.074 [+.042, +.106] zvec-grep | **won** | +.074 [+.043, +.107] zvec-grep | **won** |
| **gravitino + velox** | .460 → .459 | .388 → .386 | .437 → .435 | .438 → .437 | .438 → .437 | +.022 [-.003, +.047] zvec-grep | tie | +.023 [-.003, +.048] zvec-grep | tie |
| **iggy** | .466 → .465 | .370 → .370 | .405 → .404 | .423 → .423 | .423 → .423 | +.043 [+.005, +.084] zvec-grep | **won** | +.042 [+.005, +.083] zvec-grep | **won** |
| **galaxy** | .518 → .518 | .367 → .367 | .408 → .406 | .414 → .412 | .414 → .412 | +.105 [+.055, +.156] zvec-grep | **won** | +.106 [+.056, +.157] zvec-grep | **won** |
| **gravitino** | .480 → .479 | .385 → .381 | .427 → .423 | .453 → .451 | .453 → .451 | +.027 [-.003, +.059] zvec-grep | tie | +.029 [-.002, +.060] zvec-grep | tie |
| **velox** | .439 → .439 | .390 → .391 | .447 → .447 | .423 → .423 | .423 → .423 | -.008 [-.048, +.032] semble-all | tie | -.008 [-.048, +.032] semble-all | tie |
| all four, config-error | .476 → .477 | .399 → .399 | .435 → .435 | .391 → .392 | .391 → .392 | +.041 [-.017, +.098] semble-all | tie | +.041 [-.016, +.098] semble-all | tie |
| all four, cross-lang-misc | .177 → .176 | .068 → .068 | .107 → .106 | .077 → .077 | .077 → .077 | +.070 [+.030, +.114] semble-all | **won** | +.070 [+.030, +.114] semble-all | **won** |
| all four, docs | .270 → .270 | .079 → .079 | .258 → .256 | .272 → .270 | .272 → .270 | -.002 [-.072, +.068] zvec-grep | tie | -.000 [-.070, +.070] zvec-grep | tie |
| all four, nl-code | .036 → .036 | .040 → .040 | .035 → .035 | .040 → .040 | .040 → .040 | -.004 [-.038, +.027] zvec-grep | tie | -.004 [-.038, +.027] zvec-grep | tie |
| all four, nl-ident | .916 → .915 | .779 → .777 | .786 → .783 | .838 → .836 | .838 → .836 | +.078 [+.035, +.126] zvec-grep | **won** | +.079 [+.036, +.127] zvec-grep | **won** |
| all four, symbol | .980 → .979 | .905 → .901 | .910 → .906 | .950 → .948 | .950 → .948 | +.030 [+.002, +.063] zvec-grep | **won** | +.030 [+.003, +.063] zvec-grep | **won** |
| iggy + galaxy, config-error | .501 → .501 | .411 → .411 | .439 → .439 | .372 → .372 | .372 → .372 | +.062 [-.030, +.154] semble-all | tie | +.062 [-.030, +.154] semble-all | tie |
| iggy + galaxy, cross-lang-misc | .230 → .229 | .080 → .080 | .130 → .127 | .108 → .108 | .108 → .108 | +.101 [+.035, +.174] semble-all | **won** | +.102 [+.035, +.175] semble-all | **won** |
| iggy + galaxy, docs | .290 → .289 | .048 → .048 | .205 → .201 | .262 → .258 | .262 → .258 | +.027 [-.060, +.122] zvec-grep | tie | +.031 [-.057, +.126] zvec-grep | tie |
| iggy + galaxy, nl-code | .037 → .037 | .035 → .035 | .022 → .022 | .044 → .044 | .044 → .044 | -.007 [-.060, +.034] zvec-grep | tie | -.007 [-.060, +.034] zvec-grep | tie |
| iggy + galaxy, nl-ident | .902 → .902 | .711 → .711 | .716 → .716 | .782 → .782 | .782 → .782 | +.120 [+.048, +.201] zvec-grep | **won** | +.120 [+.048, +.201] zvec-grep | **won** |
| iggy + galaxy, symbol | .993 → .993 | .928 → .928 | .928 → .928 | .942 → .942 | .942 → .942 | +.050 [+.000, +.111] zvec-grep | tie | +.050 [+.000, +.111] zvec-grep | tie |
| gravitino + velox, config-error | .450 → .453 | .386 → .386 | .431 → .432 | .410 → .411 | .410 → .411 | +.019 [-.047, +.084] semble-all | tie | +.020 [-.047, +.085] semble-all | tie |
| gravitino + velox, cross-lang-misc | .124 → .124 | .055 → .056 | .084 → .085 | .046 → .045 | .046 → .045 | +.040 [-.006, +.086] semble-all | tie | +.039 [-.006, +.085] semble-all | tie |
| gravitino + velox, docs | .251 → .251 | .111 → .111 | .311 → .311 | .282 → .282 | .282 → .282 | -.060 [-.152, +.033] semble-all | tie | -.060 [-.152, +.033] semble-all | tie |
| gravitino + velox, nl-code | .036 → .036 | .045 → .045 | .048 → .048 | .037 → .037 | .037 → .037 | -.012 [-.058, +.029] semble-all | tie | -.012 [-.058, +.029] semble-all | tie |
| gravitino + velox, nl-ident | .930 → .928 | .848 → .843 | .855 → .850 | .894 → .889 | .894 → .889 | +.035 [-.005, +.088] zvec-grep | tie | +.038 [-.002, +.091] zvec-grep | tie |
| gravitino + velox, symbol | .967 → .964 | .882 → .874 | .892 → .884 | .958 → .954 | .958 → .954 | +.010 [-.013, +.035] zvec-grep | tie | +.010 [-.013, +.036] zvec-grep | tie |

### Span NDCG@10, before → after

| queries | neo-grep (040) | semble default | semble, all content | zvec-grep, entities | zvec-grep, printed | neo-grep minus the best other, before | | after | |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **all four** | .420 → .420 | .284 → .283 | .313 → .311 | .371 → .370 | .333 → .332 | +.049 [+.028, +.071] zvec-grep | **won** | +.050 [+.028, +.071] zvec-grep | **won** |
| **iggy + galaxy** | .441 → .441 | .277 → .277 | .300 → .299 | .364 → .363 | .321 → .321 | +.077 [+.046, +.110] zvec-grep | **won** | +.077 [+.046, +.110] zvec-grep | **won** |
| **gravitino + velox** | .399 → .399 | .292 → .289 | .326 → .323 | .379 → .377 | .345 → .344 | +.021 [-.008, +.050] zvec-grep | tie | +.022 [-.007, +.051] zvec-grep | tie |
| **iggy** | .421 → .421 | .278 → .278 | .306 → .305 | .376 → .376 | .337 → .337 | +.045 [+.006, +.086] zvec-grep | **won** | +.044 [+.006, +.085] zvec-grep | **won** |
| **galaxy** | .461 → .461 | .276 → .276 | .293 → .293 | .351 → .351 | .304 → .304 | +.109 [+.062, +.159] zvec-grep | **won** | +.110 [+.062, +.160] zvec-grep | **won** |
| **gravitino** | .414 → .413 | .297 → .293 | .315 → .311 | .398 → .396 | .360 → .357 | +.015 [-.022, +.053] zvec-grep | tie | +.017 [-.020, +.055] zvec-grep | tie |
| **velox** | .385 → .385 | .286 → .286 | .336 → .336 | .359 → .359 | .331 → .330 | +.026 [-.017, +.070] zvec-grep | tie | +.027 [-.017, +.071] zvec-grep | tie |
| all four, config-error | .387 → .388 | .300 → .300 | .312 → .312 | .321 → .321 | .226 → .226 | +.065 [+.007, +.126] zvec-grep | **won** | +.066 [+.008, +.127] zvec-grep | **won** |
| all four, cross-lang-misc | .176 → .175 | .066 → .065 | .099 → .098 | .069 → .069 | .057 → .057 | +.077 [+.035, +.120] semble-all | **won** | +.077 [+.036, +.122] semble-all | **won** |
| all four, docs | .181 → .182 | .055 → .055 | .167 → .167 | .167 → .167 | .139 → .138 | +.014 [-.053, +.082] zvec-grep | tie | +.014 [-.051, +.082] semble-all | tie |
| all four, nl-code | .026 → .026 | .018 → .018 | .020 → .020 | .024 → .024 | .020 → .020 | +.002 [-.024, +.027] zvec-grep | tie | +.002 [-.024, +.027] zvec-grep | tie |
| all four, nl-ident | .793 → .792 | .489 → .487 | .493 → .491 | .741 → .739 | .670 → .667 | +.051 [-.009, +.114] zvec-grep | tie | +.053 [-.008, +.115] zvec-grep | tie |
| all four, symbol | .959 → .957 | .779 → .775 | .784 → .780 | .904 → .902 | .888 → .886 | +.055 [+.019, +.095] zvec-grep | **won** | +.055 [+.020, +.095] zvec-grep | **won** |
| iggy + galaxy, config-error | .421 → .421 | .324 → .324 | .331 → .331 | .313 → .313 | .185 → .185 | +.089 [+.005, +.177] semble-all | **won** | +.089 [+.005, +.177] semble-all | **won** |
| iggy + galaxy, cross-lang-misc | .230 → .229 | .080 → .080 | .126 → .124 | .096 → .096 | .085 → .085 | +.104 [+.038, +.178] semble-all | **won** | +.105 [+.039, +.178] semble-all | **won** |
| iggy + galaxy, docs | .204 → .205 | .020 → .020 | .104 → .104 | .176 → .174 | .135 → .133 | +.028 [-.052, +.114] zvec-grep | tie | +.031 [-.051, +.117] zvec-grep | tie |
| iggy + galaxy, nl-code | .025 → .025 | .016 → .016 | .013 → .013 | .030 → .030 | .025 → .025 | -.004 [-.045, +.028] zvec-grep | tie | -.004 [-.045, +.028] zvec-grep | tie |
| iggy + galaxy, nl-ident | .781 → .781 | .397 → .397 | .399 → .399 | .674 → .674 | .621 → .621 | +.107 [+.024, +.197] zvec-grep | **won** | +.107 [+.024, +.197] zvec-grep | **won** |
| iggy + galaxy, symbol | .984 → .984 | .824 → .824 | .824 → .824 | .894 → .894 | .874 → .874 | +.090 [+.030, +.159] zvec-grep | **won** | +.090 [+.030, +.159] zvec-grep | **won** |
| gravitino + velox, config-error | .353 → .355 | .276 → .276 | .292 → .292 | .329 → .329 | .266 → .266 | +.023 [-.053, +.105] zvec-grep | tie | +.025 [-.051, +.107] zvec-grep | tie |
| gravitino + velox, cross-lang-misc | .121 → .122 | .051 → .050 | .072 → .072 | .043 → .042 | .029 → .028 | +.049 [+.002, +.096] semble-all | **won** | +.050 [+.002, +.098] semble-all | **won** |
| gravitino + velox, docs | .158 → .158 | .089 → .089 | .231 → .231 | .159 → .159 | .143 → .143 | -.072 [-.167, +.020] semble-all | tie | -.072 [-.167, +.020] semble-all | tie |
| gravitino + velox, nl-code | .026 → .026 | .020 → .020 | .027 → .027 | .018 → .018 | .015 → .015 | -.001 [-.031, +.031] semble-all | tie | -.001 [-.031, +.031] semble-all | tie |
| gravitino + velox, nl-ident | .804 → .803 | .581 → .576 | .588 → .584 | .809 → .804 | .718 → .713 | -.004 [-.088, +.082] zvec-grep | tie | -.001 [-.086, +.085] zvec-grep | tie |
| gravitino + velox, symbol | .934 → .931 | .734 → .727 | .743 → .735 | .914 → .911 | .902 → .898 | +.020 [-.016, +.060] zvec-grep | tie | +.020 [-.015, +.060] zvec-grep | tie |

On single sets, lost are only `velox` `docs` at span level, -.160 [-.287, -.043], and `velox` `config-error` at file level, -.082 [-.172, -.000], both to semble with all content and both unchanged.

### What changes, and which labels carry it

No outcome changes. In two comparisons another tool becomes the best other, and both stay ties:

| comparison | before | after | carried by |
| --- | --- | --- | --- |
| all four, `docs`, span | +.014 [-.053, +.082] zvec-grep | +.014 [-.051, +.082] semble-all | candidate 385, grade 2 |
| `iggy`, `cross-lang-misc`, span | +.047 [+.000, +.112] semble-all | +.046 [-.046, +.154] zvec-grep | candidate 149, grade 1 |

The six new labels:

| candidate | query | rank | grade | second judge | unsure because |
| ---: | --- | ---: | ---: | ---: | --- |
| 149 | `iggy-cross-20` | 5 | 1 | **0** | points to the rules, does not hold them |
| 385 | `galaxy-docs-17` | 4 | 2 | 2 | the explanation goes on after the passage |
| 434 | `gravitino-nl-ident-16` | 5 | 1 | 1 | answers one half of the question |
| 478 | `gravitino-config-19` | 3 | 1 | 1 | lists the option, does not define it |
| 599 | `gravitino-symbol-13` | 5 | 2 | 2 | a test of the asked class, not the class |
| 747 | `velox-cross-19` | 4 | 1 | 1 | reads the asked format, is not its schema |

**All six are doubtful by the rule that was set before the judging**: the first judge named each as unsure. So "without the doubtful labels" is the same as "before", and every outcome stands there too. The second judge confirms five with the same grade.

With other labels: only grade 2 of this round, or also the two earlier refusals that this judge accepts. The seven groups of sets and the classes over all four keep their outcome in both.

A new label does not always help the tool that brought it: at rank 5 it also raises the ideal. `iggy` at file level goes from +.043 to +.042.

### How firm

[check.txt](results/check.txt), 200,000 draws with three seeds:

| comparison, after | | better / worse queries | |
| --- | --- | --- | --- |
| `gravitino`, file, zvec-grep | +.0286, lower bound -.0021, -.0022, -.0021 | 38 / 19 of 150 | a tie with each seed |
| both, file, zvec-grep | +.0226, lower bound -.0026, -.0027, -.0027 | 73 / 43 of 300 | a tie with each seed |
| `velox` `config-error`, file, semble-all | -.0817, upper bound -.0000, -.0004, **+.0002** | 6 / 8 of 25 | no loss without one query in 10 of 25 cases |
| `velox` `docs`, span, semble-all | -.1595, upper bound -.0428, -.0425, -.0427 | 3 / 10 of 25 | a loss without any one query |

## Method

That of [036](../036-heldout-sets-2/README.md#method) and [034](../034-blind-judging/README.md#method), with the brief of 036 ([judge.md](../036-heldout-sets-2/judge.md)) unchanged.

1. **New.** The 250 results, computed again and equal to 040's `unjudged.jsonl`. The other tools have no unjudged result in their top 5 on these sets, so the pool is even for all.
2. **Mixed in.** For the same 217 queries three places each at random from the top 5 of semble, semble with all content and zvec-grep, all judged before: 651, verdicts hidden. 37 have a label, 614 were refused.
3. **One form.** The whole definition, section or block around a result, in random order within the query. 036 left files outside of its languages as the tool cut them; here they grow to the block around them too. Median 26 lines for the new ones, 28 for the others.
4. **Only what is new counts**, which avoids the artefact of 034. An answer that touches a label adds nothing (one case). Lines that an earlier judge read are taken out of a new label, so no earlier verdict changes; none of the six labels needed that. All six touch the lines that neo-grep returned.
5. **Judges.** 12 runs of `claude-opus-5-5` at high effort, one per file of the pool. The files lay outside of the project, with a link to the repository. **None recognised a source: 0 of 901 candidates.** Their transcripts show the whole input read, except two lines of one passage, and no other directory opened.
6. **Second judge.** 4 more runs at the same settings, 72 queries with 300 candidates: every query with a new label, the others at random, and no word about which is which. It can mark a label as doubtful and changes nothing.
7. **Order.** Pool, hashes and rules were committed (`78b6f09`) before the judging, the verdicts (`6bdfeef`, `1be5f87`) before the sources were joined. No verdict changed after that.

## Calibration

| hidden earlier verdict | now 0 | now 1 | now 2 |
| --- | ---: | ---: | ---: |
| refused, 614 | **612** | 1 | 1 |
| grade 1, 9 | 2 | **5** | 2 |
| grade 2, 28 | 1 | 3 | **24** |

| | candidates | accepted or not: the same | kappa | same grade |
| --- | ---: | ---: | ---: | ---: |
| all | 651 | 99.2% | .93 | 98.5% |
| `iggy` / `galaxy` | 168 / 138 | 98.8 / 98.6% | .91 / .88 | 96.4 / 98.6% |
| `gravitino` / `velox` | 180 / 165 | 100.0 / 99.4% | 1.00 / .93 | 99.4 / 99.4% |
| from semble / semble-all / zvec-grep | 323 / 323 / 322 | 100.0 / 99.7 / 98.8% | 1.00 / .98 / .93 | 99.4 / 98.8 / 97.8% |
| **second judge against the first** | 300 | 99.3% | .95 | 99.0% |
| queries with a new label | 24 | 95.8% | .89 | 95.8% |
| new results | 84 | 98.8% | .92 | 98.8% |

The judge is neither milder nor stricter: 2 refused places are now accepted, 3 accepted ones are now refused.

## Limits

1. **One model wrote the queries, the first labels, the earlier verdicts and these.** The agreement shows that the judgment repeats, not that it is right. The second judge is the same model. No person checked a verdict.
2. **Agreement is high because most candidates are plainly wrong.** On what matters, the accepted ones, it rests on 37 earlier labels and 6 new ones. Grade 1 is soft: 5 of 9 kept it.
3. **The rule for "doubtful" did not separate anything**: it took all six.
4. **Only the top 5 is judged, NDCG looks at 10.** Places at rank 6 to 10 without a label count as wrong, for every tool.
5. **Blind to the source, not to the form.** All tools look the same, but the judged places are whole definitions: a file counts also if a result shows another part of it.
6. **The power did not change.** 150 queries per set know a difference to about ±.03 to ±.05. A tie here is not proof of equality, and more labels will not settle it: more queries would.
7. 98 comparisons at 95% without correction for their number.
8. The referee wrote the pool, saw single queries and passages in the reports of the judges, and read nothing about neo-grep but the READMEs of 034, 036 and 040 and the end of the journal. No failure is passed on.

## Files

From this directory, with `P="mise x -- uv run --project ../bench --with numpy python"`. Needs `experiments/_data` and `_cache`.

| file | what |
| --- | --- |
| `$P pool.py build` / `again` / `join` / `selftest` | the pool into `/tmp/judge-041`, the sample of the second judge, the verdicts to labels with `by: pool-041` in the `queries-fair.jsonl` of the four sets and [join.txt](results/join.txt) |
| `pooled.jsonl` | every candidate with sources, earlier and present grade. Before the judging it had neither (`78b6f09`) |
| `pool.sha256` | the files of the judges and the hidden sources. The text is not stored, `build` at `78b6f09` gives the same files |
| `verdicts/`, `verdicts-again/` | one line per candidate, first and second judge |
| `$P scores.py`, `$P check.py` | [scores.txt](results/scores.txt), [check.txt](results/check.txt) |

The next recipe finds its unjudged results with the pools of 025, 034, 036 **and** this `pooled.jsonl`. `pool.py join` of 036 writes `queries-fair.jsonl` anew without these labels: run the `join` of this directory after it.
