# 008 — the lexical candidate generator

**Result.** A code-aware BM25F with no model beats Shimmer, semble's learned sparse model, as a candidate generator on
both query sets we have, with 2.6x fewer postings per chunk. NDCG@10, recipe vs Shimmer:

| set | raw | raw, 1 chunk per file | under semble's fusion + rerank | same, without the dense model |
| --- | --- | --- | --- | --- |
| semble dev, 41 repos | **.793** vs .734 | .823 vs .766 | **.881** vs .867 | .867 vs .856 |
| semble test, 22 repos | **.754** vs .731 | .792 vs .771 | **.856** vs .838 | .859 vs .841 |
| semble all, 63 repos | **.780** vs .733 | .812 vs .768 | **.872** vs .857 | .864 vs .851 |
| semble all, difference [95%] | +.047 [+.027, +.067] | | +.015 [+.006, +.025] | +.013 [+.000, +.026] |
| semble test, difference [95%] | +.023 [-.013, +.059] | | +.019 [+.001, +.036] | +.019 [-.005, +.041] |

| t3code (005, no `.repos/`, code + docs + config) | file raw | span raw |
| --- | --- | --- |
| t3-dev, 107 queries | **.733** vs .669 | **.616** vs .530 |
| t3-test, 133 queries | **.711** vs .674 | **.607** vs .578 |
| t3-test, difference [95%] | +.037 [-.010, +.086] | +.029 [-.022, +.080] |

Three warnings before you use the numbers:

1. **The benchmark of semble alone selects the wrong recipe.** The first recipe, tuned on semble dev only, is much
   better there (test raw .791, reranked .867) and *loses* to Shimmer on t3code (file .635 vs .672). Its gain came from
   a path weight of 1 and from file context. They pay when the answer is a whole file of a small repo. The final
   recipe gives up .023 raw / .007 reranked on semble's set and gains .086 file / .077 span on t3code.
2. On the held-out halves alone, only the reranked gain on semble test excludes zero. The raw gains on semble test and
   t3-test are positive, not proven.
3. **Shimmer is still better on documentation**: file NDCG .86 vs .69 on the 40 `docs` queries. The recipe wins on
   names: `symbol` .99 vs .78, `nl-ident` .98 vs .78.

Splits used honestly: semble test was looked at for three versions (first recipe, its simplification, final recipe).
Every choice was made on dev. The t3code queries were split by `sha256(id)` only after the first recipe had failed on
all 240, so t3-test is held out for the constants, not for the finding that led to them.

## 1. The recipe

Constants in [recipe.py](recipe.py), reference code `Repo.bm25f` and `query_terms` in [lab.py](lab.py), test vectors in
[golden.json](golden.json) (tokenizer output, query weights, top 5 on flask).

**Tokens.** Words are `\w+` (Unicode, `_` included). Split each word with the regex
`[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+|[^\W\d_a-zA-Z]+` and lowercase the parts (`getHTTP2` -> get, http, 2).
Stem every ASCII part of 4+ letters with Snowball English (Porter2, snowballstemmer 3.2.1; compare the Rust stemmer with
golden.json). One word emits into one term space:

| kind | rule | `RetryDelays` | `getHTTPResponse` |
| --- | --- | --- | --- |
| part | each stemmed part | retri, delay | get, http, respons |
| pair | neighbouring parts joined without separator | retridelay | gethttp, httprespons |
| whole | all parts joined, if 3 or more | | gethttprespons |
| exact | `=` + all parts joined; only in the name and stem fields | =retridelay | =gethttprespons |

So `retry_delay`, `retryDelay`, `RetryDelays` and the query `retry delay` meet in one term, and `web socket` finds
`WebSocket` and `websocket`.

**Fields.** Every token of a chunk has exactly one class. Length `len_f` counts parts only.

| field f | what | w | b | avg (fixed, in parts) |
| --- | --- | ---: | ---: | ---: |
| name | identifier of a definition (tree-sitter `name` field or end of the `declarator` chain; rules in prep.py); Markdown headings | 6 | 0.75 | 3 |
| comment | comments and docstrings (Python, Elixir `@doc`) | 1.5 | 0.5 | 23 |
| code | everything else, strings and prose included | 1 | 0.5 | 54 |
| stem | file name without its last extension (per file) | 2 | 1 | 1.6 |
| dirs | last 3 directories (per file) | 1 | 0 | 1 |

**Weights.** `tf_f` = count of the term in field f.

