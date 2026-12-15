# 022: recipe 020 in `ng search`, and the held-out decision between 017 and 020

**017 stays the default. 020 stays too, behind `NG_RECIPE=020`.** On `juju` and `otp` (300 queries that no recipe had seen) 020 is worse than 017 by
.013 file and .012 span NDCG@10, and both intervals exclude zero. On semble's own benchmark only 020 beats semble, so by the rule set before the run both tables stay.

| NDCG@10 | semble's benchmark, 63 repos | t3code file / span | `juju` file / span | `otp` file / span | held out, 300 queries |
| --- | ---: | ---: | ---: | ---: | ---: |
| **`ng search`, default (017)** | .8480 | **.797 / .705** | **.538 / .473** | **.512** / .444 | **.525 / .459** |
| `ng search`, `NG_RECIPE=020` | **.8874** | .790 / .697 | .526 / .461 | .497 / .432 | .512 / .447 |
| semble 0.9.1, default (code only) | .8556 | .527 / .438 | .371 / .308 | .438 / .355 | .404 / .332 |
| semble 0.9.1, all content | .8502 | .647 / .549 | .408 / .340 | .492 / .391 | .450 / .365 |
| zvec-grep, whole entities | not run | .642 / .569 | .455 / .385 | .471 / **.451** | .463 / .418 |
| zvec-grep, printed lines | not run | .642 / .536 | .455 / .348 | .471 / .381 | .463 / .364 |
| ripgrep, OR of the words | .5926 | .088 / - | .104 / - | .115 / - | .109 / - |

Success@1 (file / span) and returned lines in the top 5:

| | t3code | `juju` | `otp` | lines: t3code, `juju`, `otp` |
| --- | ---: | ---: | ---: | ---: |
| **default (017)** | **.742 / .675** | **.513 / .487** | **.473** / .420 | 57, 69, 65 |
| 020 | .733 / .662 | .500 / .467 | .453 / .393 | 57, 68, 66 |
| semble default | .425 / .375 | .340 / .273 | .413 / .327 | 79, 94, 85 |
| semble all content | .500 / .442 | .353 / .300 | .460 / .367 | 74, 90, 80 |
| zvec-grep, whole entities | .579 / .537 | .413 / .380 | .460 / **.453** | 804, 148, 399 |
| zvec-grep, printed lines | .579 / .525 | .413 / .353 | .460 / .400 | 36, 39, 39 |

- **semble's benchmark is a tie for the default**: 017 minus semble -.008 [-.030, +.014]. 020 wins there: +.032 [+.014, +.050].
- **The only baseline above the default on the other sets** is zvec-grep with whole entities on `otp` at span level, .451 against .444 (-.007 [-.044, +.029]).
  It returns 399 lines in the top 5 for that, `ng` 65. Within the first 100 lines `ng` finds more: r100L .491 against .376.
- Over the 300 held-out queries the default minus the best baseline, zvec-grep with whole entities, is +.061 [+.034, +.091] file and +.040 [+.012, +.070] span.
- The baselines are the recorded runs of 001, 010, 020 and 021. Intervals: paired bootstrap, 10,000 draws.

## The decision

The rule: 020 becomes the default if it is ahead of the best competitor on both repositories at file and at span level, and its span NDCG@10 over the 300 queries is not more than
.01 below that of 017. One run per recipe, with commit `27e71f8`, nothing tuned after it.

| condition | 020 | |
| --- | --- | --- |
| `juju` ahead of the best | .526 > .455 file, .461 > .385 span | yes |
| `otp` ahead of the best | .497 > .492 file, **.432 < .451 span** | **no** |
| span over 300 queries | .4465 against .4585: **-.0119** | **no** |
| the only one that beats semble on semble's benchmark | .8874 against .8556; 017 .8480 | yes, so both stay |

