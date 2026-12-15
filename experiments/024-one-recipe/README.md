# 024: one recipe for `ng search`

**Found on the tuning halves; `juju` and `otp` still have to confirm it.** Recipe 024 is recipe 017 with its seven weights untouched, plus `ex_func`, plus the five file properties of 020 behind
a new gate: the properties stay out when the words of the query have already found a place in the code.

Tuning halves only: 41 semble repositories (817 queries), 107 t3code queries. Every number is a held-out fold (whole repositories of semble, queries of t3code).
The held-out halves, `juju` and `otp` were not opened. Intervals: paired bootstrap, 10,000 draws, repositories resampled first, as in 017.

| NDCG@10 | semble set | success@1 | t3code file | success@1 | t3code span | success@1 | lines top 5 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| semble, default (code only) | .8661 | .770 | .5434 | .421 | .4523 | .374 | 79 |
| semble, all content | .8617 | .766 | .6473 | .458 | .5663 | .421 | 73 |
| recipe 017 | .8578 | .752 | .8226 | .748 | .7496 | .701 | 55 |
| recipe 020 | .8928 | .813 | .8200 | .748 | .7463 | .701 | 56 |
| **recipe 024** | **.8889** | **.811** | **.8260** | **.757** | **.7521** | **.710** | **55** |
| *024 − semble default* | **+.023 [+.003, +.044]** | +.041 [+.002, +.081] | +.283 [+.214, +.352] | | +.300 [+.231, +.371] | | −23 |
| *024 − 017* | +.031 [+.016, +.047] | +.059 [+.025, +.095] | **+.003 [+.000, +.010]** | +.009 | **+.003 [+.000, +.008]** | +.009 | 0 |
| *024 − 020* | −.004 [−.011, +.002] | −.001 | +.006 [−.004, +.020] | +.009 | +.006 [−.002, +.019] | +.009 | −1 |

| acceptance target | | |
| --- | --- | --- |
| semble set: +.02 or more over semble, interval above zero | +.023 [+.003, +.044] | met, with little room |
| t3code: not more than .003 below 017, file and span | +.003 / +.003 | met |
| symbol and config-error: not more than .01 below 017 | .000 / +.022 | met |

Read these three before you trust it:

1. **The t3code half hardly tests the gate.** It is open for 7 of the 107 queries, and the +.003 is the wider pool: without it 024 gives exactly what 017 gives. The evidence that the gate is safe on a large repository
   are 2,979 generated probes (below), not these 107 queries.
2. **About 80 gates and settings were compared**, so +.023 is optimistic, and its lower end is .003.
3. **Most of the gain on semble's set comes with the way its repositories are cut.** On the same repositories indexed from their root it shrinks from +.031 to +.007, and there every recipe is
   behind semble's default by about .05, because `ng` also shows documents ([below](#sembles-repositories-from-their-root)).

## The recipe as a diff against `src/search/recipe.rs`

Candidates, features, chunks and index data: as in `R020`. **No new index data.** [model.json](model.json), [recipe.py](recipe.py), [golden.json](golden.json).

| | 017 | 020 | **024** |
| --- | ---: | ---: | ---: |
| `files` (best files besides the 128 best chunks) | 0 | 64 | **64** |
| `bm`, `dens`, `shimmer`, `file_vec` | 1.24, 2.68, 3.43, 2.54 | 1.28, 3.57, 2.87, 2.99 | **as 017** |
| `def_name`, `lang`, `is_test` | 2.65, 2.12, −3.88 | 2.03, 2.44, −5.25 | **as 017** |
| `ex_func` (no gate) | | 2.02 | **1.86** |
| `gate *` `extra_frac` | | −.73 | **−.91** |
| `gate *` `depth_frac` | | −1.83 | **−1.89** |
| `gate *` `n_lines` | | 4.16 | **4.08** |
| `gate *` `path_vec` | | 1.37 | **1.59** |
| `gate *` `doc75` | | −3.96 | **−4.16** |

```
gate = 0                              if said >= 0.7
     = 0                              if the whole query is one symbol (SYMBOL of 017) and exactly one candidate file defines it
     = clamp((30 - S) / 15, 0, 1)     else; S = the idf sum of 020, unchanged
```

