# 052: the ceiling of neural models on `nl-code`

2026-12-25 and 26. `ng` at `a5ccddb`; `main` at `b0002b2` (with 051) answers all 707 open queries the same when no names are given. The [plan](#the-plan-committed-before-the-runs) was committed as `0d6073f` before the runs and its thresholds are unchanged. [What differs from it](#departures-from-the-plan) is listed.

**No code changes. `nl-code` is not hopeless, and a large model is not what it needs first.**

1. **The queries and labels are sound.** A blind judge called 39 of 40 targets a full answer, and 4 of 563 unlabelled results.
2. **The answer is lost in retrieval.** `ng` has the target file among its candidates for 29 of 119 queries. Ranking is the second loss: with every target put into the pool `ng` reaches .152 file NDCG@10, a reranker .507, a perfect order .922.
3. **Context alone does not help, a stronger model does.** The 17M model with context finds no more files than blink's static vectors. From 48M on it changes: the 149M model of the same family has the target file in the first 64 for 50% of the queries, the 17M one for 26%.
4. **`ng` with that 149M model gains +.084 [+.043, +.127] file and +.047 [+.012, +.084] span on `nl-code`**, about +.10 on `docs` and `cross-lang-misc`, and loses no class. This passes the accuracy part of the threshold and breaks the law: 4.7 hours and 4.5 GB for t3code against 2.7 seconds and 52 MB.
5. **596M as an embedding is hardly better than 48M.** Its strength is in reading question and code together: the reranker is the best order of all, at 17 seconds per query.
6. **The caller is the cheaper large model.** In [051](../051-agent-names/README.md) names guessed by the agent bring +.277 [+.215, +.341] file and +.238 span on the same 119 queries, three times the gain of the 149M model, for nothing in the index.

## Retrieval over whole trees

119 queries, share with a target of grade 2 among the first k. True ranks, 877,128 chunks ([retrieval.txt](results/retrieval.txt)). "Alone": file / span NDCG@10 of the signal without any other.

| | file @10 | @64 | @128 | @256 | chunk @10 | @64 | @128 | @256 | alone |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `ng`, final order | .185 | .244 | .244 | .244 | .134 | .168 | .168 | .185 | .141 / .113 |
| BM25F | .160 | .235 | .277 | .370 | .126 | .160 | .168 | .193 | .120 / .093 |
| static, mean | .109 | .319 | .395 | .496 | .050 | .143 | .193 | .235 | .069 / .038 |
| static, MaxSim | .160 | .193 | .269 | .370 | .101 | .151 | .168 | .218 | .116 / .088 |
| `edge` 17M, int8 | .134 | .277 | .303 | .395 | .067 | .126 | .176 | .218 | .106 / .061 |
| `edge` 17M, f32 | .151 | .261 | .353 | .479 | .084 | .176 | .218 | .286 | .115 / .062 |
| **`lateon` 149M** | **.303** | **.504** | **.647** | **.773** | **.210** | **.361** | **.437** | **.529** | **.212 / .158** |

`ng` ranks about 100 to 190 candidates, so its row stops growing.

| paired difference | file @64 | chunk @64 | NDCG alone, file / span |
| --- | --- | --- | --- |
| context: `edge` f32 − static MaxSim | +.067 [−.017, +.151] | +.025 [−.042, +.092] | −.001 [−.046, +.045] / −.026 [−.060, +.004] |
| context: `edge` f32 − static mean | −.059 [−.151, +.034] | +.034 [−.042, +.109] | +.047 [+.011, +.087] / +.023 [+.002, +.049] |
| **size, one family: `lateon` − `edge` f32** | **+.244 [+.151, +.336]** | **+.185 [+.101, +.277]** | **+.097 [+.050, +.148] / +.097 [+.056, +.142]** |

### The sample, and its bias

`denserepr` and `qwen` saw 17,231 chunks, with all targets among them. Their rank in the tree is an estimate:

| | file @10 | @64 | @256 | chunk @10 | @64 | @256 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `denserepr` 48M | .319 | .471 | .546 | .202 | .345 | .412 |
| `lateon` 149M | .387 | .504 | .639 | .311 | .437 | .571 |
| `qwen` 596M | .345 | .462 | .563 | .252 | .378 | .487 |
| *bias (estimate − truth)*: `lateon` | *+.084* | *.000* | *−.134* | *+.101* | *+.076* | *+.042* |
| *`edge` f32* | *+.034* | *+.008* | *−.109* | *+.017* | *+.017* | *+.008* |
| *static mean* | *.000* | *+.059* | *−.051* | *.000* | *+.067* | *+.059* |

**The estimate flatters a strong model by about .08 to .10 at 10 and misses .13 at 256**, because the hard neighbours were chosen by the other signals. At 64 files it was right for `lateon`. `static` and `edge` chose the pool, so their zeros at 10 are no evidence. `qwen` − `denserepr` at 64 is −.008 [−.101, +.084] file and +.034 [−.059, +.126] chunk.
On `otp`, which `denserepr` read whole (25 queries), it has the file in the first 64 for .52 (estimate .36), `lateon` for .60, static for .44.

**Control.** On 116 `nl-ident` queries at most 0.15% of 800 random chunks stand above the target, for every signal. The models are run correctly.

## Ranking of one pool

The 16 best chunks of `ng`, BM25F, static and `edge`: 54 chunks of 39 files. The target file is in it for 26% of the queries (38% count a file of grade 1 too), so .294 / .187 is the best an order can do. File / span NDCG@10, difference to the current `ng` over the whole tree, .141 / .113 ([ranking.txt](results/ranking.txt)):

| order | file / span | file | span | better / worse | right lines, of right files |
| --- | --- | --- | --- | --- | ---: |
| `ng` | .150 / .113 | +.008 [+.000, +.018] | +.000 [−.004, +.004] | 7 / 4 | .78 |
| `edge` | .107 / .062 | −.034 [−.076, +.005] | −.051 [−.089, −.015] | 14 / 20 | .64 |
| `denserepr` | .164 / .110 | +.022 [−.017, +.061] | −.003 [−.038, +.031] | 19 / 14 | .79 |
| `lateon` | .189 / .125 | +.047 [+.011, +.087] | +.012 [−.019, +.043] | 21 / 13 | .76 |
| `qwen` | .179 / .104 | +.037 [−.001, +.078] | −.009 [−.041, +.023] | 22 / 13 | .68 |
| **`reranker`** | **.213 / .144** | **+.071 [+.040, +.106]** | **+.031 [+.005, +.059]** | 29 / 5 | .74 |
| `ng` + `edge` | .155 / .120 | +.014 [−.002, +.030] | +.007 [−.006, +.022] | 15 / 8 | .82 |
| `ng` + `denserepr` | .182 / .136 | +.041 [+.019, +.064] | +.023 [+.004, +.046] | 24 / 6 | .79 |
| `ng` + `lateon` | .187 / .141 | +.046 [+.022, +.071] | +.028 [+.010, +.047] | 23 / 7 | .82 |
| `ng` + `qwen` | .186 / .129 | +.045 [+.019, +.073] | +.016 [−.005, +.040] | 22 / 8 | .74 |
| `ng` + `reranker` | .193 / .135 | +.051 [+.025, +.081] | +.022 [+.005, +.040] | 25 / 7 | .82 |
| *best possible* | *.294 / .187* | | | | |

**With the targets put into the pool** the ranking stands alone. `ng`, static and `edge` chose this pool, and the targets that are added are the ones they had missed, so their rows are unfairly low. The other four are comparable:

| | `ng` | `denserepr` 48M | `lateon` 149M | `qwen` 596M | **`reranker` 596M** | best possible |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| file / span | .152 / .115 | .299 / .246 | .377 / .308 | .356 / .288 | **.507 / .436** | .922 / .862 |
| right file in the first 10 | .31 | .58 | .69 | .70 | **.81** | 1 |

| paired | plain pool, file / span | targets put in, file / span |
| --- | --- | --- |
| `qwen` − `denserepr` | +.015 [−.015, +.047] / −.006 [−.035, +.023] | +.057 [+.009, +.105] / +.042 [−.007, +.093] |
| `reranker` − `denserepr` | +.049 [+.014, +.089] / +.034 [−.002, +.073] | +.208 [+.143, +.274] / +.190 [+.122, +.257] |
| `reranker` − `qwen` | +.034 [+.002, +.067] / +.040 [−.000, +.082] | +.151 [+.098, +.204] / +.148 [+.083, +.211] |
| `ng` + `reranker` − `ng` + `denserepr` | +.011 [−.013, +.034] / −.001 [−.023, +.017] | +.159 [+.104, +.212] / +.148 [+.092, +.203] |

**Lines are the smallest loss.** Once the right file is in the first 10, `ng` has the right lines for 78%, and no model does clearly better.

## All classes, with whole trees

`ng` + `lateon` on 707 queries: its 64 best files join the candidates, its score counts in the order, and the weight is chosen on the other four trees ([classes-lateon.txt](results/classes-lateon.txt)).

| class | n | `ng` now, file / span | file | span | better / worse |
| --- | ---: | --- | --- | --- | --- |
| all | 707 | .564 / .516 | **+.048 [+.033, +.063]** | **+.042 [+.027, +.058]** | 147 / 94 |
| `nl-code` | 119 | .141 / .113 | **+.084 [+.043, +.127]** | **+.047 [+.012, +.084]** | 34 / 10 |
| `docs` | 117 | .427 / .340 | **+.104 [+.044, +.164]** | **+.100 [+.041, +.160]** | 45 / 26 |
| `cross-lang-misc` | 119 | .286 / .260 | **+.095 [+.053, +.139]** | **+.100 [+.058, +.145]** | 34 / 12 |
| `config-error` | 117 | .612 / .535 | +.009 [−.015, +.034] | +.008 [−.019, +.036] | 21 / 16 |
| `nl-ident` | 116 | .940 / .885 | −.006 [−.015, +.004] | −.001 [−.029, +.028] | 13 / 30 |
| `symbol` | 119 | .986 / .969 | not touched | | |

If its files do not join and it only orders the candidates of `ng`: `nl-code` +.039 [+.015, +.066] / +.021 [−.004, +.048], all +.026 / +.027. The same with `edge` gives `nl-code` +.016 [−.002, +.035] / +.011 [−.005, +.028] in int8 and +.012 / .000 in f32 ([edge](results/classes-edge.txt), [f32](results/classes-edge-f32.txt)): below the threshold.

### Next to the competitors

Same queries, same run, without names ([tools.txt](results/tools.txt)). `ng` minus the best other mean:

| class | `ng` | semble | semble, all content | zvec-grep | zvec-grep, printed lines | file | span |
| --- | --- | --- | --- | --- | --- | --- | --- |
| all | **.564 / .516** | .415 / .331 | .472 / .377 | .481 / .423 | .481 / .381 | +.083 [+.065, +.102] | +.093 [+.073, +.114] |
| `nl-code` | .141 / .113 | .113 / .061 | .105 / .064 | .117 / .080 | .117 / .069 | +.025 [−.018, +.066] | +.033 [−.006, +.074] |

First call with the build of the five trees on the shared machine: `ng` 6 to 18 s, semble 5 to 38 s with 2.6 GB, zvec-grep 177 to 448 s. [049](../049-final-measurement-2/README.md) has their costs on a quiet machine.

`nl-code` is a tie, all other classes are won at both levels. `ng` + `lateon` would stand at .225 / .160 there.

## Queries and labels

40 random queries. Four judges, each a fresh agent that saw only the query and passages of the repository, graded 603 passages: the target and the unlabelled first three of `ng`, `edge`, `denserepr`, `lateon`, `qwen` and `reranker`, in random order ([judge.txt](results/judge.txt)).

- Target: 39 full answers, 1 partial, none rejected. No query was called too vague.
- Unlabelled results: 4 of 563 are full answers, 4 partial. 3 of 40 queries have such a result. The labels cost no system more than two hits.

So the wording is hard for a search and clear to a reader. The judge chose among about 15 passages, which is easier than finding one in 170,000. The labels were not changed.

## What is to blame

| | verdict | evidence |
| --- | --- | --- |
| queries and labels | **no** | 39 of 40 targets recognised blind, 0.7% false negatives |
| retrieval of `ng` | **yes, the largest loss** | 90 of 119 queries have no target file among its candidates |
| ranking of `ng` | **yes, the second** | .152 on a pool that has every target, `lateon` .377, `reranker` .507 |
| missing context | **not by itself** | `edge` is level with static vectors. `denserepr` is far above static, in the estimate and on the pool (+.096 [+.052, +.144] file), but it is also three times as large and trained on other data |
| size | **yes from 17M to 149M, little after it** | +.244 file @64 inside one family; as embeddings 596M and 48M are level |
| the lines | **hardly** | 78% right once the file is right |

**The answer to "is a large model needed".** By the rule of the plan (+.05 file NDCG@10 over the best small model, interval above 0): with the targets in the pool yes, for `reranker` clearly and for `qwen` just (+.057, and with trees drawn first the interval has 0). On the plain pool no: +.049 and +.015. The plan did not say which pool decides, so both stand here.
A large model that **reads** is the best ranker by far. A large **embedding** is not worth its size. And 051 shows that the large model can be the caller.

## Cost

t3code, 297,450 chunks, under the shared lock on 9 cores, 2026-12-26 ([cost.txt](results/cost.txt)). Other agents still used the machine during the rows of the models (load 9 to 19), so their wall times are too high; CPU time is safer. `ng` was measured on a quiet machine.

| | model | encoding t3code, wall / CPU | index | a question, wall / CPU | peak RSS |
| --- | ---: | --- | ---: | --- | ---: |
| **`ng`** (whole query) | in the 68 MB binary | **2.65 s / 20 s** | **52 MB** | **6.6 / 23 ms** | 30 MB, build 315 MB |
| `edge`, int8 | 17 MB | 15 min / 1.1 h | +1.8 GB | +2.9 ms, scan 1.0 s | 0.8 GB |
| `denserepr` | 193 MB | 2.1 h / 11.7 h | +114 MB | +22 ms, scan 6 ms | 2.1 GB |
| `lateon`, int8 | 150 MB | 4.7 h / 16.7 h | +4.5 GB | +30 ms, scan about 3 s | 1.3 GB |
| `qwen`, Q8 | 639 MB | 57 h / 108 h (from 100 chunks) | +305 MB | +150 ms / 800 ms, scan about 16 ms | 2.0 GB |
| `reranker`, Q8 | 639 MB | none | none | 281 ms per chunk, **17 s** for 60 | 2.0 GB |

Vectors with one byte per number and no index structure, scanned with numpy. The scans of `lateon` and `qwen` are scaled from the measured ones by the number of values. A product would compress and index them. That changes the size of the vectors and the scan, not the hours of encoding. `edge`, the cheapest, encodes 340 times slower than `ng` builds.

## For the owner to decide

The law says to reject a larger, slower model even if it is more accurate, so nothing was built. The gain exists and this is its price:

- **A. Keep the law, use names from the caller (051). Recommended.** Three times the gain on `nl-code`, no cost in index or time. What models add on top of the names is not measured.
- **B. An optional index with a 48M to 149M model**, built in the background. It is the only thing so far that lifts `docs` and `cross-lang-misc` as well. It needs a runtime for transformers in the binary, hours per large tree and a change of the law. Before that: measure it on top of names, and `denserepr` on whole trees, since it is a third of the size and its vectors are 40 times smaller.
- **C. An optional reranker.** The best order, but 17 seconds per query on this CPU. The calling agent can read the candidates itself.

## Threshold

| condition | `ng` + `lateon` | `ng` + `edge` | `reranker` |
| --- | --- | --- | --- |
| `nl-code` file at least +.05, both intervals above 0 | **yes**, +.084 / +.047 | no | **yes**, +.071 / +.031 |
| no class lower on the five trees | yes | yes | not measured |
| `tiny`, and no visible cost | **no** | **no** | **no** |
| semble's dev half, then held-out sets | not run | not run | not run |

No variant qualifies, so **the held-out sets were not read or run**.

## Departures from the plan

- **More than planned**: `lateon` and the f32 `edge` read all five trees, `denserepr` read `otp`. The estimate said that `lateon` is twice as good as `edge`, and an estimate that may flatter should not carry that. It took about 14 hours at the lowest priority.
- The published int8 file of `edge` finds fewer `nl-code` chunks than its f32 (@64 .126 against .176 on whole trees), so comparisons of size use f32. Over all classes the two are level.
- The pool with the targets put in is unfair to the signals that chose the pool. The plan had overlooked that and named it as a test of context and size for `edge`; the whole trees decide there.
- The sample has 17,231 chunks, not about 15,000.
- The judge saw the first three of the six orders above, not of the competitors.

## Limits

- **All five trees are tuning sets**, and `lateon` was looked at after its result on the sample. Quote the gain as open data, without confirmation.
- 119 queries, 19 of them from t3code, where `ng` has .481 against .026 to .144 elsewhere.
- Models read chunks of `ng`, at most 750 bytes, not whole functions. Their published scores are for longer texts.
- 0.6B is the largest that this CPU reads in a night. 4B and 8B can be better. The instruction of `qwen` and `reranker` was written once and not tuned.
- `lateon` can have seen the public repositories in training, as 051 found for the agent. Not tested.
- Peak RSS of encoding depends on the batches: up to 5.6 GB for `lateon` before the memory arena was turned off.

A new measurement is needed when the chunks, the recipe or the query sets change, or when a model of at most 50M parameters claims a new level on code retrieval.

## Files

From the root, with `C=experiments/_cache/052`, `X=experiments/052-model-ceiling` and `P=$C/venv/bin/python` (Python 3.13; onnxruntime 1.32.0, tokenizers, numpy, safetensors, semble 0.9.1). Models go to `$C/models/{edge,lateon,denserepr,qwen,qwenrr}`, llama.cpp b13710 to `$C/tools/llama`, zvec-grep 0.3.1 to `_data/zg-install`.

| command | what |
| --- | --- |
| `$P $X/lab.py ask`; `dump.patch` on `a5ccddb`, `ASK=$C/ask DUMP=$C/dump cargo test --release dump_052 -- --ignored` | chunks, BM25F scores and the order of `ng` |
| `$P $X/encode.py edge`, `scores.py edge`, `static.py`, `draw.py` | whole trees, static signals, the sample |
| `$P $X/encode.py NAME sample`, `scores.py NAME` for `denserepr`, `lateon`, `edge-f32`, `qwen`; `encode.py NAME`, `scores.py NAME-whole` | the sample; whole trees |
| `$P $X/ranking.py ask`, the dump for `ask-pool` and `ask-oracle`, `rerank.py`, `ranking.py` | orders of the pool |
| `$P $X/classes.py ask MODEL`, the dump for `ask-union-MODEL`, `classes.py MODEL` | all classes |
| `$P $X/retrieval.py`, `judge.py ask` and `read`, `NG_BIN=.. competitors.py`, `tools.py`, `NG_BIN=.. cost.py all` | the other tables; semble and `cost.py` under the shared lock |

---

# The plan, committed before the runs

## Question

Does semantic search need a large model for questions that describe behaviour without a name from the code? Where does the answer get lost: in the size of the model, in the missing context of static vectors, in the ranking, or in the queries and labels?

This is a diagnosis. The law of the project keeps models in the `tiny` class. A larger or slower model does not go into `ng` even if it is more accurate; such a gain is written down as a decision for the owner.

## Data

119 open `nl-code` queries: 19 of the dev half of t3code, 25 each of `juju`, `otp`, `gravitino` and `velox`. All five trees are tuning sets, so every number here is in-sample. `iggy`, `galaxy`, `orchard` and `flow` are neither read nor run, unless a frozen recipe passes the threshold below.

The unit is the chunk of `ng` (877,128 in the five trees, dumped from `a5ccddb` with `dump.patch`). Every model reads the same text: path, header of the chunk, chunk.

## Models

Versions and licences checked on Hugging Face on 2026-12-25.

| name | model, revision | parameters | licence | what it stands for |
| --- | --- | ---: | --- | --- |
| static | the blink table that `ng` bundles, mean per chunk, and as MaxSim over its tokens by idf | 16M | MIT | tiny, no context |
| `edge` | lightonai/LateOn-Code-edge `4bcdf5e`, int8 | 17M | Apache-2.0 | small, context, a vector per token |
| `denserepr` | f4roukb/denserepr-code-48M-EN-v1.1-matryoshka `620dde7` (follows v1), f32 | 48M | Apache-2.0 | small, context, one vector |
| `lateon` | lightonai/LateOn-Code `ace4318`, int8 | 149M | Apache-2.0 | the family of `edge`, nine times as large |
| `qwen` | Qwen/Qwen3-Embedding-0.6B GGUF `370f27d`, Q8_0 | 596M | Apache-2.0 | large, context, one vector |
| `reranker` | Qwen/Qwen3-Reranker-0.6B, GGUF of ggml-org `a02f48b`, Q8_0 | 596M | Apache-2.0 | reads question and code together |

No newer text embedding or reranker of the Qwen family is out. The larger ones (4B, 8B) do not fit the time: 0.6B reads about 240 tokens per second here.

## What is encoded, declared before the run

A model encodes whole trees if a trial on 400 to 900 chunks says that it takes at most 3 hours. The trial, on a loaded machine: `edge` 267 chunks per second (about 1 hour), `denserepr` 14 (17 hours), `lateon` 15 (16 hours), `qwen` 1 to 2 (5 to 10 days). An int8 version of `denserepr` made here keeps only 80% of its top 10, so it is not used.

So static, BM25F and `edge` see whole trees, and the other three a **sample**:

1. every chunk of a target, any grade, of the `nl-code` queries, and of grade 2 of the `nl-ident` queries (control);
2. of every file with a target of grade 2, its 8 best chunks by `edge`;
3. per `nl-code` query the **pool**: the union of the 16 best chunks of `ng`, BM25F, static and `edge`, at most 64;
4. per `nl-code` query 24 random chunks from places 17 to 256 of `edge` and 24 from places 257 to 4,096;
5. per tree 800 random chunks.

About 15,000 chunks. All targets are in it.

**Rank in the whole tree from the sample**: 1 + the sum over the sampled chunks above the target, each with the inverse of its chance to be drawn: the pool 1, group 4 by its stratum, group 5 for places after 4,096. Chunks that are in the sample for another query do not count.
**Bias**: the same estimate is made for static, BM25F and `edge`, whose true ranks are known, and shown next to the truth. The strata come from `edge` and flatter it, so static is the honest control. For `denserepr`, `lateon` and `qwen` the number is an estimate and is called one.

## Measured separately

1. **Retrieval**: share of the 119 queries with a target of grade 2 (its file, its chunk) among the first 10, 64, 128, 256 of the tree.
2. **Ranking**: every model orders the same pool. Twice: as it is, and with the targets put in (`oracle pool`), which takes retrieval out. NDCG@10 by file and span. `ng` orders the pool with its own features.
   With the signals of `ng`: value of `ng` + w × the score of the model scaled to 0..1 in the pool, w from {0, .5, 1, 2, 4, 8, 16}, and the chunk inside a file by BM25F or by the model. Both are chosen on the other four trees. Also reciprocal rank fusion with k = 60, which has nothing to choose.
3. **Lines**: span NDCG@10, `r100L`, and of the queries with the right file in the top 10 the share with the right lines. Every order is printed as `ng` prints it (40 / n lines for the n-th result).
4. **All classes**: `ng` + `edge`, the only combination with whole trees, on all 700 or so open queries of the five trees.
5. **Competitors** in the same run: semble, semble with all content, zvec-grep (whole entities, printed lines), current `ng`. By class, file and span.
6. **Cost**: encoding (chunks per second, and the time of t3code), query time (wall, CPU), peak RSS, size of model and vectors, next to `ng`: build, query, RSS, index, binary. Under the shared lock, back to back.

Intervals: paired bootstrap, 95%, 10,000 draws over queries. A second one draws trees first.

## Hypotheses, and what decides them

| blamed | test | decided if |
| --- | --- | --- |
| no context | `edge` − static MaxSim (both a vector per token) and `denserepr` − static mean (both one vector) | file recall@64 or oracle-pool NDCG higher with an interval above 0 |
| size | `lateon` − `edge` (one family), `qwen` − `denserepr` (one vector each) | the same |
| ranking | the best order of the oracle pool against `ng`'s order of it, and the best possible order of the plain pool | the gap by an interval above 0; its size is the share of the loss |
| queries and labels | a blind judge grades, for 40 random queries, the target mixed with the unlabelled top 3 of every system | share of targets that the judge calls an answer; share of unlabelled results that are one |

Control: the same models on `nl-ident`, by the share of the 800 random chunks that stand above the target. A model that fails there is run wrongly.

Expectation: context helps retrieval more than size does; no model brings the target into the first 10 for half of the queries; the reranker gains on the oracle pool and little on the plain one.

## Threshold for a change of `ng`

All of these, or the code stays as it is:

1. `nl-code` on 119 queries: file NDCG@10 at least +.05 over the current `ng`, and the intervals of file and span above 0.
2. No other class of the five trees lower with an interval below 0; then the same on semble's dev half.
3. The law: the model stays `tiny`, and neither query time, build time, memory nor index size gets visibly worse. A transformer at query or index time breaks this by two orders of magnitude, so **such a variant can only become a decision for the owner**.
4. Then one run on the held-out sets with the frozen recipe confirms it.

The answer to the owner's question is "a large model is needed" only if `qwen` or `reranker` beats the best small model (`edge`, `denserepr`) by +.05 file NDCG@10 or +.10 file recall@64 with an interval above 0.
