# 020: closing the gap to semble on semble's benchmark

Recipe 017 only tied semble on semble's own set. Six more features, five of them switched off as the query says more, win there on the held-out half.
They cost about .01 on t3code. Held-out halves, **opened for the second time** (017 was the first), once, after `model.json` was frozen:

| held out: 22 semble repos (434 queries), 133 t3code queries | semble set NDCG@10 | success@1 | t3code file NDCG@10 | success@1 | t3code span NDCG@10 | success@1 | lines top 5 | r100L |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| semble 0.9.1, default (code only) | .8361 | .702 | .5130 | .429 | .4270 | .376 | 79 | .457 |
| semble 0.9.1, all content | .8288 | .689 | .6470 | .534 | .5354 | .459 | 75 | .590 |
| recipe 017 | .8282 | .694 | .7844 | .752 | .6772 | .669 | 58 | .710 |
| 020 without the 16 MB table (refit) | .8702 | .783 | .7802 | .744 | .6729 | .662 | 57 | .700 |
| **020** | **.8761** | **.788** | **.7719** | **.729** | **.6651** | **.639** | **58** | **.706** |
| *020 − semble default* | **+.040 [+.008, +.075]** | +.085 [+.016, +.161] | +.259 [+.197, +.320] | +.301 [+.211, +.383] | +.238 [+.170, +.305] | +.263 [+.180, +.346] | -21 [-25, -17] | +.249 [+.172, +.325] |
| *020 − semble all* | **+.047 [+.016, +.081]** | +.099 [+.029, +.174] | +.125 [+.083, +.166] | +.195 [+.113, +.278] | +.130 [+.078, +.184] | +.180 [+.105, +.256] | -17 [-21, -13] | +.116 [+.058, +.177] |
| *020 − 017* | +.048 [+.022, +.076] | +.093 [+.038, +.155] | **-.012 [-.027, +.001]** | -.023 [-.060, +.008] | **-.012 [-.027, +.001]** | **-.030 [-.060, -.008]** | 0 | -.004 [-.015, +.005] |

All 63 repos and all 240 t3code queries (more than half of them tuned on):

| | semble set | success@1 | t3code file | success@1 | t3code span | success@1 | lines top 5 | r100L |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| semble default | .8556 | .746 | .5266 | .425 | .4383 | .375 | 79 | .470 |
| semble all content | .8502 | .739 | .6471 | .500 | .5492 | .442 | 74 | .615 |
| recipe 017 | .8480 | .732 | .8024 | .750 | .7096 | .683 | 57 | .747 |
| 020 without the 16 MB table | .8691 | .774 | .7915 | .729 | .7003 | .662 | 57 | .735 |
| **020** | **.8877** | **.805** | **.7941** | **.738** | **.7016** | **.667** | **57** | **.742** |
| *020 − semble default* | +.032 [+.015, +.051] | +.059 [+.023, +.097] | +.267 [+.222, +.316] | +.312 [+.250, +.379] | +.263 [+.215, +.314] | +.292 [+.229, +.354] | -22 [-25, -19] | +.272 [+.216, +.329] |
| *020 − semble all* | +.037 [+.020, +.056] | +.066 [+.030, +.104] | +.147 [+.114, +.182] | +.237 [+.175, +.300] | +.152 [+.113, +.194] | +.225 [+.167, +.287] | -17 [-20, -14] | +.126 [+.083, +.171] |
| *020 − 017* | +.040 [+.026, +.054] | +.073 [+.044, +.105] | -.008 [-.017, -.000] | -.013 [-.033, +.004] | -.008 [-.017, +.000] | -.017 [-.033, -.004] | 0 | -.006 [-.013, +.001] |

1. **The goal is met on semble's benchmark**: the interval excludes zero on the held-out half and on all repos, although semble's constants were tuned on all of them.
2. **The t3code rule held on the tuning half, not on the held-out one.** Tuning: file -.003 [-.010, +.004]. Held out: -.012, beyond the -.005 that the task allows.
   The file interval on all 240 queries just excludes zero. 020 still leads semble with all content by .125 file / .130 span there.
