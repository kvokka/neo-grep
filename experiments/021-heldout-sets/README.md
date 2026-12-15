# 021 — held-out query sets on two new repositories

300 labeled queries on two public repositories that no recipe and no tool in this project was tuned on, with ripgrep and
ast-grep checks, for the final comparison with semble and zvec-grep. The format and the metrics are those of
[005](../005-t3code-evalset/README.md) and [010](../010-t3code-eval/README.md).

**Use them once, for the final claim. Do not tune on them and do not read the failures to fix a recipe.**
**Since [037](../037-tune-otp-juju/README.md) both sets are tuning sets and may be read; held out are `iggy`, `galaxy` and newer sets.**
neo-grep was not run and its rankings were not seen. Of 007, 008, 012 and 017 only the journal entries were read.

**Since then:** 022 used both sets. [025](../025-fair-labels/README.md) completed the labels with a blind pool that includes neo-grep (`queries-fair.jsonl`, which the harness
now uses; it removes bias 3 below) and added two sets, `iggy` and `galaxy`, with the scripts of this directory. The tables below are with the first labels, `queries.jsonl`;
the files in `bench/results/` are scored with the fair ones.

## Repositories

| set | repository | commit | stars | tracked files | mostly | also |
| --- | --- | --- | ---: | ---: | --- | --- |
| `juju` | [juju/juju](https://github.com/juju/juju) | `918aa82b58` (2026-12-14) | 2.7k | 9,670 | Go (7,534; 3,550 tests, 860 generated) | yaml, sh, sql, py, md (432) |
| `otp` | [opentripplanner/OpenTripPlanner](https://github.com/opentripplanner/OpenTripPlanner) | `226ee89e64` (2026-12-14) | 2.8k | 5,534 | Java (4,662) | tsx, ts, graphql, json, xml, py, sh, md (163) |

Both are developed daily, have real documentation, shell or Python scripts, CI files and generated code, are not among semble's
63 repositories, and are far from the most-starred projects. Go and Java are also two languages where 017 reports neo-grep as weak, so the
sets do not flatter it. The commits are from December 2026, so part of the code is newer than the training data of current models.
Neither repository has a large vendored tree; the copied code is generated mocks, fixture charms and documentation rendered from the code.

## Files

| file | what |
| --- | --- |
| `juju/`, `otp/` | `queries.jsonl` (150), `exact.jsonl` (30), `structural.jsonl` (15), `second_opinion.jsonl` (Jev's proposals with the verdict by hand) |
| `queries_juju.txt`, `queries_otp.txt` | the hand-written source: queries and spans as anchors |
| `repos.py` | commits, what may be a target, where a definition ends |
| `sample.py`, `build.py`, `validate.py`, `gen_checks.py` | seeded draw, source to jsonl and word overlap, validator, expected counts |
| `dup.py`, `more.sh` | second-relevant search |
| `jev.py`, `rescore.py` | second opinion; new scores for stored hits after a label change |

A query has the fields of 005, plus `typo: true` on the 10 queries per set that carry typos or abbreviations. A label from the second opinion has `by`.

```bash
cd experiments/bench
mise x -- uv run t3.py sync --scope juju                              # and otp
NG_BIN=/path/to/ng mise x -- uv run t3.py run neo-grep --scope juju   # and otp; not run yet
mise x -- uv run python ../021-heldout-sets/validate.py --recompute
```

## Method

1. **Draw.** `sample.py` (seed 21) draws a file uniformly from the source tree, then a definition, message, option or section in
   it at random. Candidates are used in order; one is skipped only when there is nothing to ask (getter, empty constructor, generic
   name such as `Wait`, changelog). Not targets: generated code, vendored or copied fixtures, lock files, the CLI
   reference that juju generates. 3 of 25 targets in `nl-code`, `nl-ident` and `symbol` are tests. 4 of 25 `docs` targets are
   comments of 9 lines or more. 005 drew `sqrt(n)` per directory and followed links from one target to the next.
2. **Queries.** Written from the code, before any search tool ran, and not changed afterwards. The overlap check below ran
   while writing, and queries were reworded until at least half shared no word with the target.
3. **Spans.** A whole definition with its comment (005 started at the signature), a whole markdown section, or the exact lines of a message or option.
4. **Second relevant.** For every query: ripgrep for the same names, messages, options and twin layers (API client, facade, service; v2 and v3;
   template and rendered page; `jujud` and `jujuagentd`; `tests/lib` and `tests/includes`). A copy or a full second answer is grade 2, a related place
   grade 1. Documentation that lists an option is grade 1, the line that defines it is grade 2.

| | 005 (240 queries) | `juju` (150) | `otp` (150) |
| --- | ---: | ---: | ---: |
| spans / grade 2 | 392 / 294 | 324 / 194 | 287 / 180 |
| files with a span | 264 | 271 | 243 |
| queries with more than one span | 45% | 68% | 56% |

### Word overlap with the target

Content words of the query (stemmed, identifiers split, stop words removed) that occur in a grade-2 span. For `nl-ident` the identifier that the query
names on purpose is left out. Cells: queries of 25 that share **no** word / mean share of the query's words.

| set | nl-code | nl-ident | docs | config-error | cross-lang-misc | symbol |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `juju` | 18 / .10 | 12 / .20 | 9 / .37 | 8 / .52 | 11 / .24 | 0 / .99 |
| `otp` | 17 / .09 | 19 / .11 | 7 / .32 | 9 / .53 | 14 / .18 | 0 / .95 |

13 of the 25 `config-error` queries quote a message; the other 12 paraphrase an option. Without those quotes and the symbols, 58 of 112
(`juju`) and 66 of 112 (`otp`) natural-language queries share no word with the target.

## Second opinion (Jev)

Pool: top 10 of semble with all content, zvec-grep and ripgrep for every query, minus results that overlap a label: 7,486 passages. Jev 1.14.0 judged
each one from the query and the passage alone. 9.2M input tokens, **$0.39**, 198 s.

| probability | results | confirmed by hand | precision |
| --- | ---: | ---: | ---: |
| .9 and more | 32 | 26 | .81 |
| .8 to .9 | 57 | 21 | .37 |
| .7 to .8 | 56 | 14 | .25 |
| .6 to .7 | 59 | 9 | .15 |
| .5 to .6 | 94 | 8 | .09 |

- **Precision on the sample of 60: .43** (26 of 60), drawn from the 145 results at .7 or more. The 17 of them at .9 or more: .71 (12 of 17).
  That is under .8, so no label was added on Jev's word alone. All 298 results at .5 or more were read by hand and the 78 confirmed ones added as grade 1.
- The planned cut was .9. It gave only 32 positives, so it was lowered to .7 before any of them was read.
- Typical wrong positives: a caller or type user of the symbol, the same mechanism for another entity, the same topic.
- Of 40 random results between .2 and .5, one was a partial answer. So few answers from the pool are missing.
- One more definition (`otp-symbol-18`) was found while checking and has `by: author`.
- Effect on the baselines: +.002 to +.013 NDCG@10. No order of two tools changed.

## Baselines

Second-opinion labels included. Result files: `bench/results/t3-<tool>-<set>.json`. The `zvec-grep` lines differ in what counts as the hit: the whole entity, or
the lines the CLI prints.

| set | tool | file NDCG@10 | file R@10 | file S@1 | span NDCG@10 | span R@5 | span R@10 | r100L | lines top 5 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `juju` | ripgrep OR-of-words | .104 | .137 | .073 | - | - | - | - | - |
| | semble default | .371 | .428 | .340 | .308 | .302 | .355 | .318 | 94 |
| | semble, all content | .408 | .495 | .353 | .340 | .352 | .403 | .354 | 90 |
| | zvec-grep, entities | .455 | .526 | .413 | .385 | .385 | .433 | .380 | 148 |
| | zvec-grep, printed lines | .455 | .526 | .413 | .348 | .346 | .390 | .390 | 39 |
| `otp` | ripgrep OR-of-words | .115 | .176 | .053 | - | - | - | - | - |
| | semble default | .438 | .495 | .413 | .355 | .358 | .409 | .368 | 85 |
| | semble, all content | .492 | .560 | .460 | .391 | .393 | .444 | .409 | 80 |
| | zvec-grep, entities | .471 | .523 | .460 | .451 | .440 | .487 | .376 | 399 |
| | zvec-grep, printed lines | .471 | .523 | .460 | .381 | .364 | .401 | .401 | 39 |

Mean of all 300 queries, file / span NDCG@10: ripgrep .109 / -, semble .404 / .332, semble all .450 / .365, zvec-grep .463 / .418 (entities) or .364 (printed).

Per class, file / span NDCG@10:

| set | tool | config-error | cross-lang-misc | docs | nl-code | nl-ident | symbol |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `juju` | ripgrep | .044 / - | .000 / - | .004 / - | .000 / - | .023 / - | .551 / - |
| | semble | .533 / .423 | .067 / .030 | .063 / .062 | .086 / .040 | .706 / .559 | .770 / .737 |
| | semble all | .528 / .449 | .088 / .053 | .291 / .200 | .063 / .040 | .707 / .561 | .770 / .737 |
| | zvec-grep entities | .451 / .387 | .151 / .118 | .258 / .160 | .130 / .059 | .779 / .628 | .961 / .960 |
| | zvec-grep printed | .451 / .193 | .151 / .090 | .258 / .160 | .130 / .059 | .779 / .625 | .961 / .960 |
| `otp` | ripgrep | .041 / - | .000 / - | .065 / - | .046 / - | .012 / - | .525 / - |
| | semble | .397 / .288 | .158 / .139 | .058 / .050 | .142 / .097 | .895 / .667 | .977 / .889 |
| | semble all | .446 / .341 | .192 / .173 | .302 / .183 | .141 / .100 | .895 / .661 | .977 / .889 |
| | zvec-grep entities | .515 / .494 | .094 / .084 | .281 / .194 | .113 / .111 | .830 / .831 | .995 / .995 |
| | zvec-grep printed | .515 / .189 | .094 / .084 | .281 / .174 | .113 / .088 | .830 / .755 | .995 / .995 |

Split by overlap, file / span NDCG@10 ("no word": no shared word with the target, `nl-ident` still names its identifier):

| tool | `juju` no word (58) | `juju` rest (92) | `otp` no word (66) | `otp` rest (84) |
| --- | --- | --- | --- | --- |
| semble | .178 / .128 | .492 / .422 | .285 / .200 | .558 / .477 |
| semble all | .182 / .129 | .550 / .473 | .297 / .203 | .646 / .539 |
| zvec-grep printed | .220 / .166 | .603 / .463 | .286 / .239 | .617 / .492 |

**Noise.** Paired bootstrap, 95%, 300 queries: zvec-grep printed minus semble all is +.013 [-.016, +.042] at file and -.001 [-.039, +.035] at span level, a
tie. Semble all minus semble default is +.046 [+.024, +.069] and +.034 [+.016, +.053]. Expect about ±.03 for both sets together and ±.04 to ±.06 for one.

### Cost

| tool | `juju` index | `otp` index | query p50 / p95, `juju` | query p50 / p95, `otp` | peak RSS, `juju` / `otp` |
| --- | ---: | ---: | ---: | ---: | ---: |
| ripgrep | none | none | 62 / 109 ms (process) | 36 / 62 ms (process) | 34 / 32 MB |
| semble | 13.4 s | 3.0 s | 9 / 101 ms (in process) | 9 / 43 ms (in process) | 1.8 / 0.6 GB |
| semble all | 15.7 s | 6.9 s | 9 / 98 ms (in process) | 17 / 98 ms (in process) | 1.9 / 0.7 GB |
| zvec-grep | 86 s, 179 s user CPU, 636 MB on disk | 43 s, 91 s user CPU, 330 MB on disk | 22 / 36 ms (CLI to daemon) | 23 / 32 ms (CLI to daemon) | build 1.9 / 1.6 GB, daemon 0.8 / 1.1 GB |

A by-product on a shared machine (load average 8 to 14 on 9 cores), so not a speed claim. semble's index time is the first call in the process. Its CPU time was
not recorded. zvec-grep's daemon had both repositories open in the `otp` run.

## Known biases and limits

1. **The same model wrote the queries, the labels and the verdicts on Jev's proposals.** Jev only proposed. The hand check knew that Jev had said yes.
2. **The paraphrases are hard, and some are unnatural.** Avoiding every word of the target gives queries such as "the Scandinavian country with fjords". `nl-code` is near the floor
   for every tool (.04 to .11 at span level) and says little about a difference. Report the split by overlap next to the mean.
3. **The label pool holds semble, zvec-grep and ripgrep, not neo-grep.** A correct place that only neo-grep finds is unlabeled and counts as wrong. The effect is against
   neo-grep and small: the second opinion moved the tools in the pool by at most .013. To remove it, add neo-grep to the pool in `jev.py` and have its proposals checked by someone who does not see which tool made them.
4. **Juju's test share.** 47% of its Go files are tests, but only 12% of the code targets. A tool that ranks tests high is punished more than a uniform draw would do.
5. **Copies.** Many answers exist two to six times (twin layers, templates and rendered docs). File recall asks for all of them.
6. **Definitions are whole blocks**, up to 624 lines (`otp-nl-code-10`). A hit anywhere in it counts, as in 005. `cov5` and `r100L` show the rest.
7. **Scope of the tools is their default.** semble has no json in any content type. zvec-grep and `ripgrep` skip hidden files, which hold a few targets in `.github/`.
