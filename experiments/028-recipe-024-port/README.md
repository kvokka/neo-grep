# 028: recipe 024 in `ng search`, and the decision between 017, 020 and 024

**024 is the only recipe now.** It beats semble on semble's benchmark as 020 did (.8856 against .8556, +.030 [+.013, +.048]), and it loses nothing to 017 on the 600 held-out queries
(+.001 file, +.002 span) and on t3code (+.003 / +.003). The tables of 017 and 020 and `NG_RECIPE` are gone. Still ties with other tools: `otp`, `iggy` at span level, `nl-code`
([below](#what-is-still-a-tie-or-a-loss)).

## 1. Port against the reference

Commit `00ed293`, frozen before any held-out run.

| NDCG@10, tuning halves of 024 | reference lists, harness scorer | `ng`, from the index | difference | same top 10 |
| --- | ---: | ---: | ---: | ---: |
| semble set, 41 repositories, 817 queries | .8906 | .8906 | .0000 | 762 of 817 |
| t3code file / span, 107 queries | .8282 / .7525 | .8282 / .7525 | .0000 / .0000 | 96 of 107 |

- The reference is `recipe-top10.json`: the frozen weights of [model.json](../024-one-recipe/model.json), fitted on these halves. The .8889 and .8260 / .7521 in the README of 024 are held-out folds.
- golden.json of 024: gate, number of candidates, all 13 features (to 1e-4) and the top 10 are the same for 19 of 19 queries on flask and express.
- The fixture of 019 checks 024 in `cargo test`: its 19 queries have the gate open, half open, shut by the words, and shut by the one definition (`Scheduler`).
- The index gives byte for byte what the in-memory pipeline gives: 1,491 of 1,491 queries (1,251 of semble's benchmark, 240 of t3code).
- `said` is computed where Shimmer has the text in hand, and only when the idf part of the gate is above 0.

## 2. Cost

[022's cost.py](../022-recipe-020-port/cost.py): t3code with `.repos/`, one binary, recipes in turns, 9 cores. Median, 95th percentile in brackets.

| | 017 | 020 | **024** |
| --- | ---: | ---: | ---: |
| **warm query, wall** | 8.7 ms (12.4) | 8.9 ms (12.3) | **8.9 ms (12.2)** |
| warm query, CPU | 21.3 ms (26.3) | 21.5 ms (25.7) | 21.7 ms (25.6) |
| **warm query, peak RSS** | 29.5 MB (35.8) | 30.6 MB (37.8) | **30.2 MB (35.7)** |
| the 41 queries of up to 3 words: wall | 8.1 ms (11.9) | 8.6 ms (10.5) | 8.4 ms (10.8) |
| the same: CPU | 19.7 ms (22.4) | 21.0 ms (23.0) | 20.8 ms (23.5) |
| the same: peak RSS | 30.8 MB (35.7) | 34.8 MB (38.9) | **32.0 MB (36.7)** |

- **Both limits hold**: 10 ms and 40 MB, RSS also at the 95th percentile of short queries. 024 reads the table of `path_vec` less often than 020, because the words of the query shut the gate.
- **`said` costs .46 ms of CPU on short queries (standard error .06) and .08 ms (.05) on queries of more than 8 words**, where the idf sum has mostly shut the gate already. Measured as the same binary
  against one that computes it twice, 12 rounds in turns. CPU is spread over the threads that score the texts.
- A second run, with other work on the machine (load 15), had 24.4, 23.4 and 25.3 ms wall and 23.3, 24.1 and 24.2 ms CPU for 017, 020 and 024. Under such a load no recipe stays under 10 ms.
- Index, build and binary are the same for all three.

## 3. The decision

One run per set with commit `00ed293`, nothing tuned after it. Held-out sets with the fair labels of [025](../025-fair-labels/README.md). Intervals: paired bootstrap, 10,000 draws; on semble's benchmark
repositories are drawn first, then their queries. All tables: [decision.txt](results/decision.txt).

| condition | 024 | |
| --- | --- | --- |
| (a) semble's benchmark, ahead of semble's default, interval above zero | .8856 against .8556: +.030 [+.013, +.048] | yes |
| (b) 600 held-out queries, not more than .005 below 017 | file +.001 [-.002, +.004], span +.002 [-.001, +.006] | yes |
| (c) t3code, not more than .005 below 017 | file +.003 [-.001, +.008], span +.003 [-.001, +.007] | yes |

So the careful gate that 024 holds in reserve was not tried.

| 024 minus 017 | file NDCG@10 | span NDCG@10 | file success@1 | span success@1 | lines top 5 | same top 10 |
| --- | --- | --- | --- | --- | ---: | ---: |
| `juju` | +.000 [-.008, +.010] | +.001 [-.008, +.011] | +.007 | +.007 | 68 / 69 | 92 of 150 |
| `otp` | -.001 [-.003, +.001] | +.000 [-.003, +.003] | .000 | .000 | 65 / 65 | 117 of 150 |
| `iggy` | -.001 [-.004, +.002] | +.002 [-.003, +.008] | -.007 | .000 | 63 / 62 | 88 of 150 |
| `galaxy` | +.004 [-.003, +.012] | +.005 [-.003, +.015] | +.007 | +.013 | 61 / 62 | 108 of 150 |
| **all 600** | **+.001 [-.002, +.004]** | **+.002 [-.001, +.006]** | +.002 [-.007, +.010] | +.005 [-.005, +.015] | 64 / 64 | 405 of 600 |
| t3code | +.003 [-.001, +.008] | +.003 [-.001, +.007] | +.013 [+.000, +.029] | +.013 [+.000, +.029] | 57 / 57 | 155 of 240 |
| semble's benchmark | +.038 [+.024, +.052] | | +.072 [+.041, +.103] | | | |

- **On large repositories 024 is a tie with 017, not a gain.** The gain is on semble's benchmark.
- Against 020: held out +.010 [+.005, +.016] file and +.009 [+.004, +.015] span, t3code +.011 [+.002, +.021] and +.010 [+.001, +.020], semble's benchmark -.002 [-.007, +.003].
- **The halves.** 024 was tuned on the dev halves. On the others it does not lose its lead:

| NDCG@10 | 024 | 017 | 020 | semble default | 024 minus semble | 024 minus 017 |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| semble's benchmark, dev, 41 repositories | .8906 | .8585 | .8938 | .8661 | +.025 [+.005, +.045] | +.032 [+.017, +.048] |
| semble's benchmark, test, 22 repositories | .8762 | .8286 | .8754 | .8361 | +.040 [+.008, +.075] | +.048 [+.022, +.075] |
| t3code, dev, 107 queries, file / span | .828 / .753 | .825 / .750 | .822 / .747 | .543 / .452 | | +.003 / +.003 |
| t3code, test, 133 queries, file / span | .778 / .671 | .775 / .668 | .764 / .658 | .513 / .427 | | +.003 / +.003 |

Per class, 024 minus 017, file / span NDCG@10, `*` = the interval excludes zero:

| | config-error | cross-lang-misc | docs | nl-code | nl-ident | symbol |
| --- | --- | --- | --- | --- | --- | --- |
| `juju` | -.014 / -.014 | +.001 / +.001 | -.007 / -.009 | .000 / .000 | +.022 / +.029 | -.001 / -.001 |
| `otp` | .000 / .000 | .000 / .000 | .000 / .000 | .000 / .000 | .000 / +.001 | -.006 / -.001 |
| `iggy` | +.001 / +.011 | .000 / .000 | -.001 / .000 | .000 / .000 | -.010* / -.010 | +.005 / +.009 |
| `galaxy` | +.006 / +.009 | .000 / .000 | .000 / -.001 | -.006 / -.006 | +.009 / +.014 | +.015 / +.015 |
| all 600 | -.002 / +.001 | .000 / .000 | -.002 / -.003* | -.001 / -.001 | +.005 / +.009 | +.003 / +.006 |
| t3code | +.020 / +.017 | +.003 / +.003 | -.005 / -.005 | .000 / .000 | +.002 / +.002 | .000 / .000 |

The loss of 020 on symbols (.950 file on the 600 queries) is gone: .988, 017 has .985.

**The numbers of 024 on the held-out sets are a lower bound.** The label pool was built before it existed. Of its 3,000 results in the top 5, 18 have no label and were never judged: `juju` 9, `otp` 1,
`iggy` 7, `galaxy` 1. They are in [unjudged.jsonl](unjudged.jsonl) for a referee, and nobody has judged them here. A result counts as judged if it shares a line with a candidate of 025's pool for that query.

**After the decision** `R017`, `R020`, `Recipe`, `NG_RECIPE`, the expected values of 017 and 020 for queries and the harness tool `neo-grep-020` were deleted. The binary prints byte for byte what the frozen
one printed with 024: 1,491 of 1,491 queries of semble's benchmark and t3code.

## 4. The default against everyone

NDCG@10, file / span (semble's benchmark has file labels only):

| | semble's benchmark | t3code | `juju` | `otp` | `iggy` | `galaxy` | lines in top 5: t3code, 600 held out |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`ng search` (024)** | **.8856** | **.800 / .707** | **.539 / .486** | **.518** / .452 | **.461 / .408** | **.502 / .437** | 57, 64 |
| semble 0.9.1, default (code only) | .8556 | .527 / .438 | .367 / .303 | .432 / .351 | .370 / .278 | .367 / .274 | 79, 127 |
| semble 0.9.1, all content | .8502 | .647 / .549 | .407 / .336 | .490 / .389 | .405 / .305 | .409 / .292 | 74, 116 |
| zvec-grep, whole entities | not run | .642 / .569 | .455 / .380 | .472 / **.454** | .423 / .375 | .415 / .352 | 804, 362 |
| zvec-grep, printed lines | not run | .642 / .535 | .455 / .343 | .472 / .377 | .423 / .337 | .415 / .303 | 36, 40 |
| ripgrep, OR of the words | .5926 | .088 / - | .104 / - | .122 / - | .127 / - | .104 / - | - |

Success@1, file / span:

| | semble's benchmark | t3code | `juju` | `otp` | `iggy` | `galaxy` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| **`ng search` (024)** | **.804** | **.754 / .688** | **.527 / .513** | **.500** / .447 | **.433 / .393** | **.447 / .393** |
| semble default | .746 | .425 / .375 | .340 / .273 | .413 / .327 | .327 / .253 | .300 / .233 |
| semble all content | not stored | .500 / .442 | .367 / .307 | .467 / .373 | .353 / .280 | .340 / .260 |
| zvec-grep, whole entities | not run | .579 / .537 | .420 / .387 | .473 / **.473** | .400 / .373 | .353 / .307 |
| zvec-grep, printed lines | not run | .579 / .525 | .420 / .360 | .473 / .407 | .400 / .340 | .353 / .260 |
| ripgrep | .368 | .042 / - | .073 / - | .067 / - | .107 / - | .067 / - |

`ng search` minus the best other tool of the set. S: semble default, A: semble all content, Z: zvec-grep with whole entities.

| | file NDCG@10 | span NDCG@10 | file success@1 | span success@1 |
| --- | --- | --- | --- | --- |
| semble's benchmark | **+.030 [+.013, +.048]** S | | **+.057 [+.023, +.095]** S | |
| t3code | **+.153 [+.119, +.187]** A | **+.139 [+.097, +.182]** Z | **+.175 [+.121, +.229]** Z | **+.150 [+.096, +.208]** Z |
| `juju` | **+.084 [+.042, +.128]** Z | **+.105 [+.064, +.148]** Z | **+.107 [+.047, +.167]** Z | **+.127 [+.067, +.187]** Z |
| `otp` | +.028 [-.003, +.060] A | -.002 [-.040, +.035] Z | +.027 [-.027, +.080] Z | -.027 [-.080, +.027] Z |
| `iggy` | **+.038 [+.002, +.077]** Z | +.033 [-.003, +.073] Z | +.033 [-.013, +.080] Z | +.020 [-.033, +.073] Z |
| `galaxy` | **+.087 [+.040, +.137]** Z | **+.085 [+.041, +.130]** Z | **+.093 [+.033, +.160]** Z | **+.087 [+.033, +.147]** Z |
| all 600 held out | **+.064 [+.043, +.085]** Z | **+.056 [+.035, +.076]** Z | **+.065 [+.037, +.093]** Z | **+.052 [+.023, +.080]** Z |

Bold: the interval is above zero.

### What is still a tie or a loss

- **`otp` is a tie on every metric**, at span level just below zvec-grep's whole entities, which return 399 lines in the top 5 against 65.
- **`iggy` is a tie** on everything but file NDCG@10, and that interval starts at .002.
- **semble's symbol queries: .950 against .956 of semble**, -.006 [-.029, +.016], a tie. Semantic +.042 [+.026, +.057] and architecture +.028 [+.003, +.052] are wins.
- Per class, 024 minus the best other tool, file / span NDCG@10, `*` = the interval excludes zero. A minus is a class where another tool has the higher number:

| | config-error | cross-lang-misc | docs | nl-code | nl-ident | symbol |
| --- | --- | --- | --- | --- | --- | --- |
| t3code | +.131* / +.094 | +.167* / +.126* | +.101* / +.113* | +.188* / +.146* | +.009 / +.052* | +.013 / +.054* |
| `juju` | +.033 / +.038 | +.135* / +.127* | +.111 / +.150* | **-.043 / -.010** | +.146* / +.184* | +.029 / +.030 |
| `otp` | +.068 / **-.022** | **-.001 / -.016** | **-.004 / -.033** | **-.012 / -.031** | +.041 / +.059 | **-.013 / -.053*** |
| `iggy` | **-.022 / -.011** | +.041 / +.047 | +.030 / +.026 | +.018 / +.009 | +.039 / +.015 | +.008 / +.057 |
| `galaxy` | +.117* / +.131* | +.111* / +.111* | **-.012 / -.003** | **-.032 / -.017** | +.186* / +.115* | +.089 / +.115* |
| all 600 | +.066* / +.061* | +.087* / +.080* | +.045 / +.050 | **-.016 / -.012** | +.122* / +.093* | +.028 / +.037 |

- One class is a proven loss on one set: `otp` symbols at span level, .942 against .995 of zvec-grep. 25 queries per cell, and 72 comparisons in this table, so one such cell can be chance.
- `nl-code` on the held-out sets is behind zvec-grep (.076 / .051 against .092 / .063), within the noise. `docs` on the 600 queries is ahead, within the noise.

## Not done

- zvec-grep on semble's benchmark was never run. The per-query results of semble with all content there are not stored with the harness, so it has no interval.
- 18 results wait for a referee.
- On semble's repositories indexed from their root every recipe was behind semble's default ([024](../024-one-recipe/README.md#sembles-repositories-from-their-root)). The gain of (a) holds for the benchmark's
  roots. Nothing here changes that.
- A query with the words of a place in another order still loses with 024 on generated probes. None of the six sets shows how often such queries are asked.
- All four held-out sets are used up for 024. `iggy` and `galaxy` may still be run once by another recipe.

## Files

From `experiments/bench`:

| file | what |
| --- | --- |
| `port.py` | golden.json, the reference lists, the index against no index |
| `reference.py` | expected values of `tests/recipe/reference-024.json` |
| `decide.py` | every table of sections 3 and 4 from stored runs, and `unjudged.jsonl` |
| `results/<recipe>-<set>.json` | hits and scores of every query; `fair` is t3code. The held-out runs of 017 and 020 are in `bench/results/` |
