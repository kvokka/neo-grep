# 025 — fair labels for the held-out sets, and a second pair of sets

The labels of [021](../021-heldout-sets/README.md) were completed from a pool of semble, zvec-grep and ripgrep, not neo-grep. A right place that only
neo-grep finds counted as wrong. Part 1 repairs that for `juju` and `otp` with a blind pool that includes neo-grep. Part 2 adds two sets, `iggy` (Rust)
and `galaxy` (Python), with the blind pool from the start.

**`iggy` and `galaxy` must stay unseen by anyone who tunes. Run them once per future recipe, for the decision, and do not read the failures.**
`juju` and `otp` are used up: 022 decided on them and their failures were read. **Since [037](../037-tune-otp-juju/README.md) they are tuning sets.**

The judge did not change, tune or debug neo-grep. Of 007, 008, 012, 017, 020 and 024 only the journal entries were read. Binary: `main` at `2e4e2ba`.
`neo-grep` is its default, recipe 017; `neo-grep-020` is the same binary with `NG_RECIPE=020`.

**Since then:** [034](../034-blind-judging/README.md) judged the top 5 of recipe 031 and of semble default and added 22 labels (`by: pool-034`) to `queries-fair.jsonl`. The numbers below are without them.

## Result: four sets, fair labels

File / span NDCG@10, 150 queries per set:

| system | juju (Go) | otp (Java) | iggy (Rust) | galaxy (Python) | all 600 | S@1, all | lines in top 5 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ripgrep OR-of-words | .104 / - | .122 / - | .127 / - | .104 / - | .114 / - | .078 / - | - |
| semble default | .367 / .303 | .432 / .351 | .370 / .278 | .367 / .274 | .384 / .301 | .345 / .272 | 127 |
| semble, all content | .407 / .336 | .490 / .389 | .405 / .305 | .409 / .292 | .428 / .331 | .382 / .305 | 116 |
| zvec-grep, entities | .455 / .380 | .472 / **.454** | .423 / .375 | .415 / .352 | .441 / .390 | .412 / .385 | 362 |
| zvec-grep, printed lines | .455 / .343 | .472 / .377 | .423 / .337 | .415 / .303 | .441 / .340 | .412 / .342 | 40 |
| neo-grep (017) | **.539 / .484** | **.519** / .452 | **.461** / .406 | **.498 / .432** | **.504 / .444** | **.475 / .432** | 64 |
| neo-grep-020 | .527 / .472 | .504 / .441 | .460 / **.409** | .488 / .424 | .495 / .436 | .462 / .418 | 65 |

neo-grep minus the best other system, paired bootstrap over queries, 95% (the best other is zvec-grep with whole entities, except `otp` file NDCG: semble all content):

| set | file NDCG@10 | span NDCG@10 | file S@1 | span S@1 |
| --- | --- | --- | --- | --- |
| `juju` | +.084 [+.043, +.128] | +.104 [+.064, +.147] | +.100 [+.047, +.153] | +.120 [+.067, +.180] |
| `otp` | +.029 [-.003, +.061] | -.002 [-.038, +.035] | +.027 [-.027, +.080] | -.027 [-.080, +.027] |
| `iggy` | +.039 [+.002, +.079] | +.032 [-.005, +.070] | +.040 [-.007, +.087] | +.020 [-.033, +.073] |
| `galaxy` | +.083 [+.036, +.132] | +.080 [+.035, +.126] | +.087 [+.020, +.153] | +.073 [+.013, +.133] |
| `iggy` + `galaxy`, 300 | +.061 [+.030, +.092] | +.056 [+.027, +.085] | +.063 [+.023, +.103] | +.047 [+.007, +.087] |
| all 600 | +.063 [+.042, +.084] | +.054 [+.034, +.075] | +.063 [+.037, +.092] | +.047 [+.018, +.077] |

- Ahead on both levels, with an interval above zero, on `juju`, `galaxy`, both pairs and all 600. On `iggy` only file NDCG@10 is, and barely. `otp` is a tie with
  semble at file and with zvec-grep's whole entities at span level.