`said` = the share of the query that stands word for word in one of the 64 texts that Shimmer reads:

1. `q` = parts of all words of the query, in order, lowercased, not stemmed, stopwords kept: the part split of 017, before the stemmer. The same for the text of a chunk, without its header.
2. `w(i)` = idf of the stem of `q[i]`, 0 if nothing has it. So a mistyped word does not count. A part that occurs twice counts twice.
3. Part `i` is said by a text if `q[i-1] q[i]` or `q[i] q[i+1]` stand next to each other somewhere in it.
4. `said` = max over the 64 texts of `sum of w over the said parts / sum of w over all parts`. A query of one part has no pair, so `said` = 0.

`defines`: a `func` or `type` whose name equals a name of `W`, case-sensitive, the list that the chunk rule of 017 uses.

In Rust: `Ranker::shimmer` already has every text in hand and returns one more number; `Ranker::gate` takes it and the outlines of the candidates. Both are needed only when the idf part is above 0.
`R017`, `R020`, `named`, `chosen` and `NG_RECIPE` go.

## 1. Why 020 loses

**Not because of the size of the repository, and not in symbol queries as such. It loses when the query names a place, in any repository.**

On the t3code tuning half 020 does not lose on symbols at all (1.000 with both recipes). What it loses is in config-error (−.028 file), three quarters of it in two queries:

| query | 017 → 020 | what happens |
| --- | --- | --- |
| `linked_environments_off` | .54 → .38 | three small files have this text; longer files that only have more of the words come before them |
| `--log-ws-events` | .63 → .43 | `scripts/dev-runner.ts` (1,116 lines) passes `cli/config.ts` (662 lines), which declares the flag |

Two queries cannot choose a gate. So [probes.py](probes.py) draws queries whose answer is mechanical, on the t3code tree and on the 41 semble repositories: 250 and up to 12 per repository of
each kind. No fit sees them. Probes whose text occurs in a held-out t3code query are dropped by the script. Change of file NDCG@10 against 017, `*` = interval excludes zero:

| probe | answer | t3code: 017 | 020 | **024** | semble's repos: 017 | 020 | **024** |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| name defined once | the definition | .987 | +.002 | **+.007*** | .973 | −.013* | **+.002** |
| name defined in 2 to 5 files | all of them | .889 | +.007 | **+.024*** | .951 | −.038* | **−.018*** |
| message in quotes | its line | .872 | −.051* | **+.001** | .932 | −.047* | **−.002** |
| flag, setting, variable | its lines | .627 | −.070* | **.000** | .864 | −.036* | **−.003*** |
| name split into words | the definition | .934 | −.106* | **.000** | .950 | −.056* | **.000** |
| first sentence of a comment | the definition | .957 | −.011* | **−.001** | .942 | −.019* | **.000** |
| name + "function", "in <dir>" | the definition | .984 | +.003 | **+.006** | .961 | −.018* | **−.014*** |
| message with a typo | its line | .849 | −.064* | **−.006** | .916 | −.051* | **−.007*** |
| message with "Error:" and a value | its line | .844 | −.020* | **−.004** | .906 | −.028* | **−.018*** |
| message without one word | its line | .825 | −.066* | **−.009*** | .905 | −.047* | **−.001** |
| comment, every third word missing | the definition | .923 | −.069* | **−.013*** | .893 | −.048* | **−.013*** |
| **comment, every second word only** | the definition | .856 | −.110* | **−.103*** | .857 | −.055* | **−.052*** |

- **The same loss in semble's own repositories.** So the difference between the benchmarks is what their labels ask for. A probe or a t3code query asks for a place, and the place is in any file.
  semble's labels ask for the file that a topic is about, and that file is large and central.
- **Symbols.** semble's 135: 67% of the targets are named after the symbol, they are longer than 72% of the other candidates (median 644 lines), the idf sum is 2.8: `Application`, `Channel`,
  `SqlMapper`, words that half of the repository uses. t3code's 19: 16%, 31%, 152 lines, 14.5: `parseKnownHosts`, defined in one place.