```
n_f    = w_f / (1 - b_f + b_f * len_f / avg_f)
T(c,t) = sum of n_f * tf_f over name, comment, code          # one posting
         stored as u8 = clamp(round((log2 T + 4) * 8), 0, 255)
P(f,t) = n_stem * tf_stem + n_dirs * tf_dirs                 # one posting per file, not per chunk
idf(t) = ln(1 + (N - df + 0.5) / (df + 0.5))                 # N = chunks; df = chunks that have t in the text or the path
score(c,q) = sum over query terms of
             sqrt(x_t) * idf(t) * ( 1.45 * T / (T + 0.45) + 0.4 * 9 * P / (P + 8) )
```

Fixed `avg_f` is deliberate: a posting depends on its own chunk only, so an edit never rewrites other postings.

**Query.** Drop stopwords (`STOP` in lab.py, 59 words) unless nothing else is left. Every other word adds x = 1 for each
part, pair and whole, and x = 0.0625 for its exact form. Two neighbouring words (at most one character between them,
stopwords included) add x = 0.0625 for `last part of the first + first part of the second`. Repeats add up before the square root,
so exact and neighbour terms act with a quarter of the weight.

**Typo fallback.** Only for a part (letters only, 4+) that no document has: take the one dictionary term with the same
first letter and the smallest edit distance with transpositions (at most 1, or 2 from 8 letters; ties: the more frequent
term), with x = 1 - distance / length.

**Candidate cut.** Keep at most 3 chunks per file if the list is shown or cut by count: raw NDCG .780 -> .790, recall@10
.904 -> .926 (all 63). Do *not* do it in front of semble's own rerank, which adds up the chunks of a file: .872 -> .850.

## 2. Ablation

Raw NDCG@10 and NDCG@10 under semble's unchanged fusion + rerank; t3code is raw, file / span. "-" removes or changes
one thing, "+" adds one. Single steps under about .01 are noise.

| variant | semble dev raw / rerank | semble test raw / rerank | t3-dev | t3-test |
| --- | --- | --- | --- | --- |
| Shimmer (semble) | .734 / .867 | .731 / .838 | .669 / .530 | .674 / .578 |
| dense only (blink-code int8) | .666 / .839 | .621 / .808 | .435 / .307 | .459 / .362 |
| BM25 of semble before 22a6c4c | .693 / .864 | .674 / .839 | .630 / .506 | .633 / .530 |
| textbook BM25F: parts + Porter2 + joined | .723 / .875 | .656 / .838 | .505 / .373 | .526 / .436 |
| first recipe, tuned on semble dev only | .809 / .885 | .791 / .867 | .612 / .526 | .653 / .541 |
| **recipe** | **.793 / .881** | **.754 / .856** | **.733 / .616** | **.711 / .607** |
| - no stemming | .757 / .872 | .747 / .851 | .711 / .607 | .680 / .582 |
| - plural-only stemming | .770 / .875 | .756 / .845 | .723 / .613 | .698 / .605 |
| - no joined terms | .778 / .879 | .744 / .855 | .712 / .592 | .703 / .605 |
| - no neighbour words in the query | .786 / .880 | .755 / .856 | .728 / .609 | .710 / .605 |
| - no exact-name term | .770 / .878 | .734 / .855 | .711 / .600 | .695 / .592 |
| - no path | .713 / .861 | .683 / .836 | .716 / .603 | .666 / .573 |
| - path weight 1 | .780 / .873 | .768 / .867 | .645 / .547 | .662 / .573 |
| - path inside the chunk sum | .758 / .879 | .733 / .854 | .738 / .632 | .698 / .608 |
| - all chunk field weights 1 | .788 / .881 | .746 / .858 | .622 / .493 | .673 / .561 |
| - b 0 | .780 / .877 | .753 / .855 | .699 / .595 | .698 / .593 |
| - k1 1.2 | .794 / .876 | .756 / .849 | .695 / .586 | .687 / .581 |
| - no IDF | .796 / .874 | .769 / .847 | .687 / .571 | .713 / .605 |
| - real corpus averages | .794 / .876 | .755 / .858 | .668 / .567 | .679 / .588 |
| - no stopword list (+53% postings read) | .787 / .881 | .751 / .855 | .693 / .596 | .714 / .602 |
| + file context (same term elsewhere in the file, 0.25) | .794 / .883 | .751 / .855 | .733 / .620 | .718 / .612 |
| + Shimmer norms ^0.5 as learned IDF | .790 / .881 | .756 / .857 | .720 / .598 | .701 / .597 |
| + neighbours from the Shimmer table | .797 / .880 | .757 / .852 | .737 / .622 | .713 / .608 |
| + neighbours from blink-code-16M | .795 / .879 | .755 / .853 | .742 / .623 | .721 / .621 |
| + Shimmer by RRF, 0.7 / 0.3 | .790 / .880 | .768 / .849 | .704 / .587 | .718 / .612 |
| + Shimmer by sum of max-normalised scores, 0.7 / 0.3 | .798 / .881 | .769 / .855 | .729 / .621 | .733 / .629 |