- 020 minus 017: file -.010 [-.016, -.004], span -.007 [-.013, -.001] on all 600; on the new pair alone -.006 [-.013, +.000] and -.003 [-.010, +.004]. The
  decision of 022 stands, the loss on the new pair is smaller.

Per class, all 600 queries, 100 each, file / span NDCG@10:

| system | nl-code | nl-ident | docs | config-error | cross-lang-misc | symbol |
| --- | --- | --- | --- | --- | --- | --- |
| ripgrep | .017 / - | .021 / - | .026 / - | .040 / - | .001 / - | .579 / - |
| semble default | .072 / .042 | .743 / .488 | .056 / .040 | .436 / .337 | .096 / .083 | .901 / .818 |
| semble, all content | .066 / .043 | .746 / .489 | .257 / .154 | .461 / .360 | .135 / .120 | .901 / .818 |
| zvec-grep, entities | **.092 / .063** | .777 / .688 | .272 / .182 | .432 / .377 | .115 / .096 | .960 / .936 |
| zvec-grep, printed | **.092** / .053 | .777 / .641 | .272 / .149 | .432 / .185 | .115 / .085 | .960 / .926 |
| neo-grep | .077 / .053 | **.894** / .773 | .319 / .234 | **.530 / .437** | **.222 / .199** | **.985 / .967** |
| neo-grep-020 | .076 / .052 | .890 / **.779** | **.322 / .235** | .509 / .419 | **.222 / .199** | .950 / .934 |

`nl-code`, a description of behaviour without any name, is near the floor for every system and neo-grep does not win it.

## Method of the blind pool

1. **Pool.** Top 5 of semble with all content, zvec-grep (entities), neo-grep and neo-grep-020 for each query: 750 results per system and set. A result that overlaps a label
   is dropped. Overlapping results become one candidate, so a place found by three systems is judged once.
2. **No trace of the source.** A candidate grows to the definition or section around it (each tool cuts differently, and the cut would tell the tool), and the
   candidates of a query are shuffled. An entity of zvec-grep over 120 lines shows its printed lines and its best window. `pool.py build` writes the candidates
   and the sources to two files; only the first was read.
3. **Judgment.** Every candidate was read in a short view: path, first two lines and the four lines that share most words with the query. Whatever could be an answer was opened in
   full. Grade 2: answers as well as the labeled target (a copy, the twin text, a test of exactly the asked behaviour). Grade 1: clearly useful. No label: callers,
   importers, the same mechanism for another entity, the same topic.
4. **Order.** The verdicts of a set were complete in `verdicts_<set>.txt` before `pool.py join` read the sources, and no verdict changed after it.

### What each system brought

"Already labeled" to "grade 1" count results. "Only it" counts accepted places that no other system returned; the two neo-grep recipes share
most results, so they are one family there.

| set | system | results | already labeled | to the pool | accepted, grade 2 | accepted, grade 1 | only it |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `juju` | semble, all content | 750 | 91 | 659 | 2 | 4 | 4 |
| | zvec-grep | 750 | 105 | 645 | 0 | 6 | 2 |
| | neo-grep | 750 | 133 | 617 | 7 | 12 | 15 |
| | neo-grep-020 | 750 | 135 | 615 | 7 | 11 | as above |
| `otp` | semble, all content | 750 | 99 | 651 | 1 | 11 | 7 |
| | zvec-grep | 750 | 146 | 604 | 1 | 11 | 6 |
| | neo-grep | 750 | 142 | 608 | 3 | 14 | 10 |
| | neo-grep-020 | 750 | 139 | 611 | 1 | 14 | as above |
| `iggy` | semble, all content | 750 | 55 | 695 | 5 | 8 | 6 |
| | zvec-grep | 750 | 71 | 679 | 7 | 11 | 9 |
| | neo-grep | 750 | 91 | 659 | 5 | 9 | 10 |
| | neo-grep-020 | 750 | 95 | 655 | 5 | 9 | as above |
| `galaxy` | semble, all content | 750 | 51 | 699 | 3 | 4 | 1 |
| | zvec-grep | 750 | 71 | 679 | 5 | 11 | 8 |
| | neo-grep | 750 | 92 | 658 | 8 | 6 | 5 |
| | neo-grep-020 | 750 | 88 | 662 | 6 | 6 | as above |