| semble symbol | 017 → 020 | first with 017 | first with 020 |
| --- | --- | --- | --- |
| `SqlMapper` | .50 → 1 | `SqlMapper.DontMap.cs`, 11 lines, a partial class | `SqlMapper.cs`, 4,080 lines |
| `Application` | .63 → 1 | `HTTP/Application+HTTP.swift`, 10 lines | `Application.swift`, 359 lines |
| `Vitest` | .63 → 1 | `node/types/plugin.ts`, 21 lines | `node/core.ts`, 1,678 lines |
| `basic_format_args` | .63 → .50 | `args.h` | `args.h`; `format.h` moves up |

| t3code probe | 020 | label | first with 020 |
| --- | --- | --- | --- |
| `resolve id` | 1 → .33 | `scripts/preview-stream.ts` | `connection/resolver.ts`, 344 lines |
| `decode antigravity settings` | 1 → 0 | `provider/providerInstallation.ts` | `contracts/src/settings.ts`, 2,542 lines |
| `PEER_ACK` | 1 → .37 | a test fixture | `peer/PeerLinks.ts`, 879 lines |

**Which part does it** ([analysis.txt](results/analysis.txt)). Each property alone, on top of 017's features and `ex_func`, all weights refitted:

| | semble set | t3code config-error | probes on t3code: message, key, words |
| --- | ---: | ---: | --- |
| the wider pool and the refit | +.003 | +.010 | −.011, −.013, +.002 |
| + `ex_func` | +.004 | +.012 | −.008, −.008, −.003 |
| + `extra_frac` | +.013 | −.010 | −.032, −.034, −.033 |
| + `depth_frac` | +.004 | −.011 | −.010, −.017, −.012 |
| + `n_lines` | +.012 | −.014 | −.029, −.036, −.028 |
| + `path_vec` | +.011 | −.008 | −.024, −.029, −.024 |
| + `doc75` | +.005 | −.011 | −.018, −.028, −.003 |
| all, recipe 020 | +.035 | −.028 | −.051, −.070, −.106 |

No single feature is to blame: every file property helps semble and harms the probes. The pool and `ex_func` are harmless. The refit of 017's seven weights costs a little by itself, because it moves
weight from the text to properties. That is why 024 does not touch them.

By semble category 020 gains +.020 (symbol), +.033 (semantic), +.048 (architecture). `n_lines` gives most of architecture (−.031 without it), `path_vec` and `n_lines` most of semantic (−.011 each).

## 2. The gate

What the candidates say, and what 020 gains or loses there:

| share of the query that one text has word for word | under .2 | .2 to .4 | .4 to .6 | .6 to .7 | .7 to 1 | all of it | one word |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| semble, 020 − 017 | +.026 | +.047 | +.035 | +.048 | +.017 | +.009 | +.043 |
| the same, natural-language queries that stand in a text whole | | | | | | −.086 (5) | |
| t3code | +.006 | +.001 | −.003 | −.012 | .000 | −.018 | |

The gain is where the query does not stand in the code, the loss is where it does, also inside semble's set. Rows with 017's weights held ([gates.txt](results/gates.txt)):

| gate | semble set − semble | probes on t3code: message, typo, gap, words out of order | |
| --- | --- | --- | --- |
| idf sum alone, as in 020 | +.026 [+.005, +.047] | −.044, −.053, −.058, −.091 | |
| the whole query word for word | +.024 [+.004, +.046] | +.003, **−.060, −.056**, −.105 | one wrong letter and it opens |
| longest run, half of the query | +.021 [−.001, +.043] | +.001, +.002, +.001, −.104 | costs semble too much |
| `said` .5 / .6 | +.017 / +.021, both include zero | +.001, +.001, .000, −.10 | |
| `said` .7 / .8 / .9 | +.024 / +.024 / +.024 | +.002, −.006 to −.012, −.010, −.10 | flat |
| `said` without stopwords, or on stems | +.023 / +.022 | −.015, −.029, −.018, −.09 | worse on both |
| **`said` .7 or one definition = 024** | **+.023 [+.003, +.044]** | **+.001, −.006, −.009, −.103** | |
| 024, all weights refitted | +.022 [+.002, +.043] | −.014, −.024, −.019, −.123 | |
| 024, open if several files define the symbol | +.025 [+.005, +.046] | the same; probes "name in 2 to 5 files" +.015 | one more rule for .002 |
| 024 without the idf sum | +.014 [−.007, +.035] | t3code −.028 [−.052, −.006] | needed |
| 024, shut if BM25F leads by 1.4 / 1.2 | +.021 / +.016 | −.106 / −.089 out of order | no help |
| **024, shut if one chunk has all words, any order** | **+.016 [−.004, +.037]** | +.001, −.005, +.001, **−.002** | the safe variant, misses the target |
| the same over 1,000 files only | +.023 | the same | **rejected: a benchmark detector** |

