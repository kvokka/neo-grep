# 040: the symbol queries that 037 lost

037 gave every file a better vector and lost symbol queries on semble's benchmark with it. Two changes to the ranking, no new index data:

1. **A name that a candidate defines is ranked by its count, not by the vector**: the root of the sum of the file's BM25F scores, as a share of the largest, with the weight of the vector. Also for one plain word, if a candidate defines it (`formatter`).
2. **A symbol that nobody defines as it is written asks for the definition with the same stems**: `getUser` finds `get_user`, `AllowedContainrProvider` finds `AllowedContainerProvider`. Such a query now gets the rules of 031 and 037.

**The repair holds on the half it was made on, not on the other.** Symbol queries on semble's benchmark, NDCG@10:

| | queries | 031 | 037 | **040** | 040 − 031 | 040 − 037, better / worse | 040 − semble | |
| --- | ---: | ---: | ---: | ---: | --- | --- | --- | --- |
| dev, tuned on | 135 | .958 | .950 | **.959** | +.001 [+.000, +.002] | +.009 [+.000, +.020], 4 / 1 | +.005 [−.017, +.029] | tie |
| test, held out | 69 | .987 | .977 | **.977** | −.010 [−.036, +.011] | −.000 [−.025, +.023], 3 / 2 | +.016 [−.018, +.053] | tie |
| all | 204 | .968 | .959 | **.965** | −.003 [−.012, +.004] | +.006 [−.004, +.016] | +.009 [−.010, +.029] | tie |

The loss against 031 over both halves, −.009 [−.018, −.002] with 037, is no longer proven. It is not shown to be gone either: the test half has the same mean as with 037. The recipe was frozen when this showed, and the test half was not looked into.

## All sets

Frozen as commit `1334481`, then one run per set. Paired bootstrap, 200,000 draws, 95%; on semble's benchmark repositories are drawn first. "Best other" is the best mean of semble, semble with all content, zvec-grep (whole entities) and zvec-grep (printed lines).
037 was never run on `gravitino` and `velox`. Every class: [decision.txt](results/decision.txt).

| NDCG@10 | | 031 | 037 | 040 | 040 − 031 | 040 − 037 | 040 − the best other | |
| --- | --- | ---: | ---: | ---: | --- | --- | --- | --- |
| **semble's benchmark, test**, 22 repositories | file | .878 | .876 | .876 | −.002 [−.013, +.008] | −.000 [−.006, +.006] | +.040 [+.010, +.072] semble | won |
| semble's benchmark, all 63 | file | .889 | .886 | .887 | −.002 [−.008, +.003] | +.001 [−.001, +.004] | +.032 [+.015, +.049] semble | won |
| **t3code, test half**, 133 | file | .779 | .789 | .789 | +.011 [+.001, +.023] | .000 | +.142 [+.097, +.189] semble, all content | won |
| | span | .698 | .700 | .700 | +.002 [−.001, +.007] | .000 | +.130 [+.073, +.189] zvec-grep | won |
| **`iggy`**, 150 | file | .462 | .466 | .466 | +.004 [−.000, +.011] | .000 | +.043 [+.005, +.084] zvec-grep | won |
| | span | .419 | .421 | .421 | +.002 [−.001, +.007] | .000 | +.045 [+.007, +.086] zvec-grep | won |
| **`galaxy`**, 150 | file | .503 | .518 | .518 | +.015 [+.004, +.028] | .000 | +.105 [+.055, +.156] zvec-grep | won |
| | span | .450 | .461 | .461 | +.011 [+.001, +.022] | .000 | +.109 [+.062, +.160] zvec-grep | won |
| **`gravitino`**, 150 | file | .484 | | .480 | −.004 [−.012, +.003] | | +.027 [−.003, +.059] zvec-grep | **tie** |
| | span | .414 | | .414 | −.001 [−.009, +.007] | | +.015 [−.022, +.053] zvec-grep | **tie** |
| **`velox`**, 150 | file | .438 | | .439 | +.001 [−.007, +.008] | | −.008 [−.048, +.032] semble, all content | **tie** |
| | span | .385 | | .385 | +.000 [−.008, +.007] | | +.026 [−.017, +.070] zvec-grep | **tie** |
| `gravitino` + `velox`, 300 | file | .461 | | .460 | −.001 [−.007, +.004] | | +.022 [−.004, +.047] zvec-grep | **tie** |
| | span | .400 | | .399 | −.000 [−.006, +.005] | | +.021 [−.008, +.050] zvec-grep | **tie** |
| `juju`, tuning | file / span | .543 / .500 | .549 / .506 | .551 / .508 | +.009 / +.009 | +.002 / +.002 | +.096 [+.054, +.141] / +.126 [+.084, +.172] | won / won |
| `otp`, tuning | file / span | .520 / .467 | .528 / .479 | .528 / .478 | +.008 / +.011 | −.000 / −.000 | +.041 [+.008, +.073] / +.026 [−.010, +.062] | won / **tie** |

