# 037: `juju` and `otp` as tuning sets

`juju` and `otp` may be read from now on: 300 queries on large trees, 50 of them `nl-code`, 50 `docs`. Three small changes were kept. None needs more output, time or index.

1. **`Type.member` shows the member, not the type**: `ProgressTracker.steps` started with the class.
2. **A symbol with a word for its kind is a symbol**: `LayerParams record`, `class Foo`, `Pinger interface`.
3. **The vector of a file counts a token by the root of how often the file has it.** Before, the few tokens that are everywhere decided.

Frozen as commit `93c6d58`, then one run. "Best other" is the best of semble, semble with all content, zvec-grep (whole entities) and zvec-grep (printed lines). `main` is recipe 031. Intervals: paired bootstrap, 10,000 draws, 95%; on
semble's benchmark repositories are drawn first.

| held out, NDCG@10 | `main` | 037 | 037 − `main` | 037 − the best other | |
| --- | ---: | ---: | --- | --- | --- |
| **`iggy` + `galaxy`, 300, file** | .482 | **.492** | **+.010 [+.004, +.017]** | +.074 [+.042, +.106] | won |
| **`iggy` + `galaxy`, span** | .434 | **.441** | **+.007 [+.001, +.013]** | +.077 [+.046, +.109] | won |
| `iggy`, file / span | .462 / .419 | .466 / .421 | +.004 [−.000, +.011] / +.002 [−.001, +.006] | +.043 [+.006, +.084] / +.045 [+.007, +.085] | won |
| `galaxy`, file / span | .503 / .450 | .518 / .461 | +.016 [+.004, +.028] / +.011 [+.000, +.022] | +.105 [+.055, +.157] / +.109 [+.061, +.160] | won |
| t3code test half, file | .779 | .789 | +.011 [+.001, +.023] | +.142 [+.098, +.189] | won |
| t3code test half, span | .698 | .700 | +.002 [−.001, +.007] | +.130 [+.073, +.188] | won |
| semble's benchmark, test, 22 repositories | .8778 | .8759 | −.002 [−.011, +.007] | +.040 [+.011, +.072] | won |
| semble's benchmark, all 63 | .8893 | .8864 | −.003 [−.009, +.002] | +.031 [+.014, +.048] | won |

All tables, with every class: [decision.txt](results/decision.txt).

## What was not won

| | `main` | 037 | 037 − the best other | |
| --- | ---: | ---: | --- | --- |
| symbol queries of `otp`, span | .953 | **.992** | −.003 [−.008, +.000], was −.042 [−.089, −.003] | **tie, no longer a loss**; tuning set |
| `otp`, file | .520 | .528 | +.041 [+.009, +.074] semble, all content | won **on a tuning set** |
| `otp`, span | .467 | .479 | +.026 [−.010, +.062] zvec-grep | **tie** |
| `docs`, file, held out (50 queries) | .271 | .290 | +.027 [−.060, +.120] zvec-grep | **tie** |
| `docs`, file, all four sets (100) | .319 | .335 | +.062 [+.003, +.125] zvec-grep | won, but half of the queries are tuning data |
| `nl-code`, held out (50), file / span | .037 / .025 | .037 / .025 | −.007 [−.060, +.034] / −.004 [−.045, +.028] zvec-grep | **tie, not one query changed** |
| `nl-code`, all four sets (100), file / span | .076 / .051 | .079 / .055 | −.013 [−.057, +.025] / −.009 [−.044, +.022] zvec-grep | **tie** |

**One loss is new.** Symbol queries on semble's benchmark, test and dev together: .968 → .959, −.009 [−.018, −.002]. Each half alone includes zero. Against semble they are a tie, as before (+.003 [−.017, +.024], was +.012). It is the
vector: in `SqlMapper`, `Blueprint` and `formatter` the large file that repeats the name lost its lead over a small one that also defines it. The recipe was frozen when this showed, so it is not repaired here.

