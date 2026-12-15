# 034: blind judgment of what recipe 031 returns and nobody had seen

031 left 77 results in the held-out top 5 without a verdict. They counted as wrong, so its numbers were a lower bound. This round judged them blind.

1. **The lower bound was nearly exact: 2 of the 77 are accepted**, one grade 2 and one grade 1. No NDCG@10 of neo-grep moves by more than .001 on a set.
2. **One comparison crosses zero: `otp`, file NDCG@10**, +.031 [-.000, +.063] → +.033 [+.001, +.065]. By the interval that is won. **Do not quote it as a win**: it rests on one label that its judge was unsure of, and without it the
   interval is [-.001, +.063]. See [the check](#otp-at-file-level).
3. **The other ties stay ties**: `otp` at span level, `docs` at file level, `nl-code` at both levels. `otp` symbols at span level stay lost, -.042 [-.089, -.003].
4. **The judge agrees with the earlier verdicts**: 98.3% of 578 hidden ones, kappa .92.
5. **semble default had a larger gap than neo-grep**: 618 results in its top 5 were never judged, because 025 gave it no share of the pool. They were judged here too; 5 are accepted.

The judge of this round did not change, tune or debug neo-grep. Binary: `main` at `93f3b48`, recipe 031. semble 0.9.1, zvec-grep 0.3.1.

## Result

"Before" and "after" score the same runs, without and with the labels of this round. Paired bootstrap over queries, 10,000 draws, 95%. Won: the whole interval is above zero. Lost: below. The best other tool is the one with the
highest mean, out of the four other columns. Set by class: [scores.txt](results/scores.txt).

### File NDCG@10, before → after

| queries | neo-grep (031) | semble default | semble, all content | zvec-grep, entities | zvec-grep, printed |
| --- | --- | --- | --- | --- | --- |
| `juju` | .543 → .543 | .367 → .367 | .407 → .407 | .455 → .455 | .455 → .455 |
| `otp` | .521 → .520 | .432 → .430 | .490 → .487 | .472 → .471 | .472 → .471 |
| `iggy` | .461 → .462 | .370 → .370 | .405 → .405 | .423 → .423 | .423 → .423 |
| `galaxy` | .503 → .503 | .367 → .367 | .409 → .408 | .415 → .414 | .415 → .414 |
| **all 600** | .507 → .507 | .384 → .384 | .428 → .427 | .441 → .441 | .441 → .441 |
| config-error | .528 → .527 | .436 → .432 | .461 → .458 | .432 → .430 | .432 → .430 |
| cross-lang-misc | .222 → .222 | .096 → .096 | .135 → .135 | .115 → .115 | .115 → .115 |
| docs | .318 → .319 | .056 → .057 | .257 → .258 | .272 → .273 | .272 → .273 |
| nl-code | .076 → .076 | .072 → .074 | .066 → .065 | .092 → .091 | .092 → .091 |
| nl-ident | .907 → .906 | .743 → .742 | .746 → .745 | .777 → .775 | .777 → .775 |
| symbol | .990 → .990 | .901 → .901 | .901 → .901 | .960 → .960 | .960 → .960 |

| neo-grep minus the best other | before | | after | |
| --- | --- | --- | --- | --- |
| `juju` | +.088 [+.045, +.132] zvec-grep | won | +.088 [+.045, +.132] zvec-grep | won |
| `otp` | +.031 [-.000, +.063] semble-all | tie | +.033 [+.001, +.065] semble-all | **won** |
| `iggy` | +.038 [+.003, +.078] zvec-grep | won | +.038 [+.003, +.078] zvec-grep | won |
| `galaxy` | +.088 [+.041, +.138] zvec-grep | won | +.089 [+.042, +.139] zvec-grep | won |
| **all 600** | +.066 [+.045, +.087] zvec-grep | won | +.066 [+.045, +.087] zvec-grep | won |
| config-error | +.067 [+.014, +.119] semble-all | won | +.069 [+.016, +.123] semble-all | won |
| cross-lang-misc | +.087 [+.037, +.139] semble-all | won | +.087 [+.037, +.139] semble-all | won |
| docs | +.046 [-.012, +.109] zvec-grep | tie | +.046 [-.012, +.109] zvec-grep | tie |
| nl-code | -.016 [-.059, +.024] zvec-grep | tie | -.016 [-.059, +.024] zvec-grep | tie |
| nl-ident | +.130 [+.083, +.182] zvec-grep | won | +.131 [+.084, +.183] zvec-grep | won |
| symbol | +.030 [+.003, +.064] zvec-grep | won | +.030 [+.003, +.064] zvec-grep | won |

### Span NDCG@10, before → after

| queries | neo-grep (031) | semble default | semble, all content | zvec-grep, entities | zvec-grep, printed |
| --- | --- | --- | --- | --- | --- |
| `juju` | .499 → .500 | .303 → .307 | .336 → .337 | .380 → .382 | .343 → .345 |
| `otp` | .466 → .467 | .351 → .353 | .389 → .390 | .454 → .453 | .377 → .385 |
| `iggy` | .419 → .419 | .278 → .278 | .305 → .306 | .375 → .376 | .337 → .337 |
| `galaxy` | .450 → .450 | .274 → .276 | .292 → .293 | .352 → .351 | .303 → .304 |
| **all 600** | .458 → .459 | .301 → .303 | .331 → .332 | .390 → .390 | .340 → .343 |
| config-error | .459 → .464 | .337 → .346 | .360 → .365 | .377 → .379 | .185 → .205 |
| cross-lang-misc | .203 → .203 | .083 → .083 | .120 → .120 | .096 → .097 | .085 → .086 |
| docs | .246 → .245 | .040 → .040 | .154 → .155 | .182 → .182 | .149 → .149 |
| nl-code | .051 → .051 | .042 → .045 | .043 → .043 | .063 → .063 | .053 → .052 |
| nl-ident | .813 → .812 | .488 → .488 | .489 → .489 | .688 → .686 | .641 → .639 |
| symbol | .978 → .978 | .818 → .818 | .818 → .818 | .936 → .936 | .926 → .926 |

| neo-grep minus the best other | before | | after | |
| --- | --- | --- | --- | --- |
| `juju` | +.119 [+.075, +.163] zvec-grep | won | +.118 [+.075, +.162] zvec-grep | won |
| `otp` | +.012 [-.025, +.048] zvec-grep | tie | +.015 [-.021, +.050] zvec-grep | tie |
| `iggy` | +.044 [+.006, +.085] zvec-grep | won | +.042 [+.004, +.084] zvec-grep | won |
| `galaxy` | +.098 [+.051, +.146] zvec-grep | won | +.099 [+.052, +.147] zvec-grep | won |
| **all 600** | +.068 [+.047, +.090] zvec-grep | won | +.068 [+.047, +.090] zvec-grep | won |
| config-error | +.082 [+.031, +.138] zvec-grep | won | +.085 [+.035, +.140] zvec-grep | won |
| cross-lang-misc | +.083 [+.035, +.133] semble-all | won | +.083 [+.034, +.132] semble-all | won |
| docs | +.064 [+.004, +.127] zvec-grep | won | +.063 [+.003, +.126] zvec-grep | won |
| nl-code | -.012 [-.048, +.020] zvec-grep | tie | -.012 [-.048, +.020] zvec-grep | tie |
| nl-ident | +.125 [+.069, +.185] zvec-grep | won | +.126 [+.070, +.186] zvec-grep | won |
| symbol | +.042 [+.008, +.082] zvec-grep | won | +.042 [+.008, +.082] zvec-grep | won |

Every comparison that is won here is won against each of the other tools, not only the best one ([check.txt](results/check.txt)).

### `otp` at file level

| file NDCG@10, neo-grep minus semble with all content, 200,000 draws | |
| --- | --- |
| before | +.031 [-.001, +.063] |
| after | +.033 [+.001, +.065] |
| after, without the label of candidate 519 | +.031 [-.001, +.063] |
| after, and this judge's verdicts for the earlier results too | +.031 [-.001, +.063] |

- Two queries changed. `otp-config-01` gives nearly all of it: 0 → +.264.
- Candidate 519 is `FeedPartitionedMapTest`, the test of the asked exception, grade 2. **neo-grep returned lines 10 to 17 of it, the answer is in 66 to 73.** The pool shows the whole class, so the file counts and the span does not.
- The judge named 519 as unsure before the sources were known: the test checks the type of the exception, not the message.
- Leaving out any one of 37 of the 150 queries also puts the lower bound at or below zero.

## Method

That of [025](../025-fair-labels/README.md#method-of-the-blind-pool), with these differences.

1. **Runs.** All tools ran again ([run.sh](run.sh)). neo-grep and zvec-grep gave the stored hits on every query. semble differs in 5 of 1,200, in the top 5 in one. The 77 results are exactly those of 031's `unjudged.jsonl`.
2. **What is new.** A result in a top 5 that shares no line with a label or a candidate of 025: neo-grep 77, semble default 618, printed lines of zvec-grep 36, semble with all content 0, zvec-grep's entities 0. Together 728
   candidates after merging overlaps.
3. **What was mixed in.** For the 70 queries where neo-grep has a new result: every result of semble and zvec-grep in the top 5 that was judged before, 578 candidates, with the verdicts hidden. Of them 74 have a label and 504 were rejected.
4. **One form for all.** Path, line range and text, grown to the definition around the result as in 025, shuffled within the query. The text was shown in full (025: six lines, the rest on demand), up to 240 lines. New results have a
   median of 18 lines (neo-grep) and 23 (the others), the old ones 17. A new candidate stops where an earlier judged place begins, so no earlier verdict can change.
5. **The judges.** 12 runs of `claude-opus-5-5` at high effort, each with one file of the pool, its repository and [judge.md](judge.md). They did not see the labels of a query, the sources, or which candidates were judged before. Their
   transcripts show that each read every line of its file and opened nothing but the brief, the pool and the repository. They ran inside this project, so they could know its name. **None recognised a source: 0 of 1,306 candidates.**
6. **Order.** The pool, the rules of `join` and `scores.py` were committed before the judging (`306f4c1`), the verdicts before the sources were joined (`448c6d7`). No verdict changed after that. Labels have `by: pool-034`.

## Calibration

| hidden earlier verdict | now 0 | now 1 | now 2 |
| --- | ---: | ---: | ---: |
| rejected, 504 | **500** | 4 | 0 |
| grade 1, 8 | 5 | **1** | 2 |
| grade 2, 66 | 1 | 3 | **62** |

| | candidates | accepted or not: the same | kappa | same grade |
| --- | ---: | ---: | ---: | ---: |
| all | 578 | 98.3% | .92 | 97.4% |
| from semble default | 304 | 98.4% | .94 | 97.4% |
| from semble, all content | 347 | 98.0% | .92 | 96.8% |
| from zvec-grep, entities | 339 | 97.9% | .93 | 97.1% |
| `juju` / `otp` / `iggy` / `galaxy` | 192 / 104 / 127 / 155 | 99.0 / 95.2 / 99.2 / 98.7% | | |

The judge is neither milder nor stricter: 4 rejected places are now accepted, 6 accepted ones are now rejected. **Grade 1 is not reliable**: 3 of 8 were accepted again. `otp`, where the close comparison is, agrees least.

## What was accepted

| | candidates | grade 2 | grade 1 |
| --- | ---: | ---: | ---: |
| neo-grep | 77 | 1 | 1 |
| semble default | 618 | 0 | 5 |
| zvec-grep, printed lines | 35 | 0 | 16 |
| all (one is from two tools) | 728 | 1 | 21 |

By set: `juju` 7, `otp` 9, `iggy` 2, `galaxy` 4, in 22 queries.

**15 of the 21 grade-1 labels are an artefact of the pool.** They end on the line before an older label: the passage has the check that raises a message and was cut right before the message. All 15 come from the printed lines of
zvec-grep, one also from semble. The brief says that a neighbour without the answer is grade 0; candidate 883, cut in the same way, got 0. The verdicts stay as given. They raise the span NDCG@10 of zvec-grep's printed lines
in `config-error` from .185 to .205, which is never the best other tool there.

With only the grade 2 of this round, or with this judge's verdicts for the earlier results as well, every comparison of the two tables keeps its outcome, except `otp` at file level in the second case (a tie).

## Limits

1. **The judge is a model, as in 021 and 025.** Agreement with the earlier verdicts shows that the judgment repeats, not that it is right. An error that both share stays hidden.
2. The author of the pool knew a few of the 77 places and some verdicts of 025 before writing the brief, but judged nothing.
3. **Each candidate was judged once**, by one run. There is no second opinion inside this round.
4. **The calibration covers the results of semble and zvec-grep in 70 queries**, 56 of the 77 neo-grep results being in `symbol` and `nl-ident`. Grade 1 is rare in it, 8 places.
5. **Blind to the source, not to the form.** A new candidate stops before a judged place and can look cut off. That may hint at "new", not at a tool. Printed lines of zvec-grep are the ones cut most often.
6. **Only the top 5 is judged, NDCG looks at 10.** Unlabeled places at rank 6 to 10 still count as wrong, for every tool.
7. **The growth to a definition helps at file level**: a file counts even if the result shows another part of it, as in candidate 519.
8. `iggy` and `galaxy` were run a second time with the same recipe, for this judgment. Nobody tuned on them and the result is the same, but the judges and this report have now seen some of their queries. No failure was passed on to the design of neo-grep.
9. **11 comparisons per level at 95%** and no correction for their number. An interval that ends at .001 is not evidence.
10. The order of the bootstrap draws moves a bound by about .0003.

## Files

From this directory, with `P="mise x -- uv run --project ../bench --with numpy python"`.

| file | what |
| --- | --- |
| `run.sh`, `results/<tool>-<set>.json` | the runs |
| `$P pool.py build` | the pool and its sources into `_cache/034`. The text is not stored here, the same command gives the same files |
| `judge.md`, `verdicts/<part>.txt` | the brief, and one line per candidate |
| `$P pool.py join` | verdicts to `queries-fair.jsonl` of the four sets, [pooled.jsonl](pooled.jsonl) (every candidate with sources, earlier and present grade) and [join.txt](results/join.txt) |
| `$P scores.py`, `$P check.py` | [scores.txt](results/scores.txt) and [check.txt](results/check.txt) |

The next recipe is compared with `025-fair-labels/pooled_<set>.jsonl` **and** `pooled.jsonl` to find its unjudged results.