Recall@128 on all 63 repos: recipe .994, Shimmer .993. On t3code: file .906 vs .916, span .831 vs .826.

What carries the result: path as a separate, weak, per-file term; a heavy name field plus the exact term; Porter2; joined
terms; early saturation (k1 .45). Fixed averages matter on t3code (+.05 file), not on small repos.

By query type, all 63 repos, raw: symbol .931 vs .808, semantic .785 vs .736, architecture .677 vs .681. Reranked: .964 /
.871 / .821 vs .956 / .855 / .803. Worse than Shimmer after the rerank by more than .01: Java (-.022), Elixir (-.018) and
PHP (-.013), 3 repos each; Java also loses .099 raw.

On semble's set the dense model adds .008 over the recipe + rerank (.864 -> .872). The recipe without any model
equals full semble: +.007 [-.005, +.019] on all 63.

## 3. Shimmer

**How it is built** ([blog](https://minish.ai/blog/2026-12-11-sparse-models/), `config.json` of the model): no training.
From a static embedding table, with `m` = median row norm: `code[t][t] = |e_t| / m`; for the 15 nearest tokens by cosine,
`code[t][u] = max(0, cos - 0.4) / 0.6 * |e_t| / m`. The norms act as an IDF learned in training. `lab.build_codes`
applied to blink-8M gives the released matrix exactly (76,292 values, largest difference 0.0).

**Code-specific Shimmer** (built here on CPU, `tables.py`; times under heavy load from other agents):

| table | non-zeros per token | build | postings/chunk | semble dev raw / rerank | test raw / rerank |
| --- | ---: | ---: | ---: | --- | --- |
| blink-8M = Shimmer | 2.5 | | 136 | .734 / .867 | .731 / .838 |
| blink-code-16M | 8.1 | 316 s | 457 | .731 / .860 | .718 / .838 |
| potion-code-16M-v2 | 15.0 | 168 s | 638 | .738 / .862 | .720 / .836 |

Not worth it. The code vocabularies hold whole identifiers (`getconfig`, `methoddelete`), so a token's neighbours are
mostly its own variants, which splitting and stemming already cover.

**Corpus IDF on Shimmer weights**: raw .733 -> .711, reranked .857 -> .860 (all 63): the norms already are an IDF.
**Camel split before WordPiece**: raw .733 -> .723 on semble, slightly up on t3-dev (.669 -> .682).

**What its vocabulary breaks** (`oov.py`, all 63 repos; share that falls into 2+ pieces, `_` counts as a piece):

| | Shimmer | blink-code-16M |
| --- | ---: | ---: |
| query words without stopwords | 19% | 8% |
| query identifiers (camel, snake, digits) | 96% | 76% |
| compound identifiers in chunks of relevant files | 98% | 84% |
| parts of identifiers after splitting | 8% | 2.5% |
| definition names as written | 67% | 59% |

`retry` -> `ret ##ry`, `WebSocket` -> `webs ##ock ##et`, `fmt` -> `fm ##t`. **This costs less than it looks.** One exact
term added for every broken query word (`sweep10.py`, best weight 0.5 of four) changes nothing: raw -.001 [-.011, +.007],
reranked +.001 [-.002, +.004] on all 63, t3-test file .674 -> .681; larger weights hurt. The pieces of a rare word
occur together mostly in that word, so they already find it.

**Old BM25 vs Shimmer inside semble**: reranked .855 vs .857 (-.002 [-.009, +.005]). The swap bought semble nothing
measurable after its rerank, only raw quality (+.046).

## 4. Typos and abbreviations (`typos.py`)

One seeded edit in the longest content word; raw NDCG@10, mean over the changed queries.

| | clean dev / test | typo dev / test |
| --- | --- | --- |
| Shimmer (falls back to pieces) | .732 / .733 | .639 / .657 |
| recipe, no fallback | .793 / .753 | .652 / .603 |
| + character trigrams, Dice >= .5, best 1 | .793 / .754 | .736 / .667 |
| **+ edit distance, best 1** | .793 / .751 | **.744 / .694** |
| + edit distance, best 3 | .793 / .751 | .733 / .681 |

It fires on 11% of the clean queries (words that the repo does not have) and moves the clean mean by +.001 / -.002. Cost: one
pass over dictionary terms with the same first letter, only when a word is unknown.

Abbreviations (`configuration` -> `cfg` in the query, 75 pairs): the fallback fires on a quarter of those queries, because the
short form usually exists in the repo. Special rules gain .003 dev / .011 test: not worth the code. Neighbours from
potion-code (`config` -> `cfg` .56) gain .020 / .011.

## 5. Index cost

All 63 repos, postings per chunk, postings read per query (mean over repos).

| generator | postings/chunk | read per query | estimated bytes/chunk |
| --- | ---: | ---: | --- |
| Shimmer | 136 | 3,413 | 1,088 in semble (i32 + f32); about 290 with the encoding below |
| old semble BM25 | 47 | 2,461 | 376 in semble (i32 + i32) |
| **recipe** | **53** | **1,669** | **193** = 62 document ids (varint gaps) + 53 weights (u8) + 77 dictionary + path postings |
| recipe + Shimmer | 189 | 5,082 | about 480 |
| recipe + potion-code neighbours, expanded in the index | 400 | 2,189 | 903; expand the query instead, with postings as in the recipe |

On t3code (172k chunks) a query reads 66k postings with the recipe and 183k with Shimmer. The dictionary is estimated
with plain strings + 6 bytes per term (4.8 distinct terms per chunk, mostly pairs); prefix compression would cut it. u8
weights cost nothing (`f32 weights` differs by at most .002). Nothing was timed in Rust.

## 6. What did not work

1. Tuning on semble's benchmark alone (see warning 1), above all: path weight 1, file context 0.5, k1 1.2, name weight 3.
2. Code-specific Shimmer tables, corpus IDF on Shimmer, camel split for Shimmer, exact terms for the words that Shimmer breaks.
3. Learned norms as a prior in BM25F, and a longer stopword list.
4. Neighbour expansion on top of stemming: at most +.01, for a 16M-row table in the binary or on disk.
5. RRF with Shimmer. The sum of normalised scores is the only fusion that helps (t3code all: file .721 -> .731, span .611
   -> .626, docs .69 -> .79), for 136 more postings per chunk (3.6x in total) and the 0.9 MB table. Reconsider it if documentation search matters.
6. Separate signature and string fields and enclosing scope names (tested with the first recipe), df over files: all within noise.
7. Real per-corpus field averages: worse on t3code, and they make the index non-incremental.

## 7. Open

1. Documentation queries: .69 vs .86 for Shimmer. Not understood. Without its neighbours Shimmer drops from .88 to .78 on
   the t3-dev half, where the recipe has .60: expansion explains only part of the gap.
2. `nl-code` on t3code stays at .37 (Shimmer .35): paraphrases without shared words are out of reach for lexical search.
3. 007's rerank was fitted on Shimmer candidates. Refit it on this generator, with its scores instead of ranks.

## 8. Files and commands

Run from `experiments/bench` with `HF_HUB_OFFLINE=1 OMP_NUM_THREADS=1 mise x -- uv run --with snowballstemmer python ../008-lexical/X`.

| script | what |
| --- | --- |
| `prep.py [repo\|t3code]` | cache of chunks, token classes, dense and Shimmer lists in `_cache/008`. t3code needs the export that 007-ranking/t3code.py describes |
| `lab.py` | engine, metrics, bootstrap; run it for the self-check. Reproduces semble: raw .7309, reranked .8558 from its own index (.7327 / .8569 in the matrix version used as the baseline above) |
| `recipe.py`, `golden.py` | constants; writes golden.json |
| `final.py` (`FULL=1`), `ablation.py semble\|t3` | the tables above; per-repo numbers in results.json |
| `tables.py`, `oov.py`, `typos.py dev\|test` | sections 3 and 4. Models go to `_cache/008/models/<name>/` |
| `tune.py`, `tune2.py 4` | coordinate ascent on semble dev; on semble dev + t3-dev |
| `sweep1-5.py`, `sweep8-10.py` | exploration on dev, in order |

Intervals: paired bootstrap, 10,000 draws, repos resampled with all their queries (t3code: queries resampled).