| set | candidates | accepted | grade 2 | queries with a new label | spans, before and after |
| --- | ---: | ---: | ---: | ---: | --- |
| `juju` | 1,619 | 25 | 7 | 21 | 324 to 349 |
| `otp` | 1,515 | 31 | 4 | 23 | 287 to 318 |
| `iggy` | 1,810 | 34 | 13 | 26 | 211 to 245 |
| `galaxy` | 1,793 | 24 | 11 | 21 | 192 to 216 |

1.3% to 2.0% of the candidates were accepted: the first labels were nearly complete, and the pool moves no system by more than .016 NDCG@10 on a set. On the two sets
judged without prior knowledge it helped zvec-grep most (`iggy` + `galaxy` file +.010, span +.013; neo-grep +.009, +.009).

## Part 1: `juju` and `otp`, before and after

| set | system | file NDCG@10 | span NDCG@10 | file S@1 | span S@1 |
| --- | --- | --- | --- | --- | --- |
| `juju` | ripgrep | .104 → .104 | - | .073 → .073 | - |
| | semble default | .371 → .367 | .308 → .303 | .340 → .340 | .273 → .273 |
| | semble, all content | .408 → .407 | .340 → .336 | .353 → .367 | .300 → .307 |
| | zvec-grep, entities | .455 → .455 | .385 → .380 | .413 → .420 | .380 → .387 |
| | zvec-grep, printed | .455 → .455 | .348 → .343 | .413 → .420 | .353 → .360 |
| | neo-grep | .538 → .539 | .473 → .484 | .513 → .520 | .487 → .507 |
| | neo-grep-020 | .526 → .527 | .461 → .472 | .500 → .507 | .467 → .487 |
| `otp` | ripgrep | .115 → .122 | - | .053 → .067 | - |
| | semble default | .438 → .432 | .355 → .351 | .413 → .413 | .327 → .327 |
| | semble, all content | .492 → .490 | .391 → .389 | .460 → .467 | .367 → .373 |
| | zvec-grep, entities | .471 → .472 | .451 → .454 | .460 → .473 | .453 → .473 |
| | zvec-grep, printed | .471 → .472 | .381 → .377 | .460 → .473 | .400 → .407 |
| | neo-grep | .512 → .519 | .444 → .452 | .473 → .500 | .420 → .447 |
| | neo-grep-020 | .497 → .504 | .432 → .441 | .453 → .480 | .393 → .427 |
| both, 300 | ripgrep | .109 → .113 | - | .063 → .070 | - |
| | semble default | .404 → .399 | .332 → .327 | .377 → .377 | .300 → .300 |
| | semble, all content | .450 → .448 | .365 → .363 | .407 → .417 | .333 → .340 |
| | zvec-grep, entities | .463 → .464 | .418 → .417 | .437 → .447 | .417 → .430 |
| | zvec-grep, printed | .463 → .464 | .364 → .360 | .437 → .447 | .377 → .383 |
| | neo-grep | .525 → .529 | .458 → .468 | .493 → .510 | .453 → .477 |
| | neo-grep-020 | .512 → .516 | .447 → .457 | .477 → .493 | .430 → .457 |

| neo-grep minus the best other | old labels | fair labels |
| --- | --- | --- |
| `juju` file NDCG@10 | +.083 [+.041, +.127] | +.084 [+.043, +.128] |
| `juju` span NDCG@10 | +.088 [+.045, +.131] | +.104 [+.064, +.147] |
| `otp` file NDCG@10 | +.019 [-.011, +.051] | +.029 [-.003, +.061] |
| `otp` span NDCG@10 | -.007 [-.044, +.029] | -.002 [-.038, +.035] |
| 300 file NDCG@10 | +.061 [+.034, +.091] | +.065 [+.037, +.094] |
| 300 span NDCG@10 | +.040 [+.011, +.069] | +.051 [+.023, +.080] |

