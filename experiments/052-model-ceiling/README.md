# 052: the ceiling of neural models on `nl-code`

Status: **plan, committed before the runs.** Results follow below it. The thresholds do not change afterwards.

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
