# 043: `gravitino` and `velox` as tuning sets

`gravitino` and `velox` may be read from now on. With `juju`, `otp` and the dev half of t3code that is 707 labelled queries on five large trees. Five changes were kept. None needs more output, and only the first changes the index.

1. **`.h` is read with the grammar of C++.** It was read as C, so every class, namespace and template in a C++ header was invisible.
2. **`Type member: …` in a sentence shows the member**, as the symbol `Type.member` does since 037.
3. **A message that stands word for word in a string literal** lifts its file.
4. **Documentation among the candidates is read**: two sections of each document are scored by their text. Code had taken those places.
5. **For the symbol `Type::member`, a file that has only the type is not the place.**

Frozen as commit `f0a6ac4`, then one run per set. `main` is recipe 040. Paired bootstrap, 200,000 draws, 95%; on semble's benchmark repositories are drawn first. "Best other" is the best mean of semble, semble with all content, zvec-grep (whole entities) and zvec-grep (printed lines).
Every class of every set: [decision.txt](results/decision.txt). The sets of 042 were not opened and not run.

| NDCG@10 | | 040 | 043 | 043 − 040 | 043 − the best other | |
| --- | --- | ---: | ---: | --- | --- | --- |
| **`iggy` + `galaxy`, held out**, 300 | file | .492 | **.500** | **+.008 [+.003, +.015]** | +.082 [+.050, +.116] zvec-grep | won |
| | span | .441 | **.450** | **+.009 [+.004, +.016]** | +.087 [+.055, +.120] zvec-grep | won |
| `iggy` | file / span | .465 / .421 | .477 / .434 | +.012 [+.003, +.023] / +.014 [+.004, +.026] | +.054 [+.016, +.095] / +.058 [+.019, +.100] | won |
| `galaxy` | file / span | .518 / .461 | .523 / .466 | +.005 [−.001, +.012] / +.005 [−.000, +.013] | +.111 [+.060, +.163] / +.115 [+.066, +.167] | won |
| **t3code, test half**, 133 | file | .789 | .793 | +.003 [+.000, +.010] | +.146 [+.100, +.193] semble, all content | won |
| | span | .700 | .706 | +.005 [−.000, +.013] | +.135 [+.078, +.194] zvec-grep | won |
| **semble's benchmark, test**, 22 repositories | file | .8758 | .8725 | −.003 [−.010, +.000], a tie | +.036 [+.005, +.070] semble | won |
| semble's benchmark, all 63 | file | .8873 | .8853 | −.002 [−.005, +.000], a tie | +.030 [+.013, +.048] semble | won |
| *`gravitino` + `velox`, tuning*, 300 | file | .459 | .480 | +.020 [+.012, +.030] | +.043 [+.018, +.068] zvec-grep | won, in-sample |
| | span | .399 | .427 | +.028 [+.016, +.041] | +.050 [+.023, +.077] zvec-grep | won, in-sample |

**The gain is real and smaller on sets that nobody read**: .008 and .009 there against .013 and .016 on the five tuning trees. It comes almost alone from `config-error`, +.044 [+.014, +.080] at both levels, 8 queries better and at most 1 worse.

**A new loss.** On semble's benchmark two classes are lower over all 63 repositories, with intervals below zero: semantic .8924 → .8899, −.003 [−.005, −.000], and architecture .8323 → .8290, −.003 [−.007, −.001]. 16 of 1,047 queries fell, 5 rose. Both stay won against semble. On the dev half it is mostly the
third change that costs this ("JSON Schema to Zod schema conversion" stands in a string), and the test half was not looked into. The recipe was frozen when this showed.

## What is not won

Held out, `iggy` + `galaxy`, 50 queries per class:

| class | | 040 | 043 | 043 − the best other | |
| --- | --- | ---: | ---: | --- | --- |
| `config-error` | file / span | .501 / .421 | **.545 / .465** | +.106 [+.012, +.199] / +.133 [+.047, +.223] semble, all content | **won at both levels**, the file level was a tie |
| `docs` | file / span | .289 / .205 | .289 / .205 | +.031 [−.057, +.126] / +.030 [−.051, +.117] zvec-grep | **tie, nothing gained** |
| `nl-code` | file / span | .037 / .025 | .037 / .025 | −.007 [−.060, +.034] / −.004 [−.045, +.028] zvec-grep | **tie, not one query changed** |
| `symbol` | file | .993 | .993 | +.050 [+.000, +.111] zvec-grep | **tie**, near the ceiling; the span level is won |