**The gain of neo-grep here is not from a fully blind judgment.** The judge had read 022's `unlabeled.md` before: 39 results in 30 queries, known to come from `ng`.
30 of the 56 new labels overlap them. Without those 30 (`known.py`) neo-grep minus zvec-grep on the 300 queries is file +.061 [+.034, +.090], span
+.037 [+.010, +.066], and the `otp` span difference is -.009: no gain from the pool, and the same conclusions. `iggy` and `galaxy` have no such list.

Per class, file / span NDCG@10, fair labels with the old ones in brackets:

`juju`

| system | config-error | cross-lang-misc | docs | nl-code | nl-ident | symbol |
| --- | --- | --- | --- | --- | --- | --- |
| ripgrep | .044 / - | .000 / - | .004 / - | .000 / - | .021 / - | .551 / - |
| semble | .523 / .423 (.533 / .423) | .067 / .036 (.067 / .030) | .069 / .065 (.063 / .062) | .086 / .040 (.086 / .040) | .685 / .518 (.706 / .559) | .770 / .737 (.770 / .737) |
| semble-all | .522 / .449 (.528 / .449) | .088 / .058 (.088 / .053) | .311 / .213 (.291 / .200) | .063 / .040 (.063 / .040) | .686 / .520 (.707 / .561) | .770 / .737 (.770 / .737) |
| zvec-grep | .466 / .392 (.451 / .387) | .151 / .107 (.151 / .118) | .274 / .155 (.258 / .160) | .129 / .059 (.129 / .059) | .747 / .607 (.779 / .628) | .961 / .960 (.961 / .960) |
| zvec-grep-short | .466 / .198 (.451 / .193) | .151 / .085 (.151 / .090) | .274 / .150 (.258 / .160) | .129 / .059 (.129 / .059) | .747 / .604 (.779 / .625) | .961 / .960 (.961 / .960) |
| neo-grep | .570 / .501 (.560 / .481) | .285 / .233 (.285 / .217) | .429 / .372 (.429 / .344) | .087 / .049 (.087 / .049) | .871 / .762 (.874 / .756) | .991 / .990 (.991 / .990) |
| neo-grep-020 | .563 / .489 (.553 / .471) | .276 / .224 (.276 / .208) | .432 / .370 (.433 / .343) | .083 / .043 (.083 / .043) | .893 / .792 (.898 / .789) | .914 / .914 (.914 / .914) |

`otp`

| system | config-error | cross-lang-misc | docs | nl-code | nl-ident | symbol |
| --- | --- | --- | --- | --- | --- | --- |
| ripgrep | .041 / - | .000 / - | .080 / - | .069 / - | .016 / - | .525 / - |
| semble | .396 / .287 (.397 / .288) | .158 / .136 (.158 / .139) | .062 / .057 (.058 / .050) | .137 / .101 (.142 / .097) | .862 / .639 (.895 / .667) | .977 / .889 (.977 / .889) |
| semble-all | .446 / .336 (.446 / .341) | .192 / .170 (.192 / .173) | .309 / .198 (.302 / .183) | .156 / .106 (.141 / .100) | .860 / .637 (.895 / .661) | .977 / .889 (.977 / .889) |
| zvec-grep | .515 / .498 (.515 / .494) | .094 / .084 (.094 / .084) | .291 / .222 (.281 / .194) | .150 / .135 (.113 / .111) | .787 / .789 (.830 / .831) | .995 / .995 (.995 / .995) |
| zvec-grep-short | .515 / .193 (.515 / .189) | .094 / .084 (.094 / .084) | .291 / .178 (.281 / .175) | .150 / .102 (.113 / .088) | .787 / .709 (.830 / .755) | .995 / .995 (.995 / .995) |
| neo-grep | .583 / .476 (.579 / .471) | .191 / .154 (.191 / .148) | .306 / .190 (.285 / .167) | .144 / .105 (.121 / .083) | .903 / .847 (.907 / .852) | .987 / .943 (.987 / .943) |
| neo-grep-020 | .522 / .424 (.518 / .412) | .188 / .148 (.188 / .140) | .305 / .188 (.284 / .165) | .144 / .107 (.121 / .086) | .891 / .843 (.895 / .850) | .977 / .937 (.977 / .937) |