- **The new vector of 037 gains nothing on `gravitino` and `velox`.** Over the 300 queries nothing but `r100L` moves, +.009 [+.002, +.018]. The gain that 037 measured on `iggy` and `galaxy` (+.010 / +.007) is still there.
- **Two classes of `velox` stay lost**, as with 031, both to semble with all content: `docs` at span level, −.160 [−.287, −.043], and `config-error` at file level, −.082 [−.172, −.000]. The second bound is at zero.
- On `gravitino` + `velox` only `cross-lang-misc` at span level is won, +.049 [+.002, +.096]. The other eleven comparisons of a class are ties, symbols included (+.010 [−.013, +.035] / +.020 [−.016, +.060]).
- No class of `gravitino` or `velox` is proven worse than with 031. The largest fall is `cross-lang-misc` of `gravitino`, −.025 [−.064, +.000], two queries.
- **On the t3code test half, `iggy` and `galaxy` the two changes move no NDCG@10 at all.** So these sets say that nothing broke, not that something got better.

**Not judged**, results in the top 5 of the 750 per set that share no line with a label or a judged candidate: `iggy` 64, `galaxy` 53, `gravitino` 70, `velox` 63 (031: 0 on each, 037: 56 and 45). They count as wrong, so the scores of 040 are a lower bound. They are in
[unjudged.jsonl](unjudged.jsonl), not labelled, and 034 accepted 2.6% of such results.

## Cost

t3code, 960 queries in random order, each binary with its own index, next to a second copy of `main` ([cost.txt](results/cost.txt)):

| median (p95) | `main` (037) | `main`, copy | 040 |
| --- | ---: | ---: | ---: |
| wall, warm | 7.40 ms (9.93) | 7.40 ms (10.01) | 7.41 ms (10.01) |
| CPU | 18.88 ms | 18.86 ms | 18.88 ms |
| peak RSS | 29.3 MB | 29.3 MB | 29.1 MB |
| output, `-k 10` | 7.5 KB | 7.5 KB | 7.5 KB |
| index build, wall / CPU, 5 builds | 3.00 / 20.9 s | 2.94 / 20.5 s | 3.29 / 20.9 s |
| index on disk | 52.2 MB | 52.2 MB | 52.2 MB |

The build has the same code, so its wall time is noise of the machine. The format of the index is the same: nothing is rebuilt. Lines in the top 5: 90 on `iggy` + `galaxy` and on the t3code test half, 92 on `gravitino` + `velox`, all as before. `r100L` against 037: .000 on the first two.

## Causes

On the dev half 037 moved four symbol queries down ([tuning.txt](results/tuning.txt)): `SqlMapper` has 27 files of a partial class, and an 11-line one passed the main file of 4,080 lines. For `Blueprint` the file of 129 lines passed the one of 693. For `formatter`, `ranges.h` passed `format.h`.
With `JsonMapper` a second target fell. In all of them the vector of the small file became closer to the name, or that of the large file fell behind others.

A fifth, `AllowedContainrProvider` of `juju`, is another fault that the vector only uncovered: the typo is corrected for BM25F, but the list of wanted names had only the word as it was written. So the definition got no bonus, and another file came first.

## Kept

**The count.** Symbols of semble's dev half, 031 .9578, 037 .9498 ([methods.txt](results/methods.txt), [shapes.txt](results/shapes.txt), [symbols.txt](results/symbols.txt)):

| instead of the vector | symbols, dev | |
| --- | ---: | --- |
| nothing, or half of the vector | .953, with one-word queries .955 to .956 | not enough |
| the vector of 031, a second one per file (about 2.4 MB on t3code) | .955, with one-word queries .958 | not needed |
| count, for every symbol, defined or not | .957 | `linked_environments_off` and `AllowedContainrProvider`, which no candidate defines, fall by .13 |
| count, only for a symbol that a candidate defines | .956 | |
| **count, also for one plain word that a candidate defines** | **.9585** | **kept** |
| number of lines instead of the count | .9585 | the same, but `session` loses .20 |
| number of chunks with the name | .948 to .954 | rejected |
| the count on top of the vector | .953 to .956 | rejected |

**This is thin evidence.** Four queries carry it, and `Router` (−.03) and `findInclinedEdgeLevelInfo` (−.06) pay. The root passes the level of 031 at weights .75 and 1 and misses it at .5, 1.25 and 1.5, where `Blueprint` or `formatter` falls back. Every shape and weight up to 1.25 is at .953 or above. The weight is the one that the vector had, so there is no new constant.
On the probes of 031 and 037 the count alone gives `Type.member` +.006, +.004, .000 and −.004 on four groups, none proven. Two small losses are: `name kind` −.001 [−.002, −.000] on semble's repositories, and −.008 [−.017, −.000] on 57 names of t3code with several definitions
([probes-count.txt](results/probes-count.txt)).