| 020 minus 017 | file NDCG@10 | span NDCG@10 | file success@1 | span success@1 |
| --- | --- | --- | --- | --- |
| `juju` | -.011 [-.027, +.003] | -.012 [-.027, +.003] | -.013 [-.053, +.020] | -.020 [-.053, +.013] |
| `otp` | -.014 [-.028, -.003] | -.012 [-.024, -.002] | -.020 [-.047, +.000] | -.027 [-.053, -.007] |
| **both** | **-.013 [-.023, -.004]** | **-.012 [-.022, -.003]** | -.017 [-.040, +.003] | -.023 [-.047, -.003] |
| t3code (partly tuned on) | -.007 [-.017, +.001] | -.007 [-.016, +.001] | -.008 [-.029, +.013] | -.013 [-.033, +.004] |
| semble's benchmark (partly tuned on) | +.039 [+.025, +.055] | | | |

The size of the difference is below the noise of .03 that 021 warns about. That noise is for two different tools; here most lists are the same, so the paired interval is narrower.

Per class, file / span NDCG@10:

| `juju` | config-error | cross-lang-misc | docs | nl-code | nl-ident | symbol |
| --- | --- | --- | --- | --- | --- | --- |
| 017 | .560 / .481 | .285 / .217 | .429 / .344 | .087 / .049 | .874 / .756 | .991 / .990 |
| 020 | .553 / .470 | .276 / .208 | .432 / .343 | .083 / .043 | .898 / .789 | .914 / .914 |
| semble all content | .528 / .449 | .088 / .053 | .291 / .200 | .063 / .040 | .707 / .561 | .770 / .737 |
| zvec-grep, whole entities | .451 / .387 | .151 / .118 | .258 / .160 | .130 / .059 | .779 / .628 | .961 / .960 |

| `otp` | config-error | cross-lang-misc | docs | nl-code | nl-ident | symbol |
| --- | --- | --- | --- | --- | --- | --- |
| 017 | .579 / .471 | .191 / .148 | .285 / .168 | .121 / .083 | .907 / .852 | .987 / .943 |
| 020 | .518 / .412 | .188 / .140 | .284 / .165 | .121 / .086 | .895 / .850 | .977 / .937 |
| semble all content | .446 / .341 | .192 / .173 | .302 / .183 | .141 / .100 | .895 / .661 | .977 / .889 |
| zvec-grep, whole entities | .515 / .494 | .094 / .084 | .281 / .194 | .113 / .111 | .830 / .831 | .995 / .995 |

020 minus 017, both sets: symbol -.044 [-.081, -.015] file and -.041 [-.079, -.012] span, config-error -.033 [-.072, -.002] and -.035 [-.070, -.006]. In the other four classes the
intervals include zero, except docs at span level (-.002). These two classes have the short queries, where the gate is open: 020 found the same weak spot on t3code.

**Labels.** `ng` was not in the pool that the labels come from. [unlabeled.md](unlabeled.md) lists 39 results of the default in 30 queries that look right and have no label.

## Port against the reference

| NDCG@10, recipe 020 | reference lists, harness scorer | `ng`, from the index | difference |
| --- | ---: | ---: | ---: |
| semble's benchmark | .8877 | .8874 | -.0003 |
| t3code file / span | .7941 / .7016 | .7899 / .6973 | -.0042 / -.0043 |
| t3code, the same files (`--hidden`) | .7941 / .7016 | .7940 / .7015 | -.0001 / -.0001 |

- golden.json of 020: gate, number of candidates, all 13 features (to 1e-4) and the top 10 are the same for 10 of 10 queries. The fixture of 019 now checks both recipes, with one query that has the
  gate half open.
- The gate of .01 on t3code was missed by .001 at first (-.0110 / -.0104). The cause was the scope: `.agents/` was not searched. It is now, which gives 017 +.007 file there.
  What is left is `.macroscope/` and `.well-known/`.
- The index gives byte for byte what the in-memory pipeline gives: 1,251 of 1,251 benchmark queries with either recipe, 240 of 240 of t3code with 020.
- New in the index: lines of a file and whether a definition is a function (outline), words of a file (file table), files per stem of a file name (terms that start with `/`).
  Means are computed per query from the live files, so a changed file leaves no trace.

## Cost

t3code with `.repos/` (35,048 files on disk, 10,000 searched), binaries in turns, load 1 to 5 on 9 cores. Median; 95th percentile in brackets.