`gravitino` + `velox`, tuning data, 50 queries per class:

| class | | 040 | 043 | 043 − 040 | 043 − the best other | |
| --- | --- | ---: | ---: | --- | --- | --- |
| `docs` | file | .251 | .297 | +.047 [+.018, +.081] | −.013 [−.100, +.074] semble, all content | **tie** |
| | span | .158 | .187 | +.029 [+.007, +.057] | −.043 [−.133, +.045] semble, all content | **tie** |
| `docs` of `velox` alone | span | .101 | .144 | +.043 [+.009, +.086] | **−.117 [−.231, −.016]** semble, all content, was −.160 | **still lost** |
| `nl-code` | file / span | .036 / .026 | .034 / .024 | −.001 [−.004, +.000], both | −.013 [−.060, +.028] / −.002 [−.032, +.029] semble, all content | **tie** |
| `symbol` | file / span | .964 / .931 | .973 / .933 | +.008 [+.000, +.021] / +.002 [−.008, +.015] | +.019 [−.002, +.043] / +.023 [−.011, +.062] zvec-grep | **tie** |
| `cross-lang-misc` | file | .124 | .124 | .000 | +.039 [−.006, +.085] semble, all content | **tie**; the span level is won |
| `config-error` | file / span | .453 / .355 | .513 / .420 | +.060 / +.065 | +.080 [+.018, +.141] / +.091 [+.017, +.171] | won, was a tie |
| `nl-ident` | file / span | .928 / .803 | .936 / .873 | +.008 / +.071 | +.047 [+.002, +.103] / +.069 [+.003, +.141] zvec-grep | won, was a tie |

Also ties: `velox` at file level, +.020 [−.017, +.056], and `otp` at span level, +.035 [−.001, +.072].

**31 of the 1,500 results in the held-out top 5 were never judged** (`iggy` 13, `galaxy` 18; 040 has none left). They count as wrong. They are in [unjudged.jsonl](unjudged.jsonl), not labelled. `gravitino` has 28 and `velox` 54, not listed: these are tuning sets.

## Cost

t3code, 1,440 queries in random order, each binary with its own index, next to a second copy of `main` at `63c0f4d`, which has the faster search of 032 ([cost.txt](results/cost.txt)):

| median (p95) | `main` | `main`, copy | 043 |
| --- | ---: | ---: | ---: |
| wall, warm | 5.92 ms (9.57) | 5.90 ms (9.56) | 5.92 ms (9.23) |
| median difference of the pairs, wall / CPU | | −.03 / −.05 ms | **+.03 / +.18 ms** |
| CPU | 20.06 ms | 19.98 ms | 20.14 ms |
| peak RSS | 32.0 MB | 32.1 MB | 31.4 MB |
| output, `-k 10` | 7.5 KB | 7.5 KB | 7.6 KB |
| index build, wall / CPU, 5 builds | 3.19 / 22.4 s | 3.10 / 21.9 s | 3.44 / 23.2 s |
| index on disk | 52.2 MB | 52.2 MB | 52.2 MB |

The build of t3code has next to no C or C++, so its time is the noise of the machine: two earlier rounds had 3.00 against 3.07 s and 3.02 against 2.98 s. The first version of this recipe took .24 ms more per query. The shares of the query need the rarity of its stopwords, and these have the longest lists of the index;
now the number of their chunks is taken from the dictionary.

Build where the grammar matters, 5 builds ([build.txt](results/build.txt)): `velox` 9.05 → 8.46 s wall, 30.8 → 28.3 s CPU, and the index grows from 35.6 to **37.2 MB (+4%)**, because the classes of the headers are in it now. `gravitino`: the same. The format has a new version, so every index is rebuilt once.