## Part 2: `iggy` and `galaxy`

| set | repository | commit | stars | tracked files | mostly | also |
| --- | --- | --- | ---: | ---: | --- | --- |
| `iggy` | [apache/iggy](https://github.com/apache/iggy) | `d7e166b15d` (2026-12-15) | 5.4k | 5,296 | Rust (2,658) | Java 677, C# 436, Go 268, TypeScript 260, Swift 112, md and mdx 151 |
| `galaxy` | [galaxyproject/galaxy](https://github.com/galaxyproject/galaxy) | `be4596bbce` (2026-12-15) | 1.9k | 9,630 | Python (2,882) | TypeScript 1,378, Vue 1,098, XML 942, yml 407, rst and md 502 |

Neither is among semble's 63 repositories. The languages differ from juju (Go), otp (Java) and t3code (TypeScript).

The method is that of 021: a seeded draw by file (seed 21), then the query, written from the code, then a search with ripgrep for further places. 150 queries, 25 per class, 10
with typos, 13 messages and 12 paraphrased options in `config-error`. The query files were hashed before the first tool ran on these trees (sha256 of
`queries.jsonl`: `iggy` `c2a75d94…`, `galaxy` `32dd0e1c…`) and did not change. Jev was not used; the blind pool is the second opinion.

| | `juju` | `otp` | `iggy` | `galaxy` |
| --- | ---: | ---: | ---: | ---: |
| spans / grade 2, first labels | 324 / 194 | 287 / 180 | 211 / 161 | 192 / 170 |
| files with a span | 271 | 243 | 184 | 164 |
| queries with more than one span | 68% | 56% | 28% | 19% |
| natural-language queries without a word of the target, of 112 | 58 | 66 | 57 | 70 |

Word overlap with a grade-2 span as in 021: queries of 25 that share no word / mean share of the query's words. The check now takes `snake_case` as an identifier too; the
numbers of `juju` and `otp` did not change by it.

| set | nl-code | nl-ident | docs | config-error | cross-lang-misc | symbol |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `iggy` | 19 / .03 | 14 / .13 | 6 / .29 | 7 / .53 | 11 / .19 | 0 / .94 |
| `galaxy` | 18 / .10 | 22 / .07 | 13 / .22 | 8 / .47 | 9 / .32 | 0 / .98 |

### Scores, first labels → with the blind pool

| set | system | file NDCG@10 | span NDCG@10 | file S@1 | span S@1 | file R@10 | span R@5 | r100L | lines top 5 |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| `iggy` | ripgrep | .123 → .127 | - | .100 → .107 | - | .163 | - | - | - |
| | semble default | .369 → .370 | .275 → .278 | .320 → .327 | .240 → .253 | .414 | .280 | .287 | 97 |
| | semble, all content | .398 → .405 | .296 → .305 | .340 → .353 | .260 → .280 | .464 | .312 | .319 | 103 |
| | zvec-grep, entities | .416 → .423 | .365 → .375 | .393 → .400 | .360 → .373 | .471 | .375 | .349 | 424 |
| | zvec-grep, printed | .416 → .423 | .335 → .337 | .393 → .400 | .333 → .340 | .471 | .329 | .353 | 39 |
| | neo-grep | .451 → .461 | .399 → .406 | .420 → .440 | .367 → .393 | .500 | .401 | .426 | 62 |
| | neo-grep-020 | .451 → .460 | .404 → .409 | .413 → .433 | .367 → .393 | .498 | .410 | .431 | 64 |
| `galaxy` | ripgrep | .104 → .104 | - | .067 → .067 | - | .146 | - | - | - |
| | semble default | .373 → .367 | .272 → .274 | .287 → .300 | .213 → .233 | .462 | .288 | .283 | 233 |
| | semble, all content | .413 → .409 | .284 → .292 | .327 → .340 | .233 → .260 | .526 | .307 | .302 | 192 |
| | zvec-grep, entities | .402 → .415 | .336 → .352 | .327 → .353 | .273 → .307 | .505 | .378 | .326 | 479 |
| | zvec-grep, printed | .402 → .415 | .287 → .303 | .327 → .353 | .233 → .260 | .505 | .324 | .362 | 42 |
| | neo-grep | .492 → .498 | .421 → .432 | .407 → .440 | .333 → .380 | .576 | .467 | .486 | 62 |
| | neo-grep-020 | .482 → .488 | .412 → .424 | .393 → .427 | .320 → .367 | .580 | .444 | .490 | 62 |

Recall, r100L and lines are with the fair labels. With the first labels neo-grep minus zvec-grep on `iggy` was file +.035 [-.001, +.073], span +.034
[-.000, +.073]; on `galaxy` file +.078 [+.034, +.125] (against semble all content), span +.085 [+.040, +.130]. So the pool did not make the result.

Per class, file / span NDCG@10, fair labels with the first ones in brackets:

`iggy`

| system | config-error | cross-lang-misc | docs | nl-code | nl-ident | symbol |
| --- | --- | --- | --- | --- | --- | --- |
| ripgrep | .050 / - | .005 / - | .020 / - | .000 / - | .025 / - | .661 / - |
| semble | .427 / .337 (.421 / .350) | .040 / .040 (.040 / .040) | .038 / .038 (.012 / .012) | .009 / .000 (.009 / .000) | .723 / .419 (.750 / .414) | .983 / .830 (.985 / .836) |
| semble-all | .469 / .345 (.452 / .347) | .112 / .105 (.105 / .105) | .132 / .124 (.100 / .080) | .000 / .000 (.000 / .000) | .734 / .428 (.748 / .411) | .983 / .830 (.985 / .836) |
| zvec-grep | .366 / .290 (.356 / .266) | .102 / .102 (.081 / .081) | .211 / .196 (.176 / .160) | .010 / .004 (.005 / .000) | .860 / .739 (.893 / .769) | .988 / .918 (.985 / .914) |
| zvec-grep-short | .366 / .161 (.356 / .146) | .102 / .081 (.081 / .081) | .211 / .179 (.176 / .160) | .010 / .004 (.005 / .000) | .860 / .720 (.893 / .750) | .988 / .878 (.985 / .874) |
| neo-grep | .446 / .322 (.425 / .305) | .152 / .152 (.130 / .130) | .242 / .222 (.205 / .205) | .028 / .013 (.013 / .000) | .909 / .764 (.939 / .791) | .991 / .965 (.991 / .965) |
| neo-grep-020 | .444 / .331 (.423 / .317) | .147 / .147 (.125 / .125) | .252 / .233 (.219 / .219) | .029 / .013 (.013 / .000) | .893 / .757 (.931 / .790) | .993 / .971 (.994 / .972) |

`galaxy`

| system | config-error | cross-lang-misc | docs | nl-code | nl-ident | symbol |
| --- | --- | --- | --- | --- | --- | --- |
| ripgrep | .027 / - | .000 / - | .000 / - | .000 / - | .021 / - | .577 / - |
| semble | .395 / .302 (.395 / .302) | .121 / .121 (.102 / .102) | .055 / .000 (.055 / .000) | .056 / .027 (.061 / .032) | .701 / .376 (.753 / .377) | .873 / .817 (.873 / .817) |
| semble-all | .409 / .310 (.401 / .301) | .147 / .147 (.131 / .131) | .277 / .082 (.277 / .052) | .044 / .027 (.049 / .032) | .701 / .369 (.750 / .374) | .873 / .817 (.873 / .817) |
| zvec-grep | .379 / .326 (.361 / .297) | .114 / .090 (.089 / .089) | .312 / .154 (.300 / .115) | .077 / .055 (.053 / .030) | .714 / .619 (.713 / .616) | .897 / .870 (.897 / .870) |
| zvec-grep-short | .379 / .188 (.361 / .176) | .114 / .090 (.089 / .089) | .312 / .089 (.300 / .065) | .077 / .046 (.053 / .030) | .714 / .533 (.713 / .494) | .897 / .870 (.897 / .870) |
| neo-grep | .520 / .448 (.502 / .433) | .259 / .259 (.231 / .231) | .300 / .152 (.296 / .135) | .051 / .044 (.033 / .033) | .891 / .719 (.917 / .724) | .970 / .970 (.970 / .970) |
| neo-grep-020 | .505 / .434 (.486 / .419) | .275 / .275 (.248 / .248) | .300 / .151 (.297 / .134) | .050 / .044 (.033 / .033) | .883 / .722 (.912 / .725) | .916 / .916 (.916 / .916) |

Split by overlap, file / span NDCG@10, fair labels ("no word": no word shared with a grade-2 span; a new grade-2 span can move a query to the rest):

| system | `juju` no word (58) | rest (92) | `otp` no word (66) | rest (84) | `iggy` no word (56) | rest (94) | `galaxy` no word (67) | rest (83) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| semble default | .166 / .116 | .493 / .421 | .279 / .197 | .552 / .473 | .173 / .087 | .487 / .391 | .248 / .103 | .463 / .411 |
| semble, all content | .176 / .126 | .552 / .468 | .298 / .201 | .641 / .538 | .177 / .094 | .541 / .431 | .249 / .105 | .537 / .443 |
| zvec-grep, entities | .208 / .155 | .611 / .522 | .278 / .265 | .625 / .602 | .212 / .189 | .548 / .485 | .264 / .196 | .538 / .479 |
| zvec-grep, printed | .208 / .154 | .611 / .462 | .278 / .232 | .625 / .490 | .212 / .180 | .548 / .430 | .264 / .161 | .538 / .417 |
| neo-grep | .209 / .165 | .747 / .686 | .308 / .263 | .685 / .601 | .248 / .208 | .589 / .524 | .309 / .211 | .651 / .610 |
| neo-grep-020 | .224 / .176 | .718 / .659 | .305 / .262 | .661 / .582 | .242 / .204 | .589 / .530 | .307 / .214 | .634 / .593 |

### Cost

| system | set | index, wall | index, CPU | index, peak RSS | index on disk | query p50 / p95 | RSS while querying |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| ripgrep | `iggy` | none | none | none | none | 62.0 / 171.0 ms | 33 MB |
| | `galaxy` | none | none | none | none | 49.2 / 78.3 ms | 32 MB |
| semble default | `iggy` | 15.2 s | - | 1,956 MB | in memory | 12.2 / 107.8 ms | 1,956 MB |
| | `galaxy` | 8.3 s | - | 1,191 MB | in memory | 9.0 / 77.3 ms | 1,191 MB |
| semble, all content | `iggy` | 18.3 s | - | 2,023 MB | in memory | 12.2 / 97.3 ms | 2,023 MB |
| | `galaxy` | 13.0 s | - | 1,449 MB | in memory | 15.4 / 142.8 ms | 1,449 MB |
| zvec-grep | `iggy` | 107.5 s | 252.3 s | 2,008 MB | 733 MB | 24.7 / 37.0 ms | daemon 845 MB |
| | `galaxy` | 88.1 s | 174.7 s | 1,787 MB | 583 MB | 22.4 / 34.1 ms | daemon 760 MB |
| neo-grep | `iggy` | 2.5 s | 14.8 s | 250 MB | 47 MB | 9.0 / 13.3 ms | 31 MB |
| | `galaxy` | 1.8 s | 10.0 s | 260 MB | 44 MB | 9.1 / 13.8 ms | 36 MB |
| neo-grep-020 | `iggy` | same index | | | | 9.3 / 13.3 ms | 34 MB |
| | `galaxy` | same index | | | | 9.4 / 13.8 ms | 38 MB |

A by-product, not a speed claim: the machine was shared (load 9 to 15 on 9 cores), the runs were not repeated and the CPU time of the queries was not recorded.
ripgrep, zvec-grep and neo-grep start a process per query; semble runs in process, its index time is the first call and its RSS is the peak of the whole run. For `juju` and `otp`
neo-grep's index took 2.1 and 0.7 s wall, 12.4 and 3.9 s CPU, 214 and 149 MB. zvec-grep indexed 8,157 of 8,160 files of `galaxy` (3 binary fixtures fail); semble skips files over 1 MB.

### Exact and structural search

30 ripgrep and 15 ast-grep checks per repository (`exact.jsonl`, `structural.jsonl`, written before any `ng` run there), run by
[023](../023-heldout-exact/README.md)'s `run.py`, fastest of three, back to back, load 11 to 12. Per check: `results-023.tsv`.

| | same output | wall lower | CPU lower | total wall | total CPU |
| --- | --- | --- | --- | --- | --- |
| `ng grep` against ripgrep, 60 checks | 60 | 60 | 60 | 709 to 240 ms | 1807 to 466 ms |
| `ng ast` against ast-grep, 30 checks | 30 | 29 | 29 | 6242 to 2862 ms | 39530 to 17916 ms |

The one that is not lower is `iggy-st-14`: 107 against 102 ms wall, 664 against 646 ms CPU.

## Biases that remain

1. **One model wrote the queries, the labels and the verdicts.** Blind means blind to the source, not a second person.
2. **`juju` and `otp` were not fully blind**, see part 1. Quote `iggy` and `galaxy` when the question is about neo-grep.
3. The aggregate scores of `iggy` and `galaxy` with the first labels were seen before the judging, but no result of a single query. A path or the kind of file can still hint at a tool
   (semble default has no documents).
4. **The short view can hide an answer.** A candidate rejected from its six lines was not opened. This is the same for all systems.
5. **The pool is the top 5, NDCG looks at 10.** Places at rank 6 to 10 that nobody labeled count as wrong, for all systems. semble default, ripgrep and the printed
   lines of zvec-grep did not get their own share of the pool. Systems that a future recipe is compared with have their top 5 judged; **the new recipe does not**, so its score is a lower bound.
   Add its top 5 to the pool before a close decision.
6. **A whole entity counts as a hit wherever the answer is in it.** zvec-grep's entities are 362 lines in the top 5 against 64 of neo-grep. At the lines it prints, its span NDCG@10 is
   .340 instead of .390.
7. 150 queries give about ±.04 on one set. A difference between two sets is not a difference between two languages.
8. `nl-code` avoids the words of the target on purpose and is near the floor. The means would be higher with ordinary queries.
9. In `iggy` the same type exists in up to seven SDKs. They are grade 1, and not every one is labeled. In `galaxy` an option is documented in three places (schema, rst, sample); all three are
   grade 2. `config/*.sample` are symlinks and not targets.
10. ripgrep has file scores only: it ranks files by the number of matches.

## Files

| file | what |
| --- | --- |
| `iggy/`, `galaxy/` | `queries.jsonl` (first labels), `queries-fair.jsonl` (with the pool; the harness uses it), `exact.jsonl`, `structural.jsonl` |
| `../021-heldout-sets/{juju,otp}/queries-fair.jsonl` | the same for the first pair; the old `queries.jsonl` is unchanged. A label from the pool has `by: pool-025` |
| `queries_iggy.txt`, `queries_galaxy.txt` | the hand-written source |
| `verdicts_<set>.txt` | the accepted candidates, with the reason for the new pair |
| `pooled_<set>.jsonl` | every candidate with its grade (0: rejected) and, joined afterwards, its sources |
| `pool.py` | `build`, `show`, `full`, `join` |
| `scores.py`, `known.py` | old against fair with the bootstrap; `juju` and `otp` without the places known before |

The draw, the validator and the checks are 021's scripts, which now know all four repositories.

```bash
cd experiments/bench
for r in iggy galaxy; do mise x -- uv run t3.py sync --scope $r; done
mise x -- uv run python ../021-heldout-sets/validate.py --recompute
mise x -- uv run --with numpy python ../025-fair-labels/scores.py juju otp iggy galaxy
```
