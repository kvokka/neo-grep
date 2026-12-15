# 009-dense: is the dense branch worth it, which model, does static MaxSim pay, how much ceiling is left

2026-12-15. semble 0.9.1 cut into stages (`lab.py`), one stage swapped at a time, semble's own chunker, Shimmer index and
rerank stack. Splits: `bench/splits.json` (41 dev / 22 test repos). NDCG@10 = mean over repos.

## Verdict

1. **Do not store chunk vectors in the default index.** Dense adds +0.0059 [-0.0066, +0.0189] over sparse-only on the
   63 repos (dev +0.0121, test -0.0058: the sign flips) and -0.004 file / -0.008 span on t3code. No interval excludes 0.
2. **If a semantic signal is kept, take it from static token vectors, not chunk vectors:** MaxSim over blink's token
   table on the sparse top 200, as a 0.2-weight RRF list. It equals semble's hybrid on the 63 repos (0.8554 vs 0.8557),
   and on t3code it beats sparse-only with an interval above 0 at both levels: file +0.018 [+0.009, +0.028], span
   +0.011 [+0.005, +0.017]. Cost: 0.57 ms per query, 110 bytes per chunk, a 16 MB token table.
3. **Try plain IDF first.** The same list with exact tokens only (no vectors, no model) gets most of the t3code gain
   (+0.015 file, +0.009 span) but none on the 63 repos (+0.0003). Re-test MaxSim on top of 008's lexical branch: if that
   has IDF, MaxSim may have little left to add.
4. If chunk vectors are wanted later: blink-code-16M-int8, 256 sign bits + int8 rescoring of the top 512. No loss, 3x
   faster than the int8 scan. No other static model is better.
5. **Ceiling:** a perfect reorder of the top 32 gives 0.99, but that is not reachable. Jev, a strong judge, gains +0.018 at
   best on the top 20. Transformer rerankers under 25M parameters took 18-120x the 10 ms budget here.

**Resolution of this benchmark:** the 95% interval of a typical variant is +-0.01. Differences below that are not
evidence, in either direction. "Equal" here means "not distinguishable".

## Method

- `lab.py` reproduces semble at 0.8557 (committed run: 0.8556); 4 of 1251 queries differ, by the order of tied scores.
  All differences below are paired against this lab baseline.
- Interval: paired bootstrap, 10,000 draws; repos are resampled, then queries inside each drawn repo.
- Second set, not tuned on: t3code (005), product code without `.repos/`, 168,747 chunks, scored with `bench/t3.py`. The
  hybrid row reproduces 010's semble numbers (0.527 file / 0.438 span). Its interval resamples queries (one repo).
- Dev chose every setting. The grids are 100 (MaxSim) and 45 (controls) variants, so the best dev value is optimistic.

## 1. Does dense earn its place?

| under semble's rerank | dev | test | all | all vs hybrid |
| --- | ---: | ---: | ---: | --- |
| hybrid (semble) | 0.8661 | 0.8365 | 0.8557 | |
| sparse-only | 0.8539 | 0.8423 | 0.8498 | -0.0059 [-0.0189, +0.0066] |
| dense-only (path penalties kept on) | 0.8392 | 0.8082 | 0.8283 | -0.0274 [-0.0426, -0.0130] |
| no rerank: hybrid / sparse / dense | | | 0.720 / 0.731 / 0.651 | |

Without the rerank stack the hybrid is *worse* than sparse alone. semble's published 0.850 / 0.856 is confirmed. (Its
dense-only 0.816 is lower than ours because `alpha = 1` switches the path penalties off.)

Gain of hybrid over sparse-only, query mean, interval clustered by repo. Overlap = share of the query's content words
(identifiers split, 5-letter prefix counts) present in the best target file or its path.