| | lines in the top 5 | `r100L` |
| --- | --- | --- |
| `iggy` + `galaxy`, held out | 90 → 90 | +.006 [+.000, +.015] |
| t3code, test half | 90 → 90 | +.004 [+.000, +.011] |
| `gravitino` + `velox` | 92 → 91 | +.016 [+.003, +.031] |
| `juju` / `otp` | 93 → 93 / 92 → 91 | +.007 / +.004 |

## Causes

Recipe 040 is behind the best other tool at file or span level on 88 of the 300 queries of `gravitino` and `velox` ([causes.txt](results/causes.txt), one cause per query, the first that fits; a cause with a fix counts where that fix alone raises the score). The best other tool is chosen per query, so this counts the wins of four tools together.

| cause, `gravitino` / `velox` | symbol | nl-ident | config-error | docs | cross-lang | nl-code | all |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **a C++ header read as C** | 0 / 1 | 0 / 3 | 0 / 3 | 0 / 3 | | | 10 |
| **the member named behind its type** | | 5 / 2 | | | | | 7 |
| **a message that a string literal has word for word** | | | 4 / 2 | | | | 6 |
| **a document whose sections were not read** | | 1 / 0 | 1 / 1 | 3 / 3 | | | 9 |
| no target file among the candidates | | | 1 / 2 | 3 / 4 | 1 / 0 | 5 / 2 | 18 |
| a target file ranked below 10 | | | 3 / 0 | 4 / 2 | 0 / 1 | 1 / 1 | 12 |
| only a whole entity of zvec-grep reaches the lines | | 0 / 1 | 1 / 0 | | | | 2 |
| right file, other lines before | 1 / 0 | 0 / 1 | 0 / 1 | 1 / 1 | | | 5 |
| other files before | 1 / 4 | 2 / 6 | 1 / 1 | 2 / 1 | 0 / 1 | | 19 |
| all | 2 / 5 | 8 / 13 | 11 / 10 | 13 / 14 | 1 / 2 | 6 / 3 | 88 |

**`docs` of `velox`.** Nothing is missing from the index: every target of grade 2 is in it. They are 16 places in `.rst`, 5 in `.md`, 3 in `.mdx` and 6 in C++ comments. `.rst` and `.mdx` are cut by size, 12 lines in the median, and 040 found that sections would earn nothing.
The text itself is the difference. `ng` scores the 64 best chunks by their text (Shimmer), and in a tree with 3,120 chunks of `.rst` among 190,000 code takes nearly all of these places, because it repeats the words of a query in names. A document whose chunks are not read gets no Shimmer score at all,
and that is the strongest feature. Over all chunks of the five large trees Shimmer has a target document among its first 10 files for 65 of 117 `docs` queries, BM25F for 50 ([signals.txt](results/signals.txt)).
12 of the 25 queries still have no target among the candidates ([stages.txt](results/stages.txt)), because the words differ.

**`config-error` of `velox`.** Not build files, CMake or YAML: the targets are 18 places in `.cpp`, 18 in `.h`, 9 in `.rst`. Half of the queries are messages, and their text stands in the source between quotes. Short ones (`isDirectory not implemented`) are common words, so a file that repeats them came first.

**`nl-ident` at span level.** `AzureAccountKeyCredential initialize: …` names a class and its method. The class was a wanted name and `initialize` was not, so the first result was the top of the file with its imports.

**Symbols in C++.** A `.h` was read with the grammar of C, which has no classes, namespaces or templates. All 2,236 headers of `velox` had wrong chunks and hardly a definition. A declaration against a definition costs little: 23 of 25 symbols have the right lines first.

## Kept

Each alone, on tuning data, change of file / span NDCG@10. "Five" are `t3code` (dev half), `juju`, `otp`, `gravitino` and `velox`, 707 queries. `*`: the interval is above zero.