**101 of the 1,500 results in the held-out top 5 were never judged** (`iggy` 56, `galaxy` 45; `main`: 0). They count as wrong, so the held-out numbers are a lower bound. They are in [unjudged.jsonl](unjudged.jsonl), not labelled.

## Cost

t3code, 960 queries in random order, each binary with its own index, next to a second copy of `main` ([cost.txt](results/cost.txt)):

| median (p95) | `main` | `main`, copy | 037 |
| --- | ---: | ---: | ---: |
| wall, warm | 7.57 ms (10.88) | 7.50 ms (10.81) | 7.55 ms (10.87) |
| CPU | 18.95 ms | 18.84 ms | 18.94 ms |
| peak RSS | 29.3 MB | 29.4 MB | 29.2 MB |
| output, `-k 10` | 7.6 KB | 7.6 KB | 7.5 KB |
| index build, wall / CPU, 5 builds | 3.17 / 20.6 s | 3.14 / 20.7 s | 3.23 / 20.6 s |
| index on disk | 52.1 MB | 52.2 MB | 52.2 MB |

Output and `r100L` (span recall in the first 100 returned lines):

| | lines in the top 5 | `r100L` |
| --- | --- | --- |
| `iggy` + `galaxy`, held out | 90 → 90 | −.001 [−.005, +.003] |
| t3code test half | 90 → 90 | −.005 [−.013, +.000] |
| all four sets | 92 → 92 | +.002 [−.002, +.007] |
| the vector alone, on `juju`, `otp` and the t3code dev half | 92.0 → 92.0 | +.004 [−.003, +.012] |
| the member alone | 92.0 → 92.0 | .000 |
| the kind alone | 92.0 → 92.0 | +.001 [+.000, +.002] |

## Causes

`main` is behind the best other tool at file or span level on 80 of the 300 queries ([causes.txt](results/causes.txt), one cause per query, the first that fits). The best other is chosen per query, so this counts 80 wins of four tools
together.

| cause, `juju` / `otp` | symbol | nl-ident | config-error | docs | cross-lang | nl-code | all |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `Type.member`, or a name and its kind | 0 / 3 | | | | | | 3 |
| no target file among the candidates | | | 1 / 1 | 3 / 2 | | 2 / 8 | 17 |
| a target file ranked below 10 | | | 0 / 1 | 1 / 2 | 1 / 3 | 2 / 0 | 10 |
| only a whole entity of zvec-grep reaches the lines | | 0 / 2 | 0 / 2 | 0 / 1 | 1 / 0 | | 6 |
| right file, other lines before | 1 / 0 | 1 / 2 | 1 / 0 | 1 / 0 | 1 / 0 | | 7 |
| other files before | 1 / 1 | 5 / 7 | 4 / 4 | 4 / 4 | 1 / 2 | 2 / 2 | 37 |
| all | 2 / 4 | 6 / 11 | 6 / 8 | 9 / 9 | 4 / 5 | 6 / 10 | 80 |

**Symbols of `otp`.** The label wants the definition with its comment. For a class, interface or enum `ng` prints the first chunk of it, and that is a hit: 21 of 25. Four were behind. In two, `NoThruTrafficEdgeRenderer.renderEdge` and
`ProgressTracker.steps`, the query names a class and its method, both have a definition in the file, and the class came first. `LayerParams record` was no symbol because of its second word, so the rules of 031 were off. In
`findInclinedEdgeLevelInfo`, seven files define it and the one with grade 2 is sixth: left as it is. Overloads, constructors and annotations cost nothing here.

**`nl-code` and `docs` fail for want of words.** On all 50 `nl-code` queries of the two sets, not only those where another tool is ahead, 38 have no target file among the candidates; `docs` 21, cross-lang 28, config-error 15
([stages.txt](results/stages.txt)). No single signal knows them. Queries with a target file among the first k, of 50 ([where.txt](results/where.txt)):

