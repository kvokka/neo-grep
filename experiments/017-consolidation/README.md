# 017: the one ranking recipe for `ng search`

Code-aware BM25F finds the candidates, a linear score of 7 features orders the files, BM25F picks the chunk. No chunk
vectors, no Shimmer postings, no dense list. Held-out halves, opened once after `model.json` was frozen:

| held out: 22 semble repos (434 queries), 133 t3code queries | semble set NDCG@10 | success@1 | t3code file NDCG@10 | success@1 | t3code span NDCG@10 | success@1 | lines top 5 | r100L |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| semble 0.9.1, default (code only) | .8361 | .702 | .5130 | .429 | .4270 | .376 | 79 | .457 |
| semble 0.9.1, all content | .8288 | .689 | .6470 | .534 | .5354 | .459 | 75 | .590 |
| order of BM25F alone | .7422 | .641 | .7269 | .707 | .6510 | .647 | 57 | .671 |
| recipe without both models | .8126 | .665 | .7588 | .729 | .6606 | .639 | 58 | .690 |
| recipe without Shimmer | .8153 | .667 | .7752 | .744 | .6675 | .647 | 58 | .700 |
| recipe without file vectors | .8340 | .706 | .7762 | .752 | .6723 | .669 | 57 | .691 |
| **recipe** | **.8282** | **.694** | **.7844** | **.752** | **.6772** | **.669** | **58** | **.710** |
| *recipe − semble default* | -.008 [-.052, +.038] | -.008 [-.097, +.086] | +.271 [+.211, +.332] | +.323 [+.233, +.406] | +.250 [+.182, +.318] | +.293 [+.211, +.376] | -21 [-25, -17] | +.253 [+.177, +.330] |
| *recipe − semble all* | -.001 [-.045, +.044] | +.005 [-.084, +.100] | +.137 [+.096, +.178] | +.218 [+.135, +.301] | +.142 [+.089, +.195] | +.211 [+.135, +.286] | -17 [-21, -13] | +.120 [+.063, +.181] |