**The other spelling.** One labelled query has it, so [probes.py](probes.py) changes 2,089 names that have exactly one definition in a tuning repository: one edit, camel against snake, or one `s` more or less. Span NDCG@10 with the count, without and with the rule ([probes-near.txt](results/probes-near.txt)):

| probes | semble's dev repositories | t3code | `juju` | `otp` | better / worse |
| --- | --- | --- | --- | --- | ---: |
| a typo | .824 → .900, +.076 [+.054, +.098] | .692 → .831, +.139 [+.084, +.200] | .714 → .830, +.117 [+.072, +.166] | .724 → .849, +.125 [+.073, +.182] | 121 / 10 |
| one `s` more or less | .960 → .983, +.022 [+.012, +.034] | .893 → .971, +.078 [+.033, +.128] | .954 → .977, +.023 [−.002, +.051] | .954 → .970, +.016 [−.013, +.049] | 49 / 8 |
| the other style | .983 → .990, +.007 [−.002, +.016] | .938 → .969, +.031 [−.004, +.071] | .973 → .989, +.016 [−.005, +.041] | .943 → .987, +.044 [+.020, +.072] | 38 / 13 |

The probes are drawn from definitions, so they show that the rule finds what is meant, not how often somebody writes like this.

## Tried and not kept

| method | result | |
| --- | --- | --- |
| **one lowercase word is a symbol**, parked by 031 | `formatter` −.30, `session` −.17, no query better | **rejected for good** |
| **sections for text without a grammar** (`.rst`, `.adoc`), which is cut by size today | measured the other way round: markdown of the tuning sets cut like `.rst`. `docs` with sections −.004 [−.046, +.035] / −.010 [−.041, +.020], all queries .000 ([sections.txt](results/sections.txt)) | rejected: sections earn nothing there |
| **more for a documentation file**: .25 to 1.5, always, for a question, for a query that says much, for 6 words and more | at 1.0 `docs` +.020 / +.015, but `cross-lang-misc` −.018 and semble −.002, all three proven. Only for questions: at most +.001 over all queries ([docs.txt](results/docs.txt)) | rejected: it moves the loss |

## `docs` on `juju` and `otp`

No tool finds a target file for 17 of the 50 queries, because the words differ: "emblem" against "logo", "AI assistants" against a file `AGENTS.md`. `ng` has no target of grade 2 among its candidates for 21 (037).
At span level `ng` is ahead of semble with all content on 18 queries and behind on 6: twice the targets are not among the candidates, three times they are ranked below ten, once the right file shows other lines. That is no fault with documentation files as such: 432 and 163 of them are markdown, cut by section, and indexed.
On these 50 queries `ng` is ahead on average (file .379 against .310, +.070 [−.010, +.147]; span .310 against .205, +.104 [+.026, +.186], both from 037, no `docs` score changed since).
So the loss on `velox` is not explained by the tuning sets, and by rule its queries were not opened.

## Limits

- Everything on semble's dev half, `juju` and `otp` is in-sample.
- `gravitino` and `velox` have had a run of 031 and one of 040, `iggy` and `galaxy` one of 031, 037 and 040. Nothing was changed after the runs.
- The prototype gives the top 10 of the binary on 1,220 of 1,224 tuning queries and 1,228 of 1,232 probes ([same.txt](results/same.txt)); none of the others is a labelled symbol query, and 037 had the same kind of rest, equal scores. `cargo test` checks the fixture (`tests/recipe/reference-040.json`, `results-040.json`).
- The rule for the other spelling takes one name per file, and only a name with all stems of the query and no other.

## Files

From `experiments/bench`, with `P="mise x -- uv run --with numpy --with scipy --with snowballstemmer python ../040-symbol-repair"` and `HF_HUB_OFFLINE=1`. Needs the dump of 037 in `_cache/037`.

| file | what |
| --- | --- |
| `$P/final040.py same`, `tuning`, `golden DIR` | recipe 040 from the dump against the binary (`NG_BIN`); the tables of the tuning data; the fixture |
| `$P/decide.py` | [decision.txt](results/decision.txt) and [unjudged.jsonl](unjudged.jsonl) from the stored runs |
| `$P/symbols.py`, `methods.py`, `shapes.py`, `docs.py` | the methods |
| `$P/probes.py BEFORE AFTER`, `binaries.py BEFORE AFTER juju,otp,fair` | two binaries on the probes, and on the tuning sets |
| `lab040.py` | shared: the candidates of 037 with both vectors |