| change | five | where | semble, dev |
| --- | --- | --- | --- |
| **`.h` with the grammar of C++**, also `.hh .cu .cuh .inl .ipp .tpp` | only `velox` has them | `velox` +.014* / +.011*, 15 better, 3 worse | −.000 [−.002, +.001] |
| **the member in a sentence**: the word right behind a wanted name, if a file defines it, as for the symbol `Type.member` | .000 / +.005* | `nl-ident` .000 / +.031*, 9 better, 1 worse | .000, no query moves |
| **quoted**: the share of the query that a chunk has word for word in its string literals, above .3, weight 3 | +.005* / +.007* | `config-error` +.031* / +.040* | −.001 [−.003, +.000] |
| **two sections of every document among the candidates are scored by their text** | +.005* / +.002* | `docs` +.027* / +.014* | .000 |
| **the body, not only the type**: for the symbol `Type::member`, a file that has only the type gains nothing | .000, one query | 300 probes of `velox` +.019* / +.015*, 13 better, 1 worse; `juju` +.001 / +.002 ([probes.txt](results/probes.txt)) | .000 |

The sources are [last.txt](results/last.txt), [docs.txt](results/docs.txt) and [tuning.txt](results/tuning.txt). Together ([tuning.txt](results/tuning.txt), the two binaries):

| tuning data | file | span | better / worse | lines in the top 5 |
| --- | --- | --- | --- | --- |
| `gravitino` + `velox`, 300 | .459 → .480, **+.020 [+.012, +.030]** | .399 → .427, **+.028 [+.016, +.041]** | 33 / 8 | 92 → 91 |
| `juju`, 150 | .551 → .566, +.014 [+.005, +.027] | .508 → .520, +.012 [+.002, +.026] | 5 / 3 | 93 → 93 |
| `otp`, 150 | .528 → .536, +.008 [+.000, +.018] | .478 → .488, +.009 [+.001, +.020] | 7 / 2 | 92 → 91 |
| t3code, dev half, 107 | .838 → .838, −.000 [−.001, +.000] | .798 → .799, +.001 [+.000, +.003] | 3 / 0 | 88 → 89 |
| `config-error`, 117 | +.043 [+.022, +.066] | +.052 [+.029, +.078] | 24 / 3 | 92 → 91 |
| `docs`, 117 | +.032 [+.016, +.050] | +.018 [+.007, +.032] | 10 / 0 | 91 → 90 |
| `nl-ident`, 116 | +.004 [−.001, +.011] | +.031 [+.008, +.059] | 11 / 5 | 93 → 92 |
| `symbol`, 119 | | +.002 [−.001, +.006], with semble's | 4 / 2 | 90 → 90 |
| `cross-lang-misc`, 119 | .000 | .000 | 0 / 0 | 94 → 93 |
| `nl-code`, 119 | −.001 [−.003, +.000] | −.002 [−.004, +.000] | 0 / 3 | 92 → 91 |
| semble's dev half, 817 | .893 → .892, −.001 [−.004, +.001] | | 5 / 8 | 96 → 96 |

**The message must be in a string literal.** 037 tried the same share over the whole text and gave it up because semble lost. The cause is a phrase that is a topic: "request logging middleware" stands word for word in a comment or a guide. In string literals the same weights cost semble half as much, and `config-error` gains more.

## Tried and not kept

| method | change of file / span NDCG@10 | |
| --- | --- | --- |
| **inherited score**, parked by 035, rejected by 037, now on 119 `nl-code` queries | `nl-code` +.002 / −.000, five −.007* / −.011*, 3 better, 52 worse | **closed** |
| **64 files by their vector join the candidates** (037), with one chunk read | `nl-code` +.010* / −.000; five +.004 / +.001, 10 better, 26 worse; 64 more texts | rejected: no span, and twice as many lists get worse |
| **vector per chunk as a feature**, weight 2 (035) | `nl-code` −.003 / +.002; five +.002 / +.002 | rejected |
| the same, its 64 best files join | `nl-code` +.011 / +.002, `nl-ident` −.003 / −.009* | rejected |
| **64 files by Shimmer over all chunks** (035) | `nl-code` +.014* / +.005; five +.004 / +.001, 21 better, 37 worse; 142 postings per chunk | rejected |
| all three at once | `nl-code` +.013 / +.005, five +.005 / +.003 | rejected |
| **all weights fitted**, each set judged by a fit on the others | five +.004 to +.006 / +.001, semble −.002 to −.009; only `otp` gains | rejected |
| a weight for "is documentation" | five −.001 to −.002, `cross-lang-misc` −.006* | rejected |
| 32 more documents by BM25F, on top of reading deeper | five +.000 / −.001 | rejected: the files are there, they were not read |
| **16 more documents by the vector of the file**, on top of reading deeper | `docs` +.017* / +.009*, five +.002 [−.000, +.006] / +.001, 7 better, 7 worse | **parked**: it needs the vectors of all documents in one place of the index, about 1% more of it on `gravitino` |
| the same by vectors per chunk, or by Shimmer | `docs` +.012* / +.009*, +.018* / +.006 | no better, and more data |
| three or four sections of a document, or one | +.005 / +.002, +.005 / +.002, +.004 / +.002 | two is enough |
| the section of a document chosen by Shimmer or by its vector | `docs` .000 to +.004 / +.007 to +.017, no interval above zero | rejected |
| the chunk that has the message first in its file | five .000 / +.001, t3code −.005 | rejected |
| `quoted` with weight 6, or from .5 or .7 | five +.006 / +.008 with semble −.003; +.002 to +.004 | 3 from .3 is the middle |