| | n | sparse-only | hybrid | gain, all | gain, dev / test |
| --- | ---: | ---: | ---: | --- | --- |
| semantic | 703 | 0.848 | 0.854 | +0.006 [-0.007, +0.017] | +0.010 / -0.003 |
| architecture | 344 | 0.795 | 0.801 | +0.006 [-0.006, +0.019] | +0.023 / -0.022 |
| symbol | 204 | 0.950 | 0.956 | +0.006 [-0.005, +0.019] | +0.002 / +0.015 |
| overlap < 0.5 (non-symbol) | 44 | 0.650 | 0.705 | **+0.055 [+0.011, +0.100]** | +0.032 / +0.096 |
| overlap 0.5-0.75 | 221 | 0.801 | 0.820 | **+0.019 [+0.003, +0.037]** | +0.041 / -0.015 |
| overlap 0.75-1 | 353 | 0.819 | 0.819 | -0.001 [-0.018, +0.015] | +0.006 / -0.014 |
| overlap 1 | 429 | 0.874 | 0.873 | -0.001 [-0.012, +0.011] | +0.006 / -0.014 |

**Paraphrase hypothesis: supported on semble's set, not on t3code.** On semble's set the whole gain sits in the 25% of
queries that share few words with the target. But t3code's `nl-code` class (40 queries written to avoid the target's
words) goes the other way: file 0.306 -> 0.244 (-0.062 [-0.140, +0.025]), span 0.179 -> 0.152. Likely reason (inference,
not tested): semble's repos have a median of ~0.7 MB, t3code has 169k chunks, and a mean-pooled 256-d vector finds too
many vague neighbours there. t3code's `cross-lang-misc` is the one class where dense helps (+0.062 file).

