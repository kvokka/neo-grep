# 044: recipe 043 on the held-out sets of 042

**`orchard` and `flow` are held out: do not read their queries to design a feature.** This is the one run of recipe 043
(`main` at `481e639`) on them. [043](../043-tune-gravitino-velox/README.md) was frozen without sight of these sets;
[042](../042-heldout-sets-3/README.md) built and judged them with recipe 040 in the pool.

NDCG@10, 420 queries (C# and PHP), paired bootstrap over queries, 95%, 200,000 draws. The other tools and recipe 040 are
the runs stored by 042. Every class of each set: [scores.txt](results/scores.txt).

| | 043 | 040 | best other | 043 - 040 | 043 - best other | |
| --- | ---: | ---: | ---: | --- | --- | --- |
| `orchard`, file | .523 | .508 | .457 semble, all content | +.015 [+.006, +.026] | +.067 [+.038, +.097] | won |
| `flow`, file | .512 | .506 | .469 semble, all content | +.005 [+.000, +.011] | +.043 [+.011, +.076] | won |
| both, file | .518 | .507 | .463 semble, all content | +.010 [+.005, +.016] | +.055 [+.033, +.077] | won |
| `orchard`, span | .464 | .452 | .340 semble, all content | +.012 [+.003, +.023] | +.124 [+.083, +.167] | won |
| `flow`, span | .463 | .442 | .393 zvec-grep | +.021 [+.007, +.039] | +.069 [+.028, +.112] | won |
| both, span | .463 | .447 | .354 semble, all content | +.017 [+.008, +.027] | +.109 [+.080, +.139] | won |

By class, both sets, 70 queries each, 043 minus the best other tool:

| class | file | span |
| --- | --- | --- |
| config-error | +.103 [+.051, +.157] won | +.048 [-.018, +.116] tie |
| cross-lang-misc | +.035 [-.020, +.091] tie | +.037 [-.018, +.095] tie |
| docs | -.003 [-.060, +.050] tie | +.046 [-.022, +.119] tie |
| nl-code | -.003 [-.029, +.020] tie | -.005 [-.046, +.030] tie |
| nl-ident | +.089 [+.029, +.153] won | +.256 [+.158, +.356] won |
| symbol | +.080 [+.031, +.136] won | +.125 [+.060, +.195] won |

- No class of either set is lost. The one loss of 040 here, `nl-code` on `orchard` at file level, is a tie now: -.013 [-.033, +.006].
- Against 040 the gain is in `config-error` (file +.045 [+.020, +.075], span +.042 [+.018, +.073]) and in `nl-ident` at span level (+.052 [+.012, +.102]). Nothing falls beyond noise.
- Lines in the top 5: 86.7, with 040 87.6. The gain is not bought with output.

## Limits

1. The results of 043 that 040 did not return were not judged: they count as wrong, so these numbers are a lower bound for 043. The rivals and 040 had every top-5 result in the pool.
2. `docs`, `nl-code` and `cross-lang-misc` are ties, as on every set before. 70 queries per class give about ±.06.
3. zvec-grep reads C# as plain text (042): its distance on `orchard` says nothing about a language that it parses.
4. One model wrote the queries, the labels and the verdicts of these sets (042).
5. While looking at the format of a stored run, the orchestrator printed the text of one query (`orchard-nl-code-01`). Nothing was tuned after that.
6. `compare.py` treats zvec-grep's entities and its printed lines as two rivals and takes the better.