| | `nl-code` @10 | @64 | @128 | @256 | `docs` @10 | @64 | @128 | @256 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25F | 6 | 12 | 14 | 21 | 20 | 28 | 33 | 35 |
| Shimmer, all chunks | 6 | 15 | 15 | 20 | 24 | 30 | 35 | 36 |
| vector per chunk | 6 | 19 | 23 | 29 | 21 | 28 | 35 | 36 |
| vector per file, as in `main` | 6 | 16 | **29** | **33** | 21 | 26 | 28 | 35 |
| the best of seven signals | 15 | 30 | 37 | 42 | 30 | 36 | 41 | 42 |

The vector of a file is in the index, finds twice as many as BM25F at 128, and only orders what BM25F brings. That led to the third change and to the pools below.

## Kept

**Member and kind.** No labelled query gets worse. They change 4 labelled queries, so [probes.py](probes.py) drew 1,232 from the definitions of the dev repositories, `juju` and `otp`: `Type.member` for a method of the only type
of a file, and `name kind` with the keyword of the source. Span NDCG@10 ([symbols.txt](results/symbols.txt)):

| probes | semble's dev repositories | t3code | `juju` | `otp` | better / worse |
| --- | --- | --- | --- | --- | ---: |
| `Type.member` | .934, +.048 [+.031, +.067] | .954, +.042 [+.016, +.073] | .885, +.089 [+.054, +.127] | .952, +.048 [+.023, +.077] | 68 / 0 |
| `name kind` | .976, +.018 [+.010, +.027] | .980, +.016 [+.004, +.032] | .953, +.036 [+.013, +.064] | .963, +.037 [+.017, +.060] | 47 / 0 |

The words are `class interface struct enum record trait type function method func def fn object module`, in any case. If the file defines the member, only the member gets the bonus of a definition, and one after the start of the type
comes before one that stands earlier in the file.

**The vector.** Alone, on three tuning sets (407 queries): file +.007 [+.002, +.013], span +.007 [+.002, +.012], 35 better, 14 worse; semble's dev half −.003 [−.011, +.003]. Any power from .3 to .6, or the logarithm, gives the same
([vecs.txt](results/vecs.txt)). All weights stay as they were. The index has a new version and is rebuilt once.

No class of a tuning set loses beyond noise ([tuning.txt](results/tuning.txt)). Nearest: semble's symbols −.008 [−.019, +.000].

## Tried and not kept

Change of file / span NDCG@10. "Three sets" is `juju`, `otp` and the t3code dev half; "both" is `juju` and `otp`.

