# 007: ranking

A linear score over files replaces semble's rerank stack. Candidates, chunks and both static models stay semble's.

| NDCG@10, mean over repos | semble 0.9.1 | recipe | difference, 95% interval | first result relevant |
| --- | ---: | ---: | --- | --- |
| dev, 41 repos, 8-fold held-out | 0.8661 | 0.9008 | +0.035 [+0.016, +0.054] | 77.0% → 81.9% |
| dev, weights fitted on it | 0.8661 | 0.9038 | +0.038 [+0.019, +0.057] | 77.0% → 82.4% |
| **test, 22 repos, never used for a choice** | 0.8361 | **0.8861** | **+0.050 [+0.022, +0.082]** | 70.2% → 78.9% |
| all 63 repos | 0.8556 | 0.8976 | +0.042 [+0.026, +0.058] | 74.6% → 81.2% |
| t3code, 197 queries, span labels | 0.5067 | 0.5427 | +0.036 [+0.010, +0.063] | 45.7% → 54.3% |

semble's constants were tuned on all 1251 queries, so semble has seen the test repos and this recipe has not. The
t3code set is the only one neither side has seen. Its interval resamples queries of one repository. The other
intervals resample repos, then queries inside each.

The test split was scored after `model.json` was frozen, and the recipe did not change afterwards.

## Recipe

Weights are in `model.json`. Features of a file are sums, maxima and lookups. No inference beyond the query embedding
that semble already computes.

### What the index holds

- Per chunk: what semble has (Shimmer postings, blink vector, file, line span).
- Per file: path, number of `/` in the path, name words, definitions, and two blink vectors (below).
- Term table: for each stemmed word, `df` = files that hold it anywhere (text or name), `ddf` = files that hold it in the
  name of a function or type.
- For `cov_chunk`: which stemmed words occur in which chunk.
- **Words.** Match `[A-Za-z_][A-Za-z0-9_]*|[0-9]+`, split each match with
  `[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+`, lowercase.
- **Stem.** Strip the longest suffix from the list below that leaves at least 4 letters (skip `s` after another `s`).
  Then, if at least 6 letters are left and they end in `iz` or `at`, strip those 2 letters.
  `izations ization isation ations ation ators ator ments ment ings ing ers er ors or ies ied ions ion ives ive ables
  able als al es ed ly e s y`
- **Name words of a file.** Stems of the base name without its last extension. If the base name is `index`, `mod`,
  `main`, `lib`, `init`, `__init__`, `package` or `default`, use the parent directory instead.