A query-adaptive weight (more dense when the sparse top 10 covers little of the query's IDF mass) gave +0.001 at best.

## 2. Models, dimensions, quantisation

Dense slot only, semble's weights. "raw" = dense list alone, no rerank.

| model | table | dev | test | all | all vs blink-int8 | raw |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| **blink-code-16M-int8** 256d | 16 MB | 0.8661 | 0.8365 | 0.8557 | | 0.651 |
| blink-code-16M f32 | 64 MB | 0.8647 | 0.8386 | 0.8556 | -0.0002 [-0.0033, +0.0026] | 0.652 |
| potion-code-16M-v2 | 32 MB | 0.8677 | 0.8392 | 0.8577 | +0.0020 [-0.0077, +0.0119] | 0.652 |
| potion-code-16M v1 | 64 MB | 0.8604 | 0.8456 | 0.8552 | -0.0005 [-0.0113, +0.0102] | 0.647 |
| potion-base-32M 256d | 129 MB (512d) | 0.8513 | 0.8364 | 0.8461 | -0.0097 [-0.0220, +0.0022] | 0.598 |
| potion-base-8M | 30 MB | 0.8522 | 0.8316 | 0.8450 | -0.0107 [-0.0232, +0.0015] | 0.605 |
| bekko-static 1024d (205M params, over budget) | 410 MB | 0.8482 | 0.8299 | 0.8418 | -0.0139 [-0.0257, -0.0028] | 0.615 |
| bekko-static 256d | 52 MB int8 | 0.8430 | 0.8276 | 0.8376 | -0.0181 [-0.0311, -0.0060] | 0.609 |
| blink-8M | 31 MB | 0.8478 | 0.8260 | 0.8402 | -0.0155 [-0.0278, -0.0043] | 0.609 |
| static-retrieval-mrl-en-v1 1024d | 125 MB | 0.8478 | 0.8243 | 0.8396 | -0.0161 [-0.0283, -0.0044] | 0.577 |
| potion-retrieval-32M 256d | 129 MB (512d) | 0.8415 | 0.8280 | 0.8368 | -0.0189 [-0.0315, -0.0072] | 0.589 |

Only models trained on code stay level; every general-English model makes the hybrid worse than sparse-only (0.8498). On
t3code no model beats sparse-only either (blink -0.004, potion-v2 -0.009, blink-8M -0.016, bekko -0.013, file level).
potion-code-v2 encoded more than 10x slower here (its tokenizer misses the fast path of model2vec-rs).
Not tested: stable-static-embedding (gated architecture, English only).

Natural-language weight alpha (dev): 0.1 .8579, 0.2 .8631, 0.3 .8661, **0.4 .8663**, 0.5 .8661, 0.6 .8640, 0.7 .8631. Flat.

| blink vectors | bytes/chunk | dev | test | all | all vs f32 |
| --- | ---: | ---: | ---: | ---: | --- |
| f32 256d (semble) | 1024 | 0.8661 | 0.8365 | 0.8557 | |
| int8 256d | 256 | 0.8667 | 0.8374 | 0.8564 | +0.0007 [-0.0011, +0.0030] |
| **sign bits + int8 top 512** | 32 scanned + 256 | 0.8670 | 0.8383 | 0.8570 | +0.0012 [-0.0004, +0.0037] |
| sign bits + int8 top 256 / 128 / 50 | 32 + 256 | 0.8660 / .8659 / .8659 | 0.8355 / .8299 / .8306 | 0.8554 / .8533 / .8536 | -0.0004 / -0.0024 / -0.0021 |
| PCA 128d int8 | 128 | 0.8660 | 0.8381 | 0.8562 | +0.0005 [-0.0068, +0.0077] |
| first 128 / 64 dims, f32 | 512 / 256 | 0.8648 / .8615 | 0.8349 / .8367 | 0.8544 / .8528 | -0.0014 / -0.0029 |
| PCA 64d / 32d, f32 | 256 / 128 | 0.8592 / .8462 | 0.8344 / .8232 | 0.8506 / .8382 | -0.0052 / -0.0176 |

PCA (mean + top components) was fitted on chunk vectors of dev repos. Centring before taking sign bits changes nothing.

## 3. MaxSim over static token vectors

`score(chunk) = sum over distinct query tokens t of w_t * max over chunk tokens u of cos(E_t, E_u)`, E = blink int8 rows.

| where it goes (best setting on dev) | dev | test | all | all vs hybrid |
| --- | ---: | ---: | ---: | --- |
| MaxSim alone orders the fused top 64, idf*shimmer | 0.8574 | 0.8387 | 0.8509 | -0.0049 [-0.0185, +0.0088] |
| reorders the dense list, K=200, idf*shimmer | 0.8620 | 0.8358 | 0.8528 | -0.0029 [-0.0155, +0.0091] |
| **third RRF list**, weight 0.35, K=200, idf | 0.8703 | 0.8444 | 0.8613 | +0.0055 [-0.0049, +0.0166] |
| same, K=128 | 0.8702 | 0.8444 | 0.8612 | +0.0054 [-0.0042, +0.0155] |
| same, K=64 | 0.8685 | 0.8450 | 0.8603 | +0.0045 [-0.0034, +0.0126] |
| same, K=32 | 0.8667 | 0.8421 | 0.8581 | +0.0024 [-0.0043, +0.0092] |
| *control: exact tokens + IDF, no vectors*, K=128 | 0.8672 | 0.8456 | 0.8597 | +0.0040 [-0.0060, +0.0141] |
| **no chunk vectors: sparse top 200 reordered, weight 0.2** | 0.8628 | 0.8416 | 0.8554 | -0.0003 [-0.0136, +0.0131] |
| *control: the same with exact tokens + IDF* | 0.8553 | 0.8405 | 0.8502 | -0.0056 [-0.0196, +0.0083] |

- It must be one vote among others. As the only order it loses, and loses more as K grows (K=200: 0.8362 with idf).
- Query-token weight, third list, K=128, dev: idf .8702, norm .8682, idf*shimmer .8677, uniform .8673, shimmer .8667. IDF is
  the best and needs no model; the spread is inside the noise.
- Most of the third-list gain is IDF on exact tokens, which Shimmer lacks: the control without vectors has +0.0040 of the
  +0.0054. Without a dense list the soft matches matter more (+0.0056 vs +0.0003 over sparse-only).

t3code, NDCG@10, difference to sparse-only (full table with classes: `results/t3code.md`):

| variant | file | span |
| --- | --- | --- |
| sparse-only | 0.531 | 0.447 |
| hybrid (semble) | 0.527 (-0.004 [-0.025, +0.017]) | 0.438 (-0.008 [-0.030, +0.014]) |
| hybrid + MaxSim third list, K=128 | 0.551 (+0.021 [+0.001, +0.042]) | 0.457 (+0.011 [-0.011, +0.032]) |
| hybrid + exact IDF third list, K=128 | 0.547 (+0.016 [-0.004, +0.036]) | 0.454 (+0.008 [-0.014, +0.028]) |
| **sparse + MaxSim, no chunk vectors, K=200** | 0.549 (**+0.018 [+0.009, +0.028]**) | 0.457 (**+0.011 [+0.005, +0.017]**) |
| sparse + exact IDF, no chunk vectors, K=200 | 0.546 (+0.015 [+0.005, +0.025]) | 0.456 (+0.009 [+0.003, +0.016]) |

The vector-free variant also gains on `nl-code` (file +0.049 [+0.020, +0.085]), where the dense list loses. Its weak spot:
on semble's 44 lowest-overlap queries it gains only +0.006 against +0.055 for dense, because it cannot find a chunk that
the sparse list missed.

## Cost on this machine

Rust micro-benchmark (`latency/`, safe auto-vectorised code, no `target-cpu=native` needed: no gain from it), best p50 of 4 runs
under load from other agents (`results/latency.txt`). 380,022 chunks = all of t3code with `.repos/`.

| stage | 26k chunks | 380k chunks | storage |
| --- | ---: | ---: | --- |
| int8 256d scan, top 50, 1 thread | 0.29 ms | 4.4 ms | 256 B/chunk = 97 MB, all read per query |
| sign bits + int8 top 512, 1 thread | 0.12 ms | 1.4 ms | 12 MB read per query + 512 rows of the 97 MB file |
| MaxSim, K=32 / 64 / 128 / 200, 1 thread | 0.12 / 0.22 / 0.39 / 0.57 ms | same (depends on K only) | 110 B/chunk = 42 MB, K lists read |
| token table (needed by both) | | | 16 MB + tokenizer |

- 9 threads gave 1.6 ms (int8) and 0.54 ms (bits) on 380k chunks in one run, and were slower than 1 thread in the others: the cores were busy.
- Index time, blink-int8: 13.8 ms per 1000 chunks on 1 thread, 4.2 ms with 9 threads. 380k chunks: ~5.2 s / ~1.6 s (computed).
  Query encoding: 3 us.
- MaxSim token ids are **stored** in the numbers above: sorted distinct u16 ids, 55 per chunk (165 tokens before
  dedup), uncompressed. **Re-tokenising** instead costs at most 13.8 us per chunk, so about +2.8 ms for K=200 (computed) plus
  reading the 200 chunks, and needs no storage. Store them.
- File-read time is not in the table. 006 measured 8.6 ms for 64 MB, so a full int8 read is ~13 ms per CLI call; this, not the
  scan, is the reason to prefer sign bits or MaxSim in a process without a daemon.

## 4. Ceilings

| oracle: perfect order of | dev | test | all |
| --- | ---: | ---: | ---: |
| fused RRF top 32 (both lists 200 deep) | 0.9678 | 0.9563 | 0.9638 |
| fused RRF top 128 | 0.9927 | 0.9902 | 0.9918 |
| top 10 after the rerank stack | 0.9778 | 0.9729 | 0.9761 |
| top 32 after the rerank stack | 0.9936 | 0.9893 | 0.9921 |
| top 128 after the rerank stack | 0.9967 | 0.9965 | 0.9967 |

Recall is not the problem: the right file is almost always in semble's top 10 already. Deeper candidate lists (200 instead of 50) change
nothing (0.8571, +0.0014 [-0.0086, +0.0122]).

Real rerankers on dev samples. Query mean; difference to semble on the same queries. "Alone" = the model orders semble's
top K. "Blend" = the best of six ways to mix it with semble (chosen on the same sample, so optimistic).

| reranker | queries x K | semble | alone | best blend | latency per query |
| --- | --- | ---: | --- | --- | --- |
| TinyBERT-L2 int8 (4.4M) | 300 x 32 | 0.8732 | -0.124 [-0.152, -0.096] | +0.0107 [+0.0017, +0.0216] | 178 ms |
| ettin-reranker-17m int8 | 300 x 32 | 0.8732 | -0.105 [-0.135, -0.076] | +0.0042 [-0.0094, +0.0179] | 1207 ms |
| LateOn-Code-edge int8 (16.8M, late interaction, chunks encoded per query) | 300 x 32 | 0.8732 | -0.147 [-0.182, -0.113] | +0.0068 [-0.0038, +0.0183] | 1078 ms |
| Jev 1.14.0 (network, offline use only) | 150 x 20 | 0.8874 | +0.001 [-0.040, +0.043] | +0.0175 [+0.0018, +0.0348] | 330 ms per pair |

- Transformer latency: ONNX Runtime, int8, 4 threads, batches of 8, max 512 tokens, p50 on a busy machine. An idle machine
  would be faster, but not by the 18-120x needed for 10 ms. None is a candidate.
- The best blend puts the model into RRF *before* the rerank stack; after the stack every transformer hurts. These small
  models know relevance of text, not that a test or a re-export is the wrong answer.
- Jev: 3000 calls, 1.70M input tokens, $0.07, 91 s. Only text of the public benchmark repos was sent.
- **Reading of the ceiling (inference):** the oracle leaves +0.10 to +0.14, a strong judge collects at most +0.018 of it. Most of the
  rest looks like label choice (one file marked, several would do), so expect about +0.02 from any reranker on this set. Cheap ranking
  features have the same room as a model, at no cost.

## Recipe for the Rust port

**A. Recommended: sparse + static MaxSim, no chunk vectors.**

Index, per chunk: tokenise the chunk text (no path) with blink's WordPiece (BertNormalizer: lowercase, strip accents; split on
whitespace and punctuation; `tokenizer.json` of `minishlab/blink-code-16M-int8`); store the sorted distinct ids as u16 plus an offset.
Per index: `df: [u32; 62500]` (chunks containing the id) and N (chunks). Ship the table `E: i8[62500][256]` and
`inv_norm: f32[62500]` (1 / L2 norm of each row).