| method | result | |
| --- | --- | --- |
| **inherited score, parked by 035**: a definition gets 85% of the score of the best chunk that uses its name | **`nl-code` .000 / .000 on the 50 new queries**; both −.006 [−.010, −.002] / −.009 [−.014, −.004], `nl-ident` −.027. With share .7: −.001 / −.002 ([inherit.txt](results/inherit.txt)) | **rejected for good** |
| the 64 files with the best vector join the candidates, 1, 2 or 4 of their chunks are read | on top of the new vector +.002 to +.003 / .000, 5 to 7 better and 11 to 12 worse at span level; `nl-code` +.008 / −.001; up to 70% more texts ([names.txt](results/names.txt)) | rejected |
| the same, instead of some of the 64 texts | −.001 / −.001 | rejected |
| pool twice as wide; 64 files by density, Shimmer or chunk vector | both −.001 to +.001 ([pools.txt](results/pools.txt)) | rejected |
| the weights refitted, each set judged by a fit on the others | both +.002 / +.005, t3code −.004 / −.012, semble −.003 (output not stored) | rejected |
| the same with the wider pool and six new features | against 031 both +.02 / +.01 to +.02, but config-error −.01 to −.03 and semble −.005 to −.009 ([fit2.txt](results/fit2.txt)) | rejected |
| the same only for queries that say much, with the vector of the read chunks, 60 to 169 texts; run after the freeze, on tuning data | on top of 037: three sets +.005 [−.001, +.011] / +.001 [−.003, +.006] at best; `otp` +.005 to +.023, `juju` −.002 to +.002 and −.001 to −.008 at span level, t3code −.014 to +.002 ([next.txt](results/next.txt)) | rejected: it gains on `otp` alone |
| vector of the 64 read chunks as a feature | on top of the new vector +.001 [−.003, +.006] / +.004 [−.001, +.010] ([maxsim.txt](results/maxsim.txt)) | rejected: not proven, and 64 texts more to tokenize |
| idf-weighted MaxSim on the 64 read chunks | +.001 / +.003 [+.001, +.005] at weight 1, less at 2 and 4 | rejected: too little |
| the share of the query that a text has word for word, as a feature of its file | both +.002* / +.003*, config-error +.013* / +.018*, but semble −.002 [−.005, −.000]. Only for queries that say much: nothing ([combo.txt](results/combo.txt), [ablation.txt](results/ablation.txt)) | rejected: semble loses |
| vector of names and comments only, or with code at .2 to .6 | alone much better on `nl-code` (mean reciprocal rank .12 against .06) and `nl-ident`, in the recipe +.002 to +.003 / +.003 to +.004: it repeats what BM25F knows ([filevec.txt](results/filevec.txt)) | rejected |
| the vector with the path, with headers, minus the mean of the repository | +.005 to +.007 / +.003 to +.006, semble −.005 | no better |
| the query's vector without stopwords or by idf | the same within .002 (output not stored) | rejected |
| a name inside a sentence: its definition first, or less so | .000, 1 to 3 queries move | no difference |
| more for tests if the query says "test", for scripts if it says "shell" | +.001 / +.001, semble −.001 to −.003; .000 ([asks.txt](results/asks.txt)) | rejected |

`*`: the interval is above zero. Not tried: documents first for a question. The labels of semble want code for the same questions, so a gain would only tell the benchmarks apart.

## Limits

- **The gains on `juju` and `otp` are in-sample.** Some hundred variants were compared on them. Quote `iggy` + `galaxy`.
- The labels cannot show a difference in `nl-code`: 100 queries, 11 changed or fewer. Every cheap signal has now been tried as a source of candidates and as a feature. What remains is a model that reads the question and the code together.
- The prototype gives the top 10 of the binary on 1,218 of 1,224 tuning queries and 1,226 of 1,232 probes; the rest differ where scores are equal to the last digits ([final.py](final.py)). `cargo test` checks the stages and results of the
  fixture against it (`tests/recipe/reference-037.json`, `results-037.json`).
- The sets of 036 were not opened and not run.

## Files

From `experiments/bench`, with `P="mise x -- uv run --with numpy --with scipy python ../037-tune-otp-juju"`. Caches: `_cache/037`.

| file | what |
| --- | --- |
| `dump.patch` on `ba1ee9b`, then `ASK=ask DUMP=dump cargo test --release dump_wide -- --ignored`, also `dump_fields`, `dump_said`, and `dump_wide` with `probeask`, `probe` | every signal of every file and chunk for the queries in `_cache/037/ask` |
| `$P/final.py same`, `golden` | recipe 037 from the dump against the binary (`NG_BIN`); the fixture |
| `$P/tuning.py`, `$P/decide.py`, `cost.py ROUNDS BUILDS BIN...` | the tables of the tuning data, of the final runs, of the cost |
| `$P/diagnose.py [CLASS] [file\|span]`, `causes.py`, `stages.py`, `where.py` | the queries where `main` is behind, why, and which signal knows the answer |
| `$P/probes.py`, `symbols.py` | the probes and the two rules |
| `$P/wide.py`, then `filevec.py`, `vecs.py`, `pools.py`, `fit.py`, `fit2.py`, `grid.py`, `said.py`, `combo.py`, `ablation.py`, `maxsim.py`, `names.py`, `inherit.py`, `asks.py`, `next.py` | the methods |
| `lab.py`, `last.py` | shared: the prototype of 035 on this dump, the last step of `ng search` |