- **Definitions.** From tree-sitter (`definitions()` in `build.py`): name, kind (`func`, `type`, `value`, `decl`), line.
  The name is the part after the last `.`, `:` or `\`. Locals are skipped. `decl` is a C prototype. `struct x *` is a
  use, not a definition. `a.b = function` counts as `func` in JavaScript, TypeScript and Lua.
- **File vector.** Normalised sum of the normalised vectors of its chunks.
- **Path vector.** blink embedding of the words (split, lowercase, not stemmed, joined with spaces) of the last directory
  and the base name.

### Query

1. Words of the query, minus stopwords (`STOP` in `features.py`), minus one-letter words, stemmed, deduplicated: the
   terms `T`.
2. `N` = files. `idf(t) = ln(1 + (N - df + 0.5) / (df + 0.5))`, 0 if `df = 0`. `didf(t)` is the same with `ddf`, but 0
   only if `df = 0`.
3. Wanted names `W`: for a symbol query (semble's regex), the whole query and its last part. For any query, words with
   an inner capital or an underscore. Names of one letter are dropped.

### Candidates

Top 128 chunks by Shimmer (score > 0) and top 128 by blink, as sets. Candidate files are the files of these chunks,
plus every file that defines a name in `W`, compared without case and underscores.

### Score of a file

`score = sum of weight * feature`. "Pool chunks" are the file's chunks in either top 128.

| feature | weight | value |
| --- | ---: | --- |
| `sp_sum3` | 2.05 | (sum of the 3 best Shimmer scores of its pool chunks) / 3 / (best Shimmer score of the query) |
| `sp_rrf` | 2.29 | 61 / (60 + best Shimmer rank of its chunks, 1-based), 0 if none is in the Shimmer top 128 |
| `de_file` | 1.67 | cosine(query, file vector), min-max scaled over the candidate files |
| `de_path` | 1.65 | cosine(query, path vector), min-max scaled over the candidate files |
| `extra_parts` | -3.89 | number of distinct name words that are not in `T`, divided by 4 |
| `d_best` | 2.79 | best function or type name: `g / sum(didf over T) * g / sum(didf over the name's words)`, with `g` = sum of `didf` over the name's words that are in `T` |
| `cov_chunk` | 1.76 | best of its pool chunks (first 24): sum of `idf` of the terms in the chunk / sum of `idf` over `T` |
| `ex_func` | 1.73 | 1 if it defines a function whose name equals a name in `W`, case-sensitive |
| `ex_type` | 0.58 | the same for a type |
| `depth` | -2.21 | number of `/` in the path below the indexed root, divided by 5 |
| `is_test` | -1.70 | 1 for semble's test patterns, or `test`, `tests`, `testing`, `spec`, `specs` between two of `/ _ .` or a path end, case-insensitive; 0 if the query asks for tests (`TEST_WORDS`) |
| `is_reexport` | -0.76 | 1 for `__init__.py` and `package-info.java` |
| `is_example` | -0.32 | 1 for semble's example patterns; 0 if the query asks for examples or docs (`DOC_WORDS`) |
| `is_compat` | -0.18 | 1 for a directory `compat`, `_compat`, `legacy`, `deprecated`, `vendor`, `third_party`, `v<number>-compat` |

In `d_best`, a name word that no definition statistics cover counts 0.1. Min-max is `(x - min) / max(max - min, 1e-6)`.

### From files to results

1. Order the chunks of a file by `rrf / best rrf + 1 if a function or type named in W starts in the chunk`. `rrf` is
   semble's fusion over the 128 + 128 pool: k = 60, dense weight 0.3 for symbol queries and 0.5 otherwise.
2. The n-th chunk of a file (n from 0) gets `score - 10 n`. Sort, cut to 10. In practice: the best chunk of each of the
   10 best files, then second chunks if fewer than 10 files are left.

`_cache/007/recipe-top10.json` (written by `final.py report`) holds the resulting lists for all 1251 queries: use it as
the parity fixture for the Rust port.

## Which gains survive

Each row trains on dev only. "t3code" is the 197-query set.

| variant | dev, held-out folds | test | t3code |
| --- | ---: | ---: | ---: |
| semble 0.9.1 | 0.8661 | 0.8361 | 0.5067 |
| semble's formula, constants re-tuned on dev | 0.8700 | 0.8390 | |
| `sp_sum3 sp_rrf de_file` only | 0.8200 | 0.8129 | |
| + `extra_parts` | 0.8685 | 0.8536 | |
| + `d_best` | 0.8824 | 0.8642 | |
| + `de_path` | 0.8897 | 0.8755 | |
| + `cov_chunk` | 0.8911 | 0.8739 | |
| + `ex_func ex_type` | 0.8933 | 0.8851 | |
| + `depth` | 0.8998 | 0.8865 | |
| + path priors = **recipe** (weights not rounded) | 0.9008 | 0.8869 | 0.5427 |
| recipe - `extra_parts` | 0.8893 | 0.8747 | 0.5450 |
| recipe - `d_best` | 0.8903 | 0.8850 | 0.5355 |
| recipe - `de_path de_file` | 0.8817 | 0.8810 | 0.5187 |
| recipe - `cov_chunk` | 0.8954 | 0.8869 | 0.5292 |
| recipe - `ex_func ex_type` | 0.8976 | 0.8755 | 0.5231 |
| recipe - `depth` | 0.8945 | 0.8863 | 0.5363 |
| recipe - path priors | 0.8998 | 0.8865 | |
| recipe - `sp_sum3 sp_rrf` | 0.8933 | 0.8693 | |
| recipe + `neigh` (import hop) | 0.9009 | 0.8805 | 0.5452 |
| recipe + `indeg` (import hub) | 0.8989 | 0.8861 | |
| all 71 features | 0.9001 | 0.8978 | 0.5305 |

- **Holds on both held-out sets:** exact definitions through a full definition index, and the two file-level blink
  vectors. The whole recipe holds.
- **Holds on the benchmark only:** `extra_parts`, the strongest single feature there (+0.056 over retrieval alone on
  dev). It adds nothing on t3code. The benchmark's queries were written per file and often paraphrase its name.
- **Dev gain that test does not confirm:** `cov_chunk` (+0.005 on dev, 0.000 on test) and `depth` (+0.006, 0.000). Both
  help on t3code (+0.014, +0.006), so they stay.
- **No evidence either way:** the path priors add +0.001 on dev and 0.000 on test. Only 3 of 979 relevant dev files are
  tests and 1 dev query asks for docs. The intent gate changes 2 dev queries. Keep both as product rules, not as
  measured wins.
- **Dev noise:** re-tuned semble constants (+0.003 on test, interval -0.008 to +0.014) and the import neighbourhood
  (-0.006 on test, +0.003 on t3code).
- Most single-feature differences in the table are smaller than their noise. Only the total has an interval above 0 on
  every set.
- All 71 features score higher on test (0.898) and lower on t3code (0.531). I did not switch to them: that would be a
  choice made on test.

## Per category and language

Categories are means over queries, languages are means over repos. A language has 1 repo in test (Python has 4), so
read a test cell as one repository. Dev cells use the fitted weights.

| category | n dev | semble dev | ours dev | n test | semble test | ours test |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| architecture | 216 | 0.825 | 0.872 | 128 | 0.763 | 0.824 |
| semantic | 466 | 0.859 | 0.902 | 237 | 0.841 | 0.889 |
| symbol | 135 | 0.954 | 0.960 | 69 | 0.960 | 1.000 |

| language | n dev | semble dev | ours dev | n test | semble test | ours test |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| bash | 40 | 0.867 | 0.912 | 20 | 0.866 | 0.982 |
| c | 40 | 0.786 | 0.857 | 20 | 0.711 | 0.775 |
| cpp | 40 | 0.876 | 0.907 | 20 | 0.768 | 0.959 |
| csharp | 40 | 0.836 | 0.930 | 20 | 0.863 | 0.861 |
| elixir | 38 | 0.932 | 0.961 | 20 | 0.908 | 0.913 |
| go | 38 | 0.910 | 0.895 | 20 | 0.941 | 0.972 |
| haskell | 40 | 0.692 | 0.746 | 20 | 0.762 | 0.859 |
| java | 41 | 0.849 | 0.873 | 20 | 0.868 | 0.836 |
| javascript | 40 | 0.886 | 0.906 | 20 | 0.920 | 0.943 |
| kotlin | 40 | 0.872 | 0.891 | 20 | 0.726 | 0.844 |
| lua | 40 | 0.884 | 0.938 | 20 | 0.738 | 0.903 |
| php | 40 | 0.915 | 0.938 | 20 | 0.825 | 0.869 |
| python | 103 | 0.884 | 0.922 | 81 | 0.852 | 0.905 |
| ruby | 38 | 0.947 | 0.967 | 20 | 0.838 | 0.890 |
| rust | 40 | 0.887 | 0.896 | 20 | 0.793 | 0.777 |
| scala | 39 | 0.932 | 0.947 | 20 | 0.911 | 0.912 |
| swift | 40 | 0.882 | 0.926 | 13 | 0.790 | 0.795 |
| typescript | 40 | 0.693 | 0.786 | 20 | 0.826 | 0.858 |
| zig | 40 | 0.899 | 0.949 | 20 | 0.932 | 0.928 |

Losses: Go on dev, Rust, Java, Zig and C# on test. On dev 86 queries gain a relevant first result and 42 lose it.

t3code by class:

| class | n | semble | recipe | difference, 95% interval | by file only: semble | by file only: recipe | targets in the 128 + 128 pool |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| all | 197 | 0.5067 | 0.5427 | +0.0360 [+0.0104, +0.0628] | 0.6542 | 0.6907 | 0.951 |
| nl-code | 40 | 0.1305 | 0.1083 | -0.0222 [-0.0805, +0.0323] | 0.2534 | 0.2163 | 0.825 |
| config-error | 40 | 0.2902 | 0.3374 | +0.0472 [+0.0015, +0.0947] | 0.5436 | 0.6562 | 0.942 |
| nl-ident | 40 | 0.8163 | 0.8717 | +0.0555 [+0.0077, +0.1190] | 0.9539 | 0.9888 | 1.000 |
| symbol | 40 | 0.8388 | 0.8890 | +0.0502 [+0.0103, +0.0971] | 0.8907 | 0.9583 | 1.000 |
| cross-lang-misc | 29 | 0.5020 | 0.5229 | +0.0209 [-0.0687, +0.1119] | 0.6391 | 0.6215 | 0.991 |
| docs | 8 | 0.2783 | 0.4360 | +0.1577 [+0.0000, +0.3943] | 0.5845 | 0.6577 | 1.000 |

- Queries that paraphrase behaviour without any identifier (`nl-code`) fail with both tools, and the recipe does not
  help (-0.022, interval -0.08 to +0.03). 82% of their targets are in the pool, so most of that loss is ordering that
  these features cannot fix.
- The right file with the wrong chunk costs the recipe 0.15 (0.691 by file, 0.543 by span). The semble benchmark
  cannot show this: only 33 of its 817 dev queries have line spans. On those 33 the recipe scores 0.933 and semble 0.949.

## Failure analysis of semble on dev

188 of 817 queries have an irrelevant first result. Full table: `failures-dev.tsv`. I assigned one class per query by
reading the query, the targets and the first results. I opened code only for a few of the doubtful ones, so treat the
class sizes as approximate. "Fixed" counts queries whose first result is relevant with the recipe.

| class | count | fixed | examples (query: target, outranked by) |
| --- | ---: | ---: | --- |
| target's own file or directory name says the concept | 72 | 40 | "WebSocket client implementation": `client_ws.py`, `client.py` · "HTTP response settling and status code validation": `settle.js`, `adapters/http.js` · "reloading changed plugin files...": `reloader.lua`, `loader.lua` |
| sibling with the same vocabulary | 40 | 15 | "UDP socket send and receive": `unix/udp.c`, `win/udp.c` · "how pandoc reads a DocBook XML document": `Readers/DocBook.hs`, `Writers/DocBook.hs` · "ZodError": `v4/core/errors.ts`, `v3/ZodError.ts` |
| usage, docs-heavy facade or re-export outranks the definition | 25 | 11 | "ClientResponse": `client_reqrep.py`, `client.py` · "Vitest": `node/core.ts`, `node/project.ts` · "basic_json": `json.hpp`, `is_sax.hpp` |
| label doubtful | 21 | 6 | "Router" in chi: label `mux.go`, the interface is in `chi.go` · "immutable pair container": label `Pair.java`, `ImmutablePair.java` first · "node version manager nvm": label `node.plugin.bash`, `nvm.plugin.bash` first |
| narrow file named after the concept outranks the large central file | 18 | 9 | "TypeHandler and custom type mapping": `SqlMapper.cs`, `SqlMapper.TypeHandler.cs` · "route grouping with sub-routers": `mux.go`, `route_headers.go` · "preload for loading associations": `query.ex`, `preloader.ex` |
| vocabulary gap | 5 | 0 | "running work after returning an HTTP response": `background.py`, `routing.py` · "application startup and command line entrypoint": `main.rb`, `base.rb` · "parses table structures": `GridTable.hs`, `Mdoc.hs` |
| right file, wrong chunk (span labels) | 3 | 1 | "how res.redirect builds the Location header" · "how app.render resolves views" · "app.set and settings storage" (all express) |
| the project's name in the query | 2 | 2 | "function to enable a bash-it component": `helpers.bash`, `bash-it.aliases.bash` · "how Application configures and boots a Vapor server": `Application.swift`, `Application+HTTP+Server.swift` |
| test outranks the implementation | 2 | 2 | "how the JSON scanner tokenizes": `Scanner.zig`, `scanner_test.zig` · "how std.testing.expect...": `testing.zig`, `scanner_test.zig` (only 2 cases) |

Two causes stand out:

- semble asks how much of the *query* the path covers. How much of the *file name* the query explains is a far better
  signal: +0.029 against +0.056 when added alone to retrieval. It separates `jump.lua` from `jump2d.lua`.
- semble lifts a definition from outside its 50 + 50 pool only if the file name matches the symbol. `class
  ClientResponse` in `client_reqrep.py` gets no boost. A full definition index closes that.

### Ceiling

Recall of the dev targets in the fused candidates before reranking. With a perfect order NDCG@10 equals about the same
number.

| candidates | recall | files |
| --- | ---: | ---: |
| semble's pool (50 + 50) | 0.988 | 20 |
| top 50 fused | 0.979 | 14 |
| top 128 fused | 0.995 | 28 |
| top 500 fused | 1.000 | 64 |

Retrieval does not limit this benchmark.

## Features tried

71 features, defined in `features.py` and `skeleton.py`. Each group alone on top of retrieval, and left out of the full
set (dev, 8-fold held-out, semble = 0.8661, all features = 0.8997):

| group | retrieval + group | all - group |
| --- | ---: | ---: |
| (retrieval only) | 0.8244 | |
| file name: coverage, precision, ordered match | 0.8775 | 0.9003 |
| file name with path-specific `idf` | 0.8733 | 0.8998 |
| skeleton: file, path, definition and comment vectors, Shimmer over signatures | 0.8661 | 0.8975 |
| definitions with definition-specific `idf` | 0.8539 | 0.8975 |
| definition names, signature lines, ordered multi-word names | 0.8503 | 0.9027 |
| directories (path-specific `idf`) | 0.8486 | 0.8999 |
| exact identifier definitions | 0.8348 | 0.8968 |
| depth, file length, name length | 0.8336 | 0.8971 |
| priors: test, example, generated, re-export, compat | 0.8326 | 0.8978 |
| body and comment BM25, chunk coverage, word pairs | 0.8306 | 0.8993 |
| import hop and hub | 0.8302 | 0.8998 |
| directories | 0.8256 | 0.8996 |
| retrieval | | 0.9001 |

- The features overlap: no group is needed once the others are there. That is why 14 of them reach the same score.
- Single features on top of retrieval: `fit-single-dev.txt`. Selection order: `select-dev.txt`. Compact sets:
  `compact-dev.txt`.
- Ordered multi-word match (`retry delay` against `retryDelay`) adds +0.015 alone as a file name and +0.005 as a
  definition name. Adjacent word pairs inside a chunk add +0.001. None adds anything to the recipe.
- Position in file was not tested: labels are whole files, so the benchmark cannot judge it.
- LightGBM LambdaRank on the same features reaches 0.891 to 0.894 on held-out dev folds, below the linear model
  (`gbdt-dev.txt`). More model capacity does not help here.
- semble's own steps on dev, removed one at a time: stem boost -0.037, saturation -0.026, definitions -0.025, file
  coherence -0.018, path penalties -0.008, all of them -0.136 (`tune-dev.txt`).
- Returning one chunk per file first does not explain the gain. The same change to semble moves it by 0.000.

## Query-time cost

Estimates from operation counts (`cost.py`), not measured in Rust. Median query: 32 candidate files (p95 88), 181
candidate chunks (p95 220).

| feature | work per query, median (p95) | estimate | extra index |
| --- | --- | ---: | --- |
| `sp_sum3`, `sp_rrf` | one pass over the pool | < 1 µs | none |
| `de_file`, `de_path` | 64 (176) dot products of 256 int8 | 2 µs (5 µs) | 512 B per file |
| `extra_parts`, `depth`, priors | word ids and flags of 32 (88) files | 1 µs | about 20 B per file |
| `d_best` | 69 (493) definitions that share a word with the query, from word-to-definition postings | 2 µs (15 µs) | about 8 B per definition word |
| `ex_func`, `ex_type` | one hash lookup per wanted name | < 1 µs | sorted name table |
| `cov_chunk` | 5 (8) terms against 181 (220) chunks, from word-to-chunk postings | 5 to 50 µs | word-to-chunk postings, the largest addition |

`cov_chunk` must come from postings. Tokenising the candidate text at query time means 114 KB (p95 171 KB), about 0.3 to
1 ms. If neo-grep has no word-to-chunk postings, drop `cov_chunk` and refit: 0.8954 dev, 0.8869 test, 0.5292 t3code.

## Limits

- The choice of features used dev cross-validation many times, so the dev number is slightly optimistic. Test and t3code
  are not.
- `depth` and `is_test` depend on where the index root is. Benchmark roots are small source directories without tests.
- `comment_mask()` finds comments by line prefix. The recipe does not use it.
- The order of `select-dev.txt` was computed before the extractor learned `a.b = function` in JavaScript. The choice was
  checked again afterwards (`compact-dev.txt`).
- The feature code is Python and was never timed as a product.

## Reproduce

From `experiments/bench`, with `P="mise x -- uv run ../007-ranking"`:

```bash
$P/build.py            # index the 63 repos with semble's objects, about 1 to 5 min
$P/lab.py              # check: the replica of semble's ranking equals semble (21 of 1251 lists differ, ties only)
$P/skeleton.py         # file-level vectors
$P/features.py         # feature matrix
$P/final.py freeze     # fit on dev, write model.json
$P/final.py report     # dev, test, all, per category and language; asserts the metric against bench.py
$P/variants.py         # the survival table
$P/t3code.py           # second held-out set, see the note in the file
```

Analysis: `failures.py`, `ceiling.py`, `tune.py`, `fit.py [single|l2]`, `select_features.py`, `compact.py`, `gbdt.py`,
`cost.py`. Caches go to `experiments/_cache/007`.
