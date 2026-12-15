# 028: recipe 024 in `ng search`, and the decision between 017, 020 and 024

## 1. Port against the reference

Commit `00ed293`, frozen before any held-out run.

| NDCG@10, tuning halves of 024 | reference lists, harness scorer | `ng`, from the index | difference | same top 10 |
| --- | ---: | ---: | ---: | ---: |
| semble set, 41 repositories, 817 queries | .8906 | .8906 | .0000 | 762 of 817 |
| t3code file / span, 107 queries | .8282 / .7525 | .8282 / .7525 | .0000 / .0000 | 96 of 107 |

- The reference is `recipe-top10.json`: the frozen weights of [model.json](../024-one-recipe/model.json), fitted on these halves. The .8889 and .8260 / .7521 in the README of 024 are held-out folds.
- golden.json of 024: gate, number of candidates, all 13 features (to 1e-4) and the top 10 are the same for 19 of 19 queries on flask and express.
- The fixture of 019 checks 024 in `cargo test`: its 19 queries have the gate open, half open, shut by the words, and shut by the one definition (`Scheduler`).
- The index gives byte for byte what the in-memory pipeline gives: 1,491 of 1,491 queries (1,251 of semble's benchmark, 240 of t3code).
- `said` is computed where Shimmer has the text in hand, and only when the idf part of the gate is above 0.

## 2. Cost

[022's cost.py](../022-recipe-020-port/cost.py): t3code with `.repos/`, one binary, recipes in turns, 9 cores. Median, 95th percentile in brackets.

| | 017 | 020 | **024** |
| --- | ---: | ---: | ---: |
| **warm query, wall** | 8.7 ms (12.4) | 8.9 ms (12.3) | **8.9 ms (12.2)** |
| warm query, CPU | 21.3 ms (26.3) | 21.5 ms (25.7) | 21.7 ms (25.6) |
| **warm query, peak RSS** | 29.5 MB (35.8) | 30.6 MB (37.8) | **30.2 MB (35.7)** |
| the 41 queries of up to 3 words: wall | 8.1 ms (11.9) | 8.6 ms (10.5) | 8.4 ms (10.8) |
| the same: CPU | 19.7 ms (22.4) | 21.0 ms (23.0) | 20.8 ms (23.5) |
| the same: peak RSS | 30.8 MB (35.7) | 34.8 MB (38.9) | **32.0 MB (36.7)** |

- **Both limits hold**: 10 ms and 40 MB, RSS also at the 95th percentile of short queries. 024 reads the table of `path_vec` less often than 020, because the words of the query shut the gate.
- **`said` costs .46 ms of CPU on short queries (standard error .06) and .08 ms (.05) on queries of more than 8 words**, where the idf sum has mostly shut the gate already. Measured as the same binary
  against one that computes it twice, 12 rounds in turns. CPU is spread over the threads that score the texts.
- A second run, with other work on the machine (load 15), had 24.4, 23.4 and 25.3 ms wall and 23.3, 24.1 and 24.2 ms CPU for 017, 020 and 024. Under such a load no recipe stays under 10 ms.
- Index, build and binary are the same for all three.