1. **On t3code the recipe wins clearly, with 23% fewer returned lines.** zvec-grep scores .629 file / .571 span on the same half, at 888 lines.
2. **On semble's own benchmark it is a tie, not a win.** semble's constants were tuned on all of its queries, test included.
3. **The models together are worth their place** (held out, without both: t3code file -.026 [-.046, -.006], semble set -.016 [-.037, +.005]).
   **The 16 MB table alone is not confirmed**: see [The model question](#the-model-question).

Intervals: paired bootstrap, 10,000 draws. Repos are resampled, then queries in each; t3code is one repo, so there it resamples queries.
Every intermediate choice used 41 semble dev repos and the 107 t3-dev queries ([t3-splits.json](../bench/t3-splits.json), the halves of 008).
`J` = half semble dev NDCG@10 + half the mean of t3-dev file and span NDCG@10, from 8 held-out folds.

## Specification

[recipe.py](recipe.py) is the reference, [golden.json](golden.json) has every stage for 10 queries on flask and express.

### 1. Files

1. Files of semble's walk for code, docs and config, plus every other file of the git index. Hidden files count.
2. Skip: over 1,000,000 bytes, blank, symlinks. Outside semble's walk also NUL in the first 8 KB, lock files, `.svg`, `.ndjson`, `.snap`, `.map`, `*.min.js`, `*.min.css`.
3. Language = semble's extension table. A path is relative to the indexed root.

### 2. Chunks

1. `final-pack200` of [012](../012-chunking/README.md): `MAX` 750, `MD_MAX` 500, `PACK` 200, header = enclosing signatures + `kind name`. The header is indexed, not returned.
2. A chunk owns the characters from the start of its first line to the start of the next chunk's first line, the last one to the end of the file.
   Text before the first chunk goes to the first chunk.
3. 012's `chunk_indent` recurses once per indent level and overflows on `zls/tools/langref.html.in`. The reference then cuts the file into plain
   750-byte line windows. Rust needs an explicit stack or a depth limit.

### 3. Words

1. Word: `\w+` (Unicode). Parts: `[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+|[^\W\d_a-zA-Z]+`, lowercased.
2. Stem every ASCII part of 4 or more letters with Snowball English (Porter2).
3. Terms of a word with stems `s1..sn`: each `si`; each neighbour pair `si + s(i+1)`; all of them joined, if n > 2. In the fields `name` and `stem`
   also the exact term `=` + all joined.
4. Length of a field = number of parts, not of terms.

### 4. Fields and definitions

One tree-sitter walk gives both ([syntax.py](syntax.py), node rules in [008/prep.py](../008-lexical/prep.py) `classify`).

1. A definition is a named node whose type matches `DEF` and not `NOT_DEF`, outside functions if the type also matches `VAR`, and that has a name: the `name` field,
   else the end of the `declarator` chain, else the first identifier among the first 4 named children; at most 120 bytes. Elixir: `call` nodes of `def*`.
2. Every character has one field: `name` = the name of a definition, Markdown headings; `comment` = comments and docstrings; `code` = the rest. `name` wins over `comment`.
3. Kind: `func`, `type`, `value`, `decl`, rules in `kind_of`. A `struct x` without a body is a use and has no kind. Only `func` and `type` enter the definition index.
   Its name is the part after the last `.`, `:` or `\`, its line is the first line of the node.

### 5. Postings

| field f | where | w | b | avg |
| --- | --- | ---: | ---: | ---: |
| name | chunk | 6 | 0.75 | 3 |
| comment | chunk | 1.5 | 0.5 | 23 |
| code | chunk | 1 | 0.5 | 54 |
| head (the header) | chunk | 1 | 0.5 | 8 |
| stem (file name without last extension) | file | 2 | 1 | 1.6 |
| dirs (last 3 directories) | file | 1 | 0 | 1 |

```
T(c,t) = sum over the chunk fields of  tf * w / (1 - b + b * len / avg)
stored  u8 = clamp(round((log2 T + 4) * 8), 0, 255);  read back as 2 ^ (u8 / 8 - 4)
P(f,t) = the same sum over stem and dirs, one posting per file, f32
```

Averages are constants, so an edit changes only its own chunks.

### 6. Per file

1. Parts in the file, `len(f)`, without headers. 2. Definitions as (set of stems, name, line). 3. `ddf(t)` = files that define a name with stem t.
4. `vec(f)`: mean of the `blink-code-16M-int8` rows of all tokens of the file text, L2-normalised, then `round(v * 127 / max|v|)` as 256 x i8.

### 7. Query

1. Drop stopwords (`STOP`, 59 words) unless nothing else is left. Each other word adds x = 1 for each of its terms and 0.0625 for its exact term.
2. Two neighbouring words, stopwords included, at most one character apart: x += 0.0625 for last stem of the first + first stem of the second.
3. Typo: a stem of 4+ letters that no text and no path has adds the nearest dictionary term (same first letter, edit distance with transpositions at most 1,
   or 2 from 8 letters; ties: more chunks, then alphabetical) with x = max(x, 1 - distance / length).
4. `N` = chunks, `df(t)` = chunks with t in the text or in their file's path. `idf = ln(1 + (N - df + 0.5) / (df + 0.5))`, 0 if df = 0. `g(t) = sqrt(x) * idf`.

### 8. Candidates

```
path(f)  = sum over t of g * 0.4 * 9 * P / (P + 8)
score(c) = sum over t of g * 1.45 * T / (T + 0.45) + path(file of c)
```

Files of the 128 best chunks (score > 0; ties: lower chunk id, files in path order). Nothing else is added.

### 9. Score of a file

| feature | weight | value |
| --- | ---: | --- |
| `bm` | 1.24 | best chunk score / 10. Not divided by the best score of the query |
| `dens` | 2.68 | `(path(f) + sum of g * u / (u + 2)) / (1.45 * sum of g)` with `u = 1000 * (sum of T over the chunks of f) / len(f)` |
| `shimmer` | 3.43 | best Shimmer score among its chunks in the BM25F top 64, divided by the best of those 64; 0 if it has none there |
| `file_vec` | 2.54 | cosine(query vector, `vec(f)`), min-max scaled over the candidate files: `(x - min) / max(max - min, 1e-6)` |
| `def_name` | 2.65 | max over its definitions of `G / sum of didf(Q) * G / sum of didf(name)`, `G` = sum of didf over stems in both |
| `lang` | 2.12 | 1 if a query word, lowercased, is the file's language or extension ("rust: ...", "zig shim") |
| `is_test` | -3.88 | 1 for a test path, 0 if the query matches `ASKS_TEST` |

- `Q` = distinct stems of 2+ letters of the non-stopwords, after the typo fallback. `didf(t) = ln(1 + (F - ddf + 0.5) / (ddf + 0.5))`, F = files. If no file defines t: `ln(2F + 2)`
  when t is in the index, else 0. In the sum over the name, 0 counts as 0.1.
- Test path: `(^|[/_.-])(tests?|testing|specs?)([/_.-]|$)` on the lowercased path, or `[a-z0-9](Tests?|Specs?|TestCase)\.\w+$`.
- Shimmer score: formula and table in [001, 1.3](../001-semble/README.md). It has no corpus statistics, so it is computed at query time from the chunk text. Input:
  header, newline, text, then 3 x the file stem and the last 3 directories.

### 10. Chunks and output order

1. `W` = wanted names: query words with an inner capital, an underscore, or a leading one; for a symbol query (`SYMBOL`) also the whole query and its last part. 2+ letters.
2. Order the chunks of a file by `score / best score in the file`, + 1 if a `func` or `type` whose name equals a name of W (case-sensitive) starts in the chunk.
3. The n-th chunk of a file (n from 0) is worth `file score - 3 n`. Sort, cut to k. Ties: better file, then better chunk.

## Cost

Counts are exact (`final.py cost`); times are estimates unless marked measured.

| | 63 repos | t3code |
| --- | ---: | ---: |
| chunks / files | 259,371 / 11,287 | 297,571 / 9,820 |
| postings per chunk | 45 | 49 |
| **bytes per chunk**: ids + weights + dictionary | 52 + 45 + 51 = **148** | 61 + 49 + 31 = **141** |
| **bytes per file**: vector + definitions + path postings | 256 + 393 + 18 = **667** | 256 + 244 + 30 = **530** |
| postings read per query, median (p95) | 1,136 (10,507) | 76,311 (189,235) |
| candidate files, median (p95) | 19 (49) | 58 (97) |
| text read for the 64 chunks | 31 KB | 33 KB |

t3code is 47 MB in total. semble needs about 3 KB per chunk (001), so about 580 MB for its 194,243 chunks.

| variant | J | index on t3code | postings read | in the binary | query time on t3code |
| --- | ---: | ---: | ---: | ---: | --- |
| order of BM25F alone | .7332 | 42 MB | 76k | 0 | 0.1 to 0.2 ms |
| recipe without both models | .7925 | 45 MB | 76k, twice (`dens`) | 0 | + 0.1 ms |
| recipe without file vectors | .8069 | 45 MB | same | 1.3 MB | + up to 1.6 ms: Shimmer on 64 chunks, measured through Python, 1 thread |
| recipe without Shimmer | .8055 | 47 MB | same | 17.6 MB | + 5 us: 58 dot products, one query encoding |
| **recipe** | **.8220** | 47 MB | same | 18.9 MB | about 2 ms |
| Shimmer as postings instead | .8206 (against .8216, same 11 features) | + about 290 B per chunk | + 136 per chunk | 1.3 MB | no chunk text read |

Binary sizes are the tables plus `tokenizer.json`. numpy runs the BM25F pass in 1.5 ms (p95 3.3 ms) on t3code, an upper bound.

## What settled each question

### 1. Candidates

Recall of target files, tuning halves, all files, semble's chunks:

| | semble dev @32 / 128 / 500 | t3-dev @32 / 128 / 500 |
| --- | --- | --- |
| BM25F | .961 / .993 / .999 | .871 / .930 / .963 |
| + files that define a wanted name | .963 / .993 / .999 | no change |
| + files that contain an identifier literally | .969 / .993 / .999 | no change |
| + Shimmer | .982 / .996 / .999 | .918 / .960 / .981 |
| + Shimmer only without an identifier in the query | .975 / .996 / .999 | .918 / .960 / .981 |
| + dense list | .984 / .997 / .999 | .893 / .953 / .972 |
| everything | .991 / .997 / 1.000 | .930 / .972 / .981 |

- End to end, the definition pool and the literal pool add at most .001 J: BM25F's name field and joined terms already find them. Both dropped, and the dense list too.
- **Shimmer helps as a score, not as a source.** As a feature it adds +.010 J to a 10-feature ranker. As postings it is no better (.8206 against .8216 from the top 64).
- Pool depth 64, 128, 250, 500: J .8092, .8116, .8091, .8111. 128 is enough.

### 2. Ranker

- 007's 14 features shrink to 5 of its ideas (best sparse score, Shimmer, file vector, definition name, test path) plus `dens` and `lang`. Exhaustive search over the 512 subsets of 10 finalists:

| features | best subset | J | semble dev | t3-dev file / span |
| ---: | --- | ---: | ---: | ---: |
| 1 | bm | .7604 | .7976 | .7596 / .6868 |
| 3 | + shimmer file_vec | .7926 | .8190 | .8056 / .7269 |
| 4 | + def_name | .8055 | .8410 | .8085 / .7316 |
| 5 | + lang | .8114 | .8419 | .8180 / .7438 |
| 6 | bm shimmer file_vec def_name dens is_test | .8157 | .8573 | .8123 / .7359 |
| **7** | **+ lang** | **.8220** | **.8578** | **.8226 / .7496** |
| 8 | + phrase | .8212 | .8562 | .8224 / .7500 |
| 10 | + phrase, exact definition, unexplained file-name words | .8197 | .8623 | .8123 / .7420 |

- 007's strongest feature, unexplained file-name words, gains .006 on semble dev and loses .009 on t3-dev. Dropped.
- The two sets want different weights: semble's whole-file labels reward names and size, t3code's spans reward the best chunk. Weights fitted on one set alone reached about
  .872 (semble) and .78 / .69 (t3code) with 8 features. The shared weights are a compromise.
- The file vector can be the mean over the file's tokens in int8: J .8105, equal to the sum of chunk vectors (.8105). So it does not depend on chunks. Leaving stopwords out of the query vector loses .003.
- One definition extractor (008's walk, 007's kinds) replaces two: J .8105 against .8095.
- No gain: file-level BM25F with length damping, path vectors, depth, MaxSim, dense ranks, generated / example / docs priors.

### The model question

Both models cost 18.9 MB in the binary and a tokenizer pass at index time. Change when a part is removed and the rest refitted:

| without | tuning halves: semble / t3 file | held-out halves: semble / t3 file |
| --- | --- | --- |
| file vectors (16 MB + 1.6 MB, 256 B per file) | -.014 [-.028, -.001] / -.017 [-.043, +.007] | **+.006 [-.009, +.021] / -.008 [-.022, +.006]** |
| Shimmer (1.3 MB, no index) | -.007 [-.020, +.004] / -.026 [-.052, -.003] | -.013 [-.026, -.000] / -.009 [-.024, +.005] |
| both | -.021 [-.038, -.005] / -.040 [-.080, -.001] | -.016 [-.037, +.005] / -.026 [-.046, -.006] |

Before Shimmer joined the ranker the file vector was worth .041 file NDCG on t3-dev. With it they overlap, and the held-out halves do not confirm that the second, larger model pays.
I did not change the recipe after seeing this. **Port order: Shimmer first, the file vector last and behind its own check on fresh queries.** Leaving it out also removes tokenisation from indexing.

### 3. Chunk inside a file

On the chosen chunks, file order fixed (span NDCG, t3-dev): BM25F alone .7224; + definition of a wanted name **.7259**; + values too .7223; + best definition name .7243; + coverage .7223;
+ MaxSim .7269; + phrase .7257. On semble's chunks MaxSim gave +.014 here; symbol-aware chunks remove that gain. Chunks per file: the penalty 3 n is the compromise (n = 2: span +.004, semble -.005; 10: span -.024, semble +.003).
The right file with the wrong chunk now costs .073 NDCG on t3-dev (007: .15).

### 4. Scope and chunker

Same 10-feature ranker, refitted:

| | J | semble dev | t3-dev file / span | lines top 5 | r100L |
| --- | ---: | ---: | ---: | ---: | ---: |
| **all text files, 012's chunks** | **.8105** | .8614 | .7934 / .7259 | 55 | .779 |
| without json and unknown files | .8054 | .8609 | .7832 / .7164 | 55 | .776 |
| code only | .7456 | .8683 | .6551 / .5906 | 61 | .604 |
| all, semble's chunks | .8037 | .8631 | .7855 / .7030 | 77 | .731 |
| all, 012 with MAX 500 | .8030 | .8599 | .7886 / .7034 | 42 | .771 |
| all, 012 with MAX 1000 | .8069 | .8652 | .7816 / .7156 | 66 | .760 |

Documents cost .007 [-.001, +.017] on semble's code-only labels and gain .138 on t3code. 012's chunker mainly saves lines (-29%); its span gain over semble's chunks, +.023 [-.014, +.062], is not proven here.
Header weight 0, .5, 1: span .6966, .7086, .7115. Other BM25F constants: 38 single changes, none above +.002 J, so 008's stay.

### 5. Queries in the user's own words (`nl-code`)

| | nl-code file / span, t3-dev (19 queries) | all |
| --- | --- | --- |
| BM25F | .400 / .241 | |
| pseudo-relevance feedback, 5 settings | .370 to .395 / .214 to .237 | worse on both sets |
| neighbours of query words from blink's table | .380 to .418 / .232 to .258 | about equal; worse at the higher weight |
| flatter idf | .370 to .407 / .240 to .276 | semble +.007 to +.012, t3code -.007 to -.022 |

Nothing cheap helps the generator. The recipe reaches .439 / .307 on all 40 queries (semble all: .218 / .150), from the two models, the better chunks and the ranker. 18 of the 40 still have no target file in the top 10.

### 6. Ablation

Tuning halves, each row refitted ([all rows](results/ablation-dev.txt), [held out](results/parts.txt)):

| without | Δ semble dev | Δ t3 file | Δ t3 span | saves |
| --- | --- | --- | --- | --- |
| bm (the others stay) | -.009 [-.017, -.002] | -.008 [-.030, +.015] | -.014 [-.034, +.006] | nothing |
| dens | -.011 [-.020, -.003] | -.005 [-.015, +.001] | -.004 [-.014, +.002] | a second pass over the postings |
| shimmer | -.007 [-.020, +.004] | -.026 [-.052, -.003] | -.025 [-.049, -.004] | 1.3 MB, up to 1.6 ms |
| file_vec | -.014 [-.028, -.001] | -.017 [-.043, +.007] | -.016 [-.038, +.006] | 17.6 MB, 256 B per file, index-time tokenisation |
| def_name | -.014 [-.025, -.005] | -.002 [-.012, +.006] | -.001 [-.011, +.007] | part of the definition index |
| def_name and the definition rule for chunks | -.015 [-.026, -.006] | -.002 [-.012, +.006] | -.006 [-.020, +.006] | the definition index, 244 B per file |
| lang | -.001 [-.003, +.001] | -.010 [-.026, +.001] | -.014 [-.029, -.002] | nothing |
| is_test | -.006 [-.014, +.001] | -.012 [-.024, -.002] | -.011 [-.022, -.003] | nothing |
| typo fallback | -.001 [-.002, +.001] | +.003 [+.000, +.010] | +.002 [+.000, +.006] | a dictionary pass for unknown words |
| the whole ranker | -.099 [-.126, -.072] | -.080 [-.135, -.030] | -.077 [-.128, -.032] | everything after step 8 |

**Smallest recipe within .005 of the best: the recipe itself.** It is the best of the 512 subsets, and the best subset of 6 loses .006. Only the typo fallback can go without a loss here: it stays because 008
measured +.09 on misspelled queries, which these sets hardly contain.

## Known weaknesses

t3code, all 240 queries, file / span NDCG@10 (half of them tuned on):

| class | semble all | recipe |
| --- | --- | --- |
| symbol | .890 / .848 | 1.000 / 1.000 |
| nl-ident | .954 / .862 | .995 / .950 |
| docs | .705 / .599 | .862 / .795 |
| config-error | .522 / .332 | .759 / .579 |
| cross-lang-misc | .595 / .504 | .759 / .626 |
| **nl-code** | .218 / .150 | **.439 / .307** |

semble's set, all 63 repos (3 per language, Python 9; [tables](results/report-all.txt)): semantic .860 against .853, but **symbol .929 against .956 and architecture .777 against .802**.

| language | semble default | recipe | | language | semble default | recipe |
| --- | ---: | ---: | --- | --- | ---: | ---: |
| go | .920 | **.823** | | haskell | .716 | .795 |
| rust | .856 | **.768** | | lua | .835 | .925 |
| php | .885 | **.808** | | cpp | .840 | .906 |
| java | .855 | **.805** | | kotlin | .823 | .844 |
| csharp | .845 | .810 | | c | .761 | .779 |

Read from the lists of 5 weak held-out repos (laravel, cobra, gson, serde, trpc), not measured:

1. An interface outranks its implementation: laravel's `Contracts/Events/Dispatcher.php` before `Events/Dispatcher.php`.
2. A narrow file named after the concept outranks the large central class (gson `Gson.java`, trpc `router.ts`).
3. Documents outrank code on cobra. The labels count code only, so part of this loss is the benchmark's.
4. Stems merge a class with its plural: `TypeAdapters.java` before `TypeAdapter.java` for the query `TypeAdapter`.

## Limits

- Not verified: any Rust timing; binary size; the node rules on the grammars of ast-grep that `ng` now uses (013). recipe.py parses with semble's grammars, so chunks and definitions can differ; trees with vendored code (`.repos/`) or repos indexed at their root with tests and docs (semble's roots are small source directories).
- t3code is one repository with one annotator. Its weight in the fit is half. `lang` came from reading t3-dev misses; held out it is worth .004 [-.001, +.011].
- Choices were made by many comparisons on the same halves: the tuning numbers are optimistic. The held-out halves had been opened before by 007, 008 and 010 for other recipes.
- After the final table I ran the held-out ablation and read the lists above. Nothing was changed because of them.
- A negative weight for long or central files, or a fit per repo size, was not tried: one large repository cannot validate it.

## Files

From `experiments/bench`, with `HF_HUB_OFFLINE=1` and `R="mise x -- uv run --with snowballstemmer python ../017-consolidation"`. Caches go to `_cache/017` (6.5 GB).

| command | what |
| --- | --- |
| `$R/recipe.py DIR "query"` | the recipe end to end |
| `$R/golden.py check` | golden.json against recipe.py; the Rust port compares with the same file |
| `flock ../_cache/heavy.lock $R/final.py run`, then `exact`, `freeze`, `dev`, `subsets`, `cost` | index all 64 trees (2 min), fit, ablate, count |
| `$R/final.py report test`, `parts`, `lists` | held-out tables; top 10 of all 1,491 queries in `_cache/017/recipe-top10.json` |
| `build.py`, `baseline.py`, `views.py` | the exploration cache: tokens, cuts, semble's scores, semble with all content, feature tables |
| `recall.py`, `candidates.py` | question 1 |
| `select_features.py`, `refine.py`, `vectors.py` | question 2 |
| `chunks.py` / `scope.py`, `compare.py`, `tune.py` / `prose.py` | questions 3 / 4 / 5 |
| `lab.py`, `fit.py` | shared: vectorised BM25F and features, metrics, training, bootstrap |

`lab.py` and `recipe.py` are separate implementations: on the 924 tuning queries they give the same candidate files and the same `bm`, `dens`, `shimmer`, `def_name` and `lang`.
The lists of `final.py` equal `Index.search` on all 301 queries of flask, gin, axios and t3code.