Sources: [nlcode.txt](results/nlcode.txt), [refit.txt](results/refit.txt), [docs.txt](results/docs.txt), [last.txt](results/last.txt). In `nlcode.txt` symbols and semble count as 0 on both sides. `nlcode.txt` and `refit.txt` ran on a version that also brought 32 documents by BM25F, and that counted `.txt` as documentation.

**`nl-code` is closed for this kind of method.** 119 queries show a change of about .01, and there is one at file level: files that are found by meaning do appear among the first ten. They do not get the right lines, and other lists pay for them. 84 of the 100 targets of the four large sets never enter the pool.

## Limits

- **Everything on semble's dev half and the five large trees is in-sample.** About a hundred variants were compared there. Quote `iggy` + `galaxy`.
- **The change for documentation moved nothing on the held-out pair**, though it gained +.03 on 117 tuning queries. All four sets with room gain from it, `velox` most (+.008 / +.006 of it). It was frozen by then, so it stays, but it is not confirmed.
- `iggy` and `galaxy` have had four runs of frozen recipes. Nothing was changed after this one.
- The words of C++ headers are one language in two sets: no held-out set has C++, so the first change rests on `velox`, and on semble's C and C++ repositories, where it is neutral.
- A `.h` of plain C is read with the grammar of C++ too. The two C repositories of the dev half do not change.
- The prototype gives the top 10 of the binary on 1,519 of 1,524 tuning queries ([same.txt](results/same.txt)). The rest are equal scores, at the border of the pool or in the list. `cargo test` checks the fixture (`tests/recipe/reference-043.json`, `results-043.json`).
- While this was measured, a run of the dump overwrote `_cache/037/dump`, which 037 and 040 read. It was made again from 037's own commit, and 317 of 317 checked queries have the candidates that 040 had stored.

## Files

From `experiments/bench`, with `P="mise x -- uv run --with numpy --with scipy --with snowballstemmer python ../043-tune-gravitino-velox"` and `HF_HUB_OFFLINE=1`. Caches: `_cache/043`.

| file | what |
| --- | --- |
| `dump.patch` on `f0a6ac4`, then `ASK=askall DUMP=dump cargo test --release dump_wide -- --ignored`, also `dump_said` | every signal of every file and chunk, for the queries in `_cache/043/askall` |
| `$P/final043.py same`, `golden DIR` | recipe 043 from the dump against the binary (`NG_BIN`); the fixture |
| `$P/compare.py BEFORE AFTER [SETS] [-v]` | two binaries on all tuning sets, by class: [tuning.txt](results/tuning.txt) |
| `$P/decide.py` | [decision.txt](results/decision.txt) and [unjudged.jsonl](unjudged.jsonl) from the stored runs |
| `$P/behind.py [CLASS] [file\|span]`, `causes.py`, `stage.py`, `signals.py` | the queries where 040 is behind, why, at which stage, and which signal knows the answer |
| `$P/last043.py`, `wide043.py`, `nlcode.py`, `refit.py`, `probes.py` | the methods |
| `lab043.py` | shared: the candidates of 040 on this dump |