Query:

1. `Q` = distinct blink ids of the query. `w_t = ln(1 + (N - df_t + 0.5) / (df_t + 0.5))`.
2. `C` = sparse top 200 (semble's list, deeper). Read the id lists of `C`.
3. `s(c) = sum_t w_t * max_u dot(E_t, E_u) * inv_norm_t * inv_norm_u`; a chunk without tokens scores 0. Compute each distinct `u`
   once per query (memo by id, see `latency/src/main.rs`).
4. Sort `C` by `s` descending, ties by sparse rank; keep 50.
5. `fused(c) = 0.2 / (60 + rank_maxsim) + 0.8 / (60 + rank_sparse)`, ranks from 1, both lists cut at 50, a missing list adds 0.
   The same weights for symbol queries.
6. semble's rerank stack, unchanged. Its path penalties stay on.

Exact-token variant (no table): replace the max in step 3 by 1 if the chunk has `t`, else 0.

**B. If chunk vectors are added.** `v` = mean of the `E` rows of all chunk tokens (duplicates count, `[UNK]` dropped), L2-normalised.
Store `bits = v > 0` (32 bytes) and `v8 = round(v * 127 / max|v|)` (256 bytes) with its inverse norm. Query: same encoding; Hamming over all
bits, keep 512, reorder by `dot(v8, q8) * inv_norm`, keep 50. RRF weight 0.3 for symbol queries, 0.4 for others (0.5 is equal).
To combine with A: `0.65 * fused_hybrid + 0.35 / (60 + rank_maxsim)`, all ranks of MaxSim over the fused top 128.

## Files

`lab.py` stages, splits, bootstrap. `models.py` encodes. `ablation.py` section 1. `variants.py` section 2. `maxsim.py` section 3.
`t3dense.py` t3code. `ceiling.py`, `cross.py`, `jev.py` section 4. `cost.py`, `dump.py`, `latency/` cost. `buckets.py`, `versus.py`
compare saved runs. `results/`: every row with dev, test, all and intervals. Run from `experiments/bench`:

```bash
R="mise x -- uv run ../009-dense"
$R/lab.py build; $R/models.py all; $R/lab.py selftest; $R/ablation.py
for x in models alpha quant; do $R/variants.py $x; done
$R/maxsim.py tokens; $R/maxsim.py grid; $R/maxsim.py controls
$R/ceiling.py oracle; $R/ceiling.py pools; $R/jev.py; $R/ceiling.py score      # cross.py: see its header
flock ../_cache/heavy.lock $R/t3dense.py build; $R/t3dense.py run
$R/dump.py; cargo run --release --manifest-path ../009-dense/latency/Cargo.toml -- ../_cache/009/raw
```