| | `main` before | now, default (017) | now, 020 | 020 without `path_vec` |
| --- | ---: | ---: | ---: | ---: |
| cold `ng index`, wall | 2.99 s | 2.96 s | 2.90 s | 2.94 s |
| cold `ng index`, CPU | 20.6 s | 20.7 s | 20.6 s | 20.7 s |
| cold `ng index`, peak RSS | 325 MB | 334 MB | 331 MB | 335 MB |
| index of `ng search` / of `ng grep` | 52.0 / 20.2 + 3.4 MB | 52.2 / 20.2 MB | the same | the same |
| **warm query, wall** | 8.3 ms (11.6) | **8.5 ms (11.9)** | **8.7 ms (11.8)** | 8.6 ms (12.0) |
| warm query, CPU | 20.9 ms | 21.1 ms | 21.5 ms | 21.5 ms |
| **warm query, peak RSS** | 32.4 MB (37.5) | **33.3 MB (37.6)** | **34.9 MB (41.6)** | 34.0 MB (38.1) |
| the 41 queries of up to 3 words: wall | 8.1 ms (10.2) | 8.0 ms (9.8) | 8.4 ms (10.5) | 8.2 ms (11.2) |
| the same: CPU / peak RSS | 19.7 ms / 33.8 MB | 19.8 ms / 35.4 MB | 21.0 ms / 40.0 MB | 21.1 ms / 35.4 MB |
| query after one edited file, wall | 13.3 ms (21.4) | 14.2 ms (22.2) | 14.6 ms (21.8) | 14.5 ms (21.7) |
| query after one edited file, CPU | 27.7 ms | 28.6 ms | 29.0 ms | 29.2 ms |
| binary | 67.0 MB | 67.0 MB | the same | |

- **Both limits hold over the query set** (10 ms, 40 MB, by the median). On short queries 020 is at the limit of 40 MB.
- **`path_vec`** costs .1 to .2 ms and 1 MB, and 4.6 MB on short queries: it touches more pages of the 16 MB table. It and `extra_frac` (.3 ms) are skipped when the gate is shut.
- **A query after an edit is slower than before**, by about 1 ms with the default.
- The first version cost 1 ms more per query with either recipe, because it added up all files once per term.

## Other changes

| | |
| --- | --- |
| scope | `.agents`, `.claude` and `.cursor` too. Not `.claude/worktrees`, unless with `--hidden`: Claude Code keeps whole copies of the repository there |
| `--hidden` | `ng index --hidden` builds what such a search needs, its file table included; the first search starts it. `spawn_build` takes the arguments of `ng index`, and the empty marker file is gone |
| table of the hidden directories | built only for that. It counts only when it is newer than the text index, because the ignore rules above a hidden directory are known only there |
| search inside a hidden directory (`ng search x .repos/vendored`) | lists files with a walk now. Before, it used the table that is no longer always there |
| freshness check | skips ignored files, files that are never searched, and everything outside of the searched directory |
| text output | `path:start-end`, then `N: text` for every line. `--json` is as before |
| harness | `bench.py` passes `--` before the query, which `t3.py` uses too. Changed in the main checkout only, not committed |

## Not done

- 020 is not in the command line, only in the environment variable. Any other value of `NG_RECIPE` means 017.
- zvec-grep on semble's benchmark was never run.
- The held-out sets are used up for these two recipes. A third recipe needs fresh queries.
- The cost of `--hidden` was not measured again.

## Files

From `experiments/bench`, with `BENCH_REPOS` at the benchmark repositories:

| command | what |
| --- | --- |
| `HF_HUB_OFFLINE=1 mise x -- uv run --with snowballstemmer python ../022-recipe-020-port/reference.py ../../tests/recipe` | expected values of 020 for the fixture, `reference-020.json` (017: `019/reference.py fixture`) |
| `mise x -- uv run python ../022-recipe-020-port/golden.py ask OUT`, `check OUT` | golden.json against `benchmark_queries` of the Rust tests |
| `mise x -- uv run python ../022-recipe-020-port/scores.py reference LISTS` | the reference numbers |
| `mise x -- uv run --with numpy python ../022-recipe-020-port/scores.py interval A B [A2 B2]` | intervals between result files, pairs pooled |
| `python3 ../022-recipe-020-port/cost.py COPY FILE LABEL=BINARY[@RECIPE]...` | the cost table |
| `results/` | the held-out runs: hits and scores of every query |