- **"One definition"** is for names of one word (`Blueprint`), which have no pair. It costs .001 on semble's set and halves the loss on such names in semble's repositories (−.067 to −.034, 90 probes).
- The idf limits 15 and 30 stay. 20 to 30, 15 to 35 and 20 to 40 give semble −.003 to .000 against 024; from 10 they cost .004 or more.
- The last row would look like the best of all. Inside semble's set the gain on such queries does not shrink with the size of the repository (+.044 at 250 to 500 files, +.064 at 500 to 1,000),
  so a limit by size has no support. It would only tell t3code from semble.
- Dropping a feature from 024, semble set: `n_lines` −.015, `path_vec` −.007, `ex_func` −.004, `depth_frac` −.004, `doc75` −.004, `extra_frac` −.001. `extra_frac` is the one to drop first: it also
  has index data of its own.

## 3. Per class and category

Held-out folds, file / span:

| t3code | n | semble, all content | 017 | 020 | **024** |
| --- | ---: | --- | --- | --- | --- |
| symbol | 19 | .917 / .894 | 1.000 / 1.000 | 1.000 / 1.000 | **1.000 / 1.000** |
| config-error | 17 | .524 / .349 | .873 / .706 | .845 / .681 | **.895 / .722** |
| nl-ident | 16 | .977 / .899 | 1.000 / .970 | 1.000 / .970 | **1.000 / .970** |
| nl-code | 19 | .247 / .139 | .463 / .369 | .467 / .365 | **.463 / .369** |
| docs | 17 | .675 / .664 | .845 / .800 | .855 / .811 | **.845 / .800** |
| cross-lang-misc | 19 | .587 / .492 | .790 / .687 | .788 / .686 | **.790 / .687** |

| semble | n | semble default | 017 | 020 | **024** | 024 − 017 |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| symbol | 135 | **.954** | .925 | .945 | .934 | +.009 [−.005, +.024] |
| semantic | 466 | .859 | .865 | .898 | **.896** | +.032 [+.019, +.045] |
| architecture | 216 | .825 | .801 | .849 | **.844** | +.044 [+.022, +.066] |

semble stays ahead on its symbol queries, by .020. Behind it by language: Rust (.828 against .887), Go (.860, .910), JavaScript (.880, .886). All languages: [dev.txt](results/dev.txt).

## 4. Is it a benchmark detector?

The same labels, other queries and other trees, scored with the weights of the fold that has not seen the query. File NDCG@10, file / span for t3code. Intervals here resample queries only.

| change | queries | mean gate | semble | 017 | 020 | 024 | 024 − 017 | 024 − semble |
| --- | ---: | ---: | --- | --- | --- | --- | --- | --- |
| identifier | 116 | .00 | .807 | .776 | .792 | .777 | +.002 [−.004, +.011] | −.030 [−.065, +.005] |
| question | 36 | .37 | .755 / .659 | .907 / .810 | .914 / .816 | .905 / .809 | −.002 [−.006, +.000] | +.150 [+.072, +.241] |
| short | 107 | .12 | .533 / .442 | .689 / .606 | .695 / .606 | .688 / .602 | −.001 [−.012, +.010] | +.155 [+.105, +.207] |
| subtree | 96 | .09 | .769 / .649 | .893 / .817 | .889 / .812 | .893 / .817 | +.000 [+.000, +.000] | +.124 [+.077, +.175] |
| whole repository | 739 | .64 | .820 | .765 | .773 | .773 | +.007 [−.004, +.019] | −.048 [−.068, −.028] |

semble: default for its own repositories, all content for t3code.