3. **The gate is the weak point of the argument**, see [What separates the two benchmarks](#what-separates-the-two-benchmarks).
   `juju` and `otp` of [021](../021-heldout-sets/README.md) can settle it. I did not open them: they are for one final use.

Intervals: paired bootstrap, 10,000 draws, as in 017. Tuning numbers below are held-out folds on 41 semble repos (817 queries) and 107 t3code queries.

## The recipe as a diff against 017

[recipe.py](recipe.py) holds only what differs, [model.json](model.json) the weights, [golden.json](golden.json) every new value for 10 queries on flask and express.
Files, chunks, words, fields, postings, BM25F, Shimmer, the order of chunks in a file and the gap of 3 n are unchanged.

**1. Candidates.** Files of the 128 best chunks, **plus the 64 best files by their best chunk**. One long file could fill all 128 places (`ObjectMapper`).
Shimmer still reads the 64 best chunks.

**2. Gate.** `gate = clamp((30 - S) / 15, 0, 1)`, `S` = sum of 017's `idf` over the distinct stems of the query (the list `Q` of 017, after the typo fallback).
Open on all of a query worth up to 15 nats, shut from 30. Mean value: .87 on semble's queries, .21 on t3code's.

**3. Weights.** The 7 features of 017 are computed as before and get new weights.

| feature | 017 | 020 | value | index data it needs |
| --- | ---: | ---: | --- | --- |
| `bm` | 1.24 | 1.28 | | |
| `dens` | 2.68 | 3.57 | | |
| `shimmer` | 3.43 | 2.87 | | |
| `file_vec` | 2.54 | 2.99 | | |
| `def_name` | 2.65 | 2.03 | | |
| `lang` | 2.12 | 2.44 | | |
| `is_test` | -3.88 | -5.25 | | |
| **`ex_func`** | | 2.02 | 1 if the file defines a `func` whose name equals a wanted name `W`, case-sensitive | none: 017's definition index with its kinds |
| **`n_lines`** | | 4.16 | `gate * ln(1 + lines) / 8`, lines = newlines + 1 | **line count per file** |
| **`path_vec`** | | 1.37 | `gate *` cosine(query vector, vector of the path words), min-max scaled over the candidate files like `file_vec` | none: computed from the path at query time. Needs the 16 MB table |
| **`depth_frac`** | | -1.83 | `gate * (number of / in the path) / (mean over all files + 1)` | one mean per index |
| **`extra_frac`** | | -0.73 | `gate *` share of the file name that the query does not explain: `sum nidf(unexplained) / sum nidf(all)` over distinct stems | **file count per stem of file names** (1,952 stems on t3code) |
| **`doc75`** | | -3.96 | `gate * sum of g * u / (u + 4) / (1.45 * sum of g)`, `u = (sum of T over the chunks of f) / (.25 + .75 * len(f) / mean len)` | one mean per index; the sums of T are those of `dens` |

- File name words: stems of the name without its last extension. If it is `index`, `mod`, `main`, `lib`, `init`, `__init__`, `package` or `default`: the parent directory.
  A stem is explained if it is in `Q` or equals 2 or 3 neighbouring stems of the query joined (`web socket` explains `websocket`). If all stems of the name joined
  are in `Q` or equal such a run, the whole name is explained.
  `nidf(t) = ln(1 + (F - n + .5) / (n + .5))`, n = files whose name has t.
- Path words: last directory and the name without extension, split into parts, lowercased, not stemmed, joined with spaces. 4.6 tokens per path on t3code.
- `doc75` is negative: with `dens` next to it, it takes points from files that only repeat the words often. It is the feature to drop first (semble -.003 [-.007, +.001]).
- Not worth its index data alone: `extra_frac` (semble -.003 [-.009, +.003] without it, t3code +.001).

Without the 16 MB table (no `file_vec`, no `path_vec`) the refitted weights are `bm` 1.24, `dens` 6.17, `shimmer` 3.74, `def_name` 1.95, `lang` 3.0, `is_test` -5.73, `ex_func` 1.52,
`extra_frac` -1.5, `depth_frac` -1.8, `n_lines` 3.01, `doc75` -3.5. It beats semble default by +.034 [+.002, +.071] held out, and by +.013 [-.006, +.034] on all repos.
**The table is again not confirmed on the held-out halves**, as in 017: worth .026 [.013, .040] on the semble tuning half, but held out +.006 [-.009, +.022] on semble and
-.008 [-.024, +.005] on t3code. So 017's port order stands: the table last, and only if fresh queries confirm it.

Cost: the pool grows from a median of 58 to 64 files on t3code (p95 97). Time in Rust is not measured.

## 1. Where 017 loses to semble

Tuning half: 163 losses, 137 wins, 517 ties. First class that fits, judged on the best wrong file above the first target ([classify.py](classify.py); all 163 in [losses-dev.tsv](results/losses-dev.tsv)):

| class | queries | also true of | NDCG lost | no longer behind with 020 |
| --- | ---: | ---: | ---: | ---: |
| small file before the large central one | 44 | 78 | 13.6 | 17 |
| first file right, a second target too low | 36 | | 4.4 | 14 |
| the query explains the target's file name better | 35 | 42 | 12.7 | 26 |
| sibling with the same vocabulary | 15 | | 4.2 | 2 |
| document, config or data file first | 14 | 14 | 4.1 | 6 |
| the target defines the name asked for, the first file does not | 10 | 11 | 3.3 | 6 |
| right file, wrong lines | 5 | | 3.0 | 0 |
| deeper file first | 3 | 36 | 1.3 | 0 |
| test or example first | 1 | 1 | 0.2 | 1 |

No loss comes from a target that is not a candidate. 017 had already shown that the chunker is not the cause (semble's chunks: +.002).
So the gap was about **which file is the main one**, not about documents or recall.

## What separates the two benchmarks

The same 12 features fitted on each set alone ([gates.py](gates.py), [gates.txt](results/gates.txt)):

| | queries | file size | depth | unexplained name | document | size of `bm` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| semble | 817 | +3.6 | -2.6 | -1.1 | -2.1 | +1.2 |
| semble, 3 words or fewer | 175 | +3.8 | -1.2 | -1.1 | -1.4 | +0.2 |
| semble, 7 words or more | 148 | +3.6 | -3.2 | -1.3 | -3.1 | +1.4 |
| semble, repos over 250 files | 161 | +4.0 | -1.8 | -1.3 | -1.6 | +1.5 |
| t3code | 107 | -1.7 | +0.2 | +1.7 | +0.4 | +1.4 |

- semble's labels are large central files of small source directories. t3code's are places in files drawn at random, many of them small. One linear score cannot serve both:
  ungated, the features give semble +.025 and cost t3code -.036.
- **Inside semble's set the weights do not depend on the length of the query or the size of the repo.** So the gate is not something these data prove.
  Its reading: what the words say adds up, what the file is like does not, so the second matters less the more the query says. The data also fit a plainer reading: it tells the two benchmarks apart.
- To choose among gates I shortened the t3-dev queries to their 5 rarest words: brief questions on the large repository. Five ungated priors as above, changes against 017:

| gate | semble | t3code file | shortened t3code, file |
| --- | --- | --- | --- |
| none | +.011 [+.002, +.021] | -.020 [-.038, -.003] | -.003 [-.020, +.012] |
| at most 7 words | +.022 [+.009, +.035] | -.005 [-.015, +.001] | **-.028 [-.056, -.003]** |
| **idf sum, 15 to 30** | +.024 [+.010, +.037] | -.002 [-.008, +.002] | +.002 [-.006, +.012] |
| idf sum, 20 to 40 | +.025 [+.011, +.039] | -.005 [-.015, +.002] | -.012 [-.031, +.006] |

A gate on the number of words harms brief queries on a large repository; the idf sum does not, because rare words of a large repository count for more. In the final recipe the limits
15-25, 15-35 and 20-35 and the form `min(1, 15 / S)^2` give semble .889 to .893 and t3code within .001 of it.

## 2 to 4. Accepted and rejected

Steps, tuning halves, change against 017. l2 .1 instead of 1 (gated features are small, so the old penalty was too strong) and t3code at weight .6 instead of 1 in the fit:

| | semble | t3code file / span | Δ semble | Δ t3code file |
| --- | ---: | --- | --- | --- |
| 017 | .8578 | .8226 / .7496 | | |
| 017's features, new pool and fit | .8607 | .8259 / .7510 | +.003 [-.002, +.008] | +.003 [-.004, +.012] |
| + `ex_func` | .8616 | .8262 / .7513 | +.004 [-.002, +.010] | +.004 [-.003, +.012] |
| + `extra_frac` | .8712 | .8239 / .7480 | +.013 [+.003, +.024] | +.001 [-.004, +.006] |
| + `depth_frac` | .8737 | .8222 / .7466 | +.016 [+.003, +.029] | -.000 [-.006, +.004] |
| + `n_lines` | .8859 | .8208 / .7463 | +.028 [+.012, +.045] | -.002 [-.009, +.005] |
| + `path_vec` | .8901 | .8197 / .7452 | +.032 [+.017, +.049] | -.003 [-.010, +.003] |
| **+ `doc75` = 020** | **.8928** | **.8200 / .7463** | **+.035 [+.019, +.052]** | **-.003 [-.010, +.004]** |

Removing one feature after the other: [ablation-dev.txt](results/ablation-dev.txt). Largest: `n_lines` -.015, `file_vec` -.018, `def_name` -.008, `path_vec` -.008 on semble; `shimmer` -.032, `file_vec` -.017 on t3code.

Rejected, change against 020 (`G` = with the gate):

| change | semble | t3code file | why |
| --- | --- | --- | --- |
| **kind of file**: documents, config, data; plain, `G`, not for "I / we / should / why" questions, only for "how" questions, only if docs are named | -.001 to +.002 | -.007 to +.001 | see below |
| documents, `G` | +.002 [-.002, +.006] | +.001 [+.000, +.003] | shortened t3code -.013 [-.027, -.003] |
| changelog, licence, agent files | -.000 | +.003 [+.000, +.006] | 4 queries |
| generated files | -.000 | +.004 [+.000, +.012] | 1 query |
| example, compat, re-export, header files | ±.000 | +.000 to +.001 | nothing left to gain |
| exact type name; names that differ in case | +.000; -.000 | +.001; ±.000 | `def_name` and BM25F's exact term find them |
| file named after the symbol, also only if it defines it | ±.000 | +.001 | `extra_frac` covers it |
| definition coverage `d_cov` | -.001 | +.000 | |
| chunk coverage, file coverage | -.002 | +.001, -.001 | |
| three best chunks, BM25F or Shimmer | -.001, -.000 | +.001, -.002 | |
| ranks instead of scores, first chunk of the file, directory words | -.006 to +.000 | -.005 to +.001 | |
| `def_name`'s formula on the file name | -.003 | +.003 | |
| a gated twin of each of 017's features (a second table of weights) | +.001 | -.004 | more weights, no gain |
| at most 2 to 5 chunks per file; gap 4; gap 5 | ±.000; +.002; +.002 | ±.000; span -.007; span -.014 | 3 n stays |
| the 64 texts for Shimmer spread, at most 1 to 3 per file | -.003 to +.001 | -.003 to -.004 | |

**Documents are not the problem they seemed to be.** With every file that is not code removed from semble's candidates, 020 scores .8935 instead of .8928 on the tuning half.
.001 is all that a prior for the kind of file can gain there.

Symbol queries: .954 against semble's .956 on all repos (-.002 [-.025, +.022]), from .929. Held out .970 against .960.

## 5. Languages

Definitions are found (files without a function or type: Go 1%, Rust 4%, PHP 1%, Java 5%) and test files are not the cause (1 loss). The chunker was excluded in 017. What is left:

- **Rust**: documents inside the crate (axum `src/docs/*.md`, worth .018 here) and targets called `mod.rs` behind files with a narrower name.
- **Go**: documents (gin, chi, worth .013), and a second target too low.
- **Java, PHP**: siblings with the same vocabulary and second targets too low. 020 is level with semble on both.

| semble category | n | semble default | 017 | 020 | 020 − semble, all repos |
| --- | ---: | ---: | ---: | ---: | --- |
| symbol: held out / all | 69 / 204 | .960 / .956 | .937 / .929 | .970 / .954 | -.002 [-.025, +.022] |
| semantic | 237 / 703 | .841 / .853 | .848 / .860 | .890 / .896 | +.043 [+.028, +.059] |
| architecture | 128 / 344 | .763 / .802 | .733 / .777 | .803 / .832 | +.030 [+.006, +.053] |

All 63 repos, 3 per language, Python 9 (held-out half: [report-test.txt](results/report-test.txt)):

| language | semble | 017 | 020 | | language | semble | 017 | 020 |
| --- | ---: | ---: | ---: | --- | --- | ---: | ---: | ---: |
| **rust** | .856 | .768 | **.815** | | javascript | .898 | .879 | **.890** |
| **go** | .920 | .823 | **.895** | | kotlin | .823 | .844 | .868 |
| php | .885 | .808 | .890 | | lua | .835 | .925 | .936 |
| java | .855 | .805 | .856 | | python | .870 | .875 | .901 |
| csharp | .845 | .810 | .911 | | ruby | .911 | .891 | .923 |
| bash | .867 | .867 | .911 | | scala | .925 | .915 | .934 |
| c | .761 | .779 | .813 | | swift | .851 | .853 | .877 |
| cpp | .840 | .906 | .911 | | typescript | .738 | .721 | .796 |
| elixir | .924 | .895 | .926 | | zig | .910 | .898 | .945 |
| haskell | .716 | .795 | .843 | | | | | |

Still behind semble: Rust, Go, JavaScript.

t3code by class, all 240 queries, file / span (held-out half in the same file):

| class | semble all | 017 | 020 |
| --- | --- | --- | --- |
| **config-error** | .522 / .332 | .759 / .579 | **.723 / .541** |
| cross-lang-misc | .595 / .504 | .759 / .626 | .769 / .638 |
| docs | .705 / .599 | .862 / .795 | .856 / .789 |
| nl-code | .218 / .150 | .439 / .307 | .434 / .304 |
| nl-ident | .954 / .862 | .995 / .950 | .997 / .952 |
| **symbol** | .890 / .848 | 1.000 / 1.000 | **.986 / .986** |

Most of the loss on t3code is in the two classes with short queries, where the gate is open. Not changed after the fact.

## 6. Recall

Target files among the candidates: semble tuning half .990 with 017's pool, .995 with 020's; t3code .935 with both. A pool of 128 files reaches .999 and .944 and gains nothing (semble -.001 to +.000). Recall limits nothing here.

## Limits

- The held-out halves have now been used twice. The task named weak languages and categories that came from all 63 repos, held-out ones included, and the README of 017 lists five weak held-out repos.
- Several thousand variants (greedy search included) were compared on the tuning halves, so the tuning numbers are optimistic. The held-out gain over 017 on semble is larger than the one on the tuning half (+.048 against +.035), so it did not evaporate.
- The gate is confounded with the benchmark (above). Before it ships, run 017 and 020 once on `juju` and `otp`. If 020 loses there, keep 017's weights with `ex_func` and the new pool.
- Not verified: any Rust timing; `path_vec` costs up to 97 short texts through the tokenizer per query (7 ms for 91 paths through Python, which says little); ast-grep's grammars; indexes rooted elsewhere (`depth_frac` uses the mean depth, but semble's roots have no tests or docs).

## Files

From `experiments/bench`, with `HF_HUB_OFFLINE=1` and `R="mise x -- uv run --with snowballstemmer python ../020-semble-gap"`. Wrap the runs marked * in `flock ../_cache/heavy.lock`. Caches: `_cache/020` (1.1 GB).

| command | what |
| --- | --- |
| `$R/recipe.py DIR "query"` | the recipe end to end |
| `$R/golden.py check` | golden.json against recipe.py |
| `$R/build.py` * | 017's index of all 64 trees (2 min), with a lab version of the candidate step |
| `$R/final.py run dev` *, `freeze`, `dev`, `run test` *, `report test`, `report all`, `lists` | tables of the recipe, fit, ablation, the final tables, `_cache/020/recipe-top10.json` (1,491 queries; equal to `Index.search` on all 141 queries checked: flask, gin, axios, cobra, 60 of t3code) |
| `$R/features.py dev 0 0` *, `dev 64 0` * | every feature tried, for 017's pool and the new one |
| `$R/gates.py`, `select_features.py` | the comparisons above; greedy selection |
| `$R/classify.py`, `languages.py`, `cost.py` | sections 1, 5 and 6, counts |
| `common.py`, `fitlab.py`, `losses.py` | paths, gates and folds on top of 017's `fit.py`, semble's lists |
