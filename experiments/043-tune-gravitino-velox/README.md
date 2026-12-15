# 043: `gravitino` and `velox` as tuning sets

The held-out results follow after the run of the frozen recipe.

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

**`docs` of `velox`.** Nothing is missing from the index: every target of grade 2 is in it. They are 16 `.rst`, 5 `.md`, 3 `.mdx` and 6 C++ comments. `.rst` and `.mdx` are cut by size, 12 lines in the median, and 040 found that sections would earn nothing.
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