- **Identifier**: semble's questions cut to the identifier in them (`StackSet`, `QueryMultiple`). The gate shuts on all of them, and 024 is 017. semble's labels still want the central file.
- **Question**: "where is X defined and what does it do", "which part of the code is responsible for X and how does it handle it". The gate opens to .37, and costs nothing that can be measured.
- **Short**: the 5 rarest words, as in 020.
- **Subtree**: 96 queries, each on the package that holds its targets, 1 to 2,239 files. The gate opens a little (.09 against .01: a word is less rare in a small tree) and no metric moves.
- **Whole repository**: the fairest picture of real use, and the worst result.

So the gate does not recognise the benchmark: it follows the query, on either corpus. **The five properties behind it are another matter.** Over 017 they bring +.031 at the
benchmark's roots, +.017 among the code files of whole repositories, and +.007 with all files.

### semble's repositories from their root

739 queries of the 37 repositories whose benchmark root is a subdirectory. File NDCG@10, mean over the queries:

| candidates | 017 | 020 | 024 | 024 − semble default (.820) | 024 − 017 |
| --- | ---: | ---: | ---: | --- | --- |
| **all files, as `ng search` works** | .765 | .773 | **.773** | **−.048 [−.068, −.028]** | +.007 [−.004, +.019] |
| code files only | .820 | .843 | .837 | +.016 [−.002, +.034] | +.017 [+.007, +.027] |
| code files without tests | .824 | .845 | .840 | +.020 [+.001, +.038] | +.016 [+.006, +.027] |
| files under the benchmark's root only | .858 | .878 | .874 | +.054 [+.036, +.072] | +.016 [+.008, +.024] |

- semble with all content, which searches what `ng` searches, has .745 (719 queries, without `zig`): 024 − semble +.023 [+.003, +.043], 017 − semble +.016 [−.004, +.035].
- **The loss to semble's default is documents.** It searches code only, and the labels name code only. With 024 the first file is a document for 108 of the 739 queries, with 017 for 112. A document can be
  a right answer to such a question, the labels cannot say so. No weight of this recipe changes that, and 020 had found that a prior for the kind of file does not help at the benchmark's roots.
- It is a question for the product, not for the gate: whether a question about code should show documents after code. It needs labels that judge documents, and whole repositories.

## Limits

- **Words of a place in another order are not safe.** A query made of every second word of a comment loses .10 on t3code, as with 020. The only gate that stops it costs semble .007 and with it the target.
  If `juju` or `otp` say no again, take that one: shut as well when one chunk has 90% of the idf of the query.
- **The goal "ahead of everyone on every set" is not reached by this change alone.** On t3code-like queries 024 is 017 plus `ex_func`. 017 is below zvec-grep on `otp` at span level (.444 against .451,
  at 65 against 399 lines), and nothing here aims at that.
- Probes have exact answers in the words of the code, drawn evenly over files. They show harm to queries about a place, not the share of such queries in real use.
- Not verified: anything in Rust, time and memory included. `said` reads the 64 texts a second time only if the port does not fold it into Shimmer.
- The weights 017 starts from were fitted on these same halves. In the folds they are refitted without the fold.

## Files

From `experiments/bench`, with `HF_HUB_OFFLINE=1` and `R="mise x -- uv run --with snowballstemmer python ../024-one-recipe"`. `*` = in `flock ../_cache/heavy.lock`. Caches: `_cache/024`
(0.3 GB); the tables and indexes of 020 must be there.

| command | what |
| --- | --- |
| `$R/recipe.py DIR "query"` | the recipe end to end |
| `$R/golden.py check` | golden.json: the gate with its reasons, features, order and top 10 of 19 queries on flask and express |
| `$R/final.py run` *, `freeze`, `dev`, `lists` | the tables of the tuning halves, the fit, [dev.txt](results/dev.txt), `_cache/024/recipe-top10.json` (924 lists, equal to `Index.search` on all 101 checked) |
| `$R/final.py change` *, `changed`; `$R/whole.py run` *, `whole.py` | section 4 |
| `$R/probes.py` *, `evidence.py tab` *, `evidence.py probe` * | the probes, and what the 64 texts say about every query |
| `$R/analysis.py`, `gates.py` | sections 1 and 2 |
| `kit.py` | shared: folds with 017's weights held, probe tables |
