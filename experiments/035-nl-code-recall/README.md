# 035: more recall for questions whose answer shares few words with them (`nl-code`)

**Nothing is kept. `nl-code` stays a tie.** Ten kinds of method were tried on the dev halves and none moves the labelled `nl-code` queries. The one that gains on generated probes lowers more labelled queries than it raises.
No Rust code changed, and **no held-out set was run**: `iggy` and `galaxy` still have their one run for the next recipe. No result was labelled.

1. **The words are missing, in every list.** On the 19 dev queries no single signal of `ng`, semble or zvec-grep has more targets in its first 10 than our BM25F, and zvec-grep has none in its top 10 that `ng` lacks.
   Deeper, Shimmer and semble's fused list reach more files than BM25F: 14 and 15 of 19 at 64, against 12.
2. **A wider pool finds the files but does not rank them.** Shimmer and chunk vectors as retrievers lift file recall@64 on low-overlap probes by 4 to 8 points. NDCG moves by at most .017.
3. **The two bundled models are at their limit for this task.** Training blink's table further on 1.3 million pairs (CPU, 2 minutes) moves its recall by a point or two in both directions, once by six.

## Where the targets are lost

19 `nl-code` queries of the t3code dev half, number of queries with the target among the first k ([where.txt](results/where.txt), [others.txt](results/others.txt)):

| list | chunk @10 | @64 | @256 | @1000 | file @10 | @64 | @256 | @1000 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **`ng` BM25F** | **9** | **11** | 13 | 17 | **11** | 12 | 14 | 17 |
| `ng` Shimmer over all chunks (today it reads 64) | 7 | 9 | 15 | 16 | 8 | 12 | 17 | 17 |
| `ng` vector per file (today) | | | | | 5 | 9 | 14 | 14 |
| vector per chunk | 2 | 6 | 9 | 14 | 3 | 11 | 15 | 17 |
| idf-weighted MaxSim over blink's tokens | 6 | 8 | 11 | 13 | 8 | 8 | 12 | 15 |
| semble, sparse / dense | 6 / 2 | 10 / 4 | 13 / 8 | 14 / 13 | 8 / 5 | 14 / 9 | 17 / 14 | 17 / 15 |
| semble, final | 3 | 10 | 12 | 15 | 6 | 15 | 16 | 17 |
| zvec-grep, full text / vector | 5 / 3 | 7 / 4 | 9 / 9 | 11 / 13 | 6 / 5 | 10 / 9 | 10 / 15 | 13 / 15 |
| **`ng`, final** | **11** | | | | **12** | | | |

The seven that `ng` misses, rank of the target file:

| query | BM25F | Shimmer | chunk vectors | file vector | |
| --- | ---: | ---: | ---: | ---: | --- |
| 022 screen reader message | 75 | 157 | 382 | 153 | in the pool through its chunk (rank 103), ranked out |
| 013 copy of a directory tree | 120 | 160 | 463 | 1619 | not in the pool; MaxSim 9 |
| 035 recording object | 298 | 100 | 38 | 90 | not in the pool |
| 015 ticket integrations | 330 | 2069 | 3003 | 1087 | not in the pool |
| 008 `${NAME:-fallback}` | 487 | 63 | 42 | 1166 | not in the pool |
| 033 sidebar data | 2421 | 1439 | 1857 | 3105 | not in the pool |
| 002 leftover preferences | 4017 | 65 | 147 | 23 | not in the pool |

So 6 are lost before the ranking and 1 in it, as 031 found. Each needs another signal, and in that signal the target is at rank 23 to 100, behind files that are just as plausible.
On this half `ng` has .476 / .421 against .289 / .140 for semble and .268 / .199 for zvec-grep (file / span). The tie exists only on the held-out sets.

## Probes

19 queries cannot show a gain below about .1. [probes.py](probes.py) makes more from the dev repositories alone: the first sentence of a definition's comment is the question, the definition is the answer, and the comment is removed from a copy
of the tree. 5,062 probes, 5,049 of them in plain words. Groups: t3code (600), ten larger dev repositories and fastapi from their root ("large", 2,435), and the small trees of semble's benchmark ("small").
"Low": at most a quarter of the question's words are in the definition or its path.

**They are not `nl-code`.** They lack the comment that a real target often has, and the answer is always code, never a document. A method must also hold on labelled queries.

File recall on low-overlap probes ([recall.txt](results/recall.txt)):

| | t3code @10 | @64 | @256 | large @10 | @64 | @256 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BM25F | .32 | .58 | .72 | .48 | .75 | .91 |
| Shimmer over all chunks | .29 | .48 | .68 | .49 | .75 | .88 |
| vector per chunk, with the header | .22 | .40 | .62 | .46 | .70 | .86 |
| vector per file | .13 | .28 | .45 | .30 | .54 | .71 |
| BM25F @64 + 64 files of Shimmer / of chunk vectors | | .62 / .62 | | | .82 / .82 | |

The chunk is lost more often than the file: `ng` has the file in the top 10 for 37% of the low t3code probes and the right lines for 7%.

## Methods

Only queries of 6 or more words without a name in them; the others do not change. Change of file / span NDCG@10 against 031; `*` = the 95% interval (paired bootstrap over queries) is above or below zero.
Labelled: 17 `nl-code`, 43 other t3code and 447 semble queries, all dev.

| method | `nl-code` | t3code, other | semble | t3code low | large low | large, rest | |
| --- | --- | --- | --- | --- | --- | --- | --- |
| *031* | *.473 / .412* | *.855 / .791* | *.879* | *.240 / .041* | *.394 / .110* | *.721 / .391* | |
| pool twice as wide (256 chunks, 128 files) | +.002 / +.002 | +.002 / +.002 | -.001 | .000 / +.002 | .000 / .000 | +.001 / +.001 | rejected |
| Shimmer reads 256 chunks, not 64 | -.003 / -.003 | -.008 / -.007 | +.002 | .000 / -.004 | +.011* / .000 | +.002 / -.002* | rejected |
| Shimmer as a retriever, its 64 best files join | -.001 / -.001 | -.006 / -.006 | .000 | -.003 / -.004 | +.011* / -.001 | +.002 / -.002 | rejected |
| vector per chunk as a feature, weight 2 | +.005 / .000 | +.012 / +.009 | +.001 | +.005 / +.004 | +.001 / +.008* | +.002 / +.007* | rejected |
| the same, its 64 best files join | +.005 / .000 | +.003 / +.003 | .000 | +.005 / +.003 | +.002 / +.008* | +.003 / +.007* | rejected |
| the same, with the question's tokens by idf | +.005 / .000 | +.014 / +.013 | +.005 | +.006 / +.004 | -.001 / +.004 | +.005* / +.010* | rejected |
| Shimmer and chunk vectors, pools and scores | +.001 / -.004 | +.002 / .000 | +.001 | +.014 / .000 | +.017* / +.006 | +.004 / +.003 | rejected |
| score of a file's tests for the file | -.016 / -.006 | .000 / .000 | .000 | +.007 / +.006 | .000 / .000 | .000 / .000 | rejected |
| **score of the code that uses a definition, for the definition** | **.000 / .000** | .000 / -.008 | -.002 | **+.021\* / +.015\*** | **+.017\* / +.015\*** | +.004* / +.002 | **parked** |
| all weights fitted on probes and labelled queries | -.012 / -.026 | -.025 / -.032 | +.003 | +.042* / +.031* | +.028* / +.020* | +.033* / +.025* | rejected |

Sources: [sweep1.txt](results/sweep1.txt), [sweep2.txt](results/sweep2.txt), [cheap.txt](results/cheap.txt), [final.txt](results/final.txt), [fit2.txt](results/fit2.txt).

- **Vector per chunk = per definition here**: a chunk is at most 750 bytes and has its signature as a header. On t3code the vectors take 76 MB, as much as the whole index (72 MB in 029), or 9.5 MB as signs. Shimmer as a retriever needs 42 million postings, 142 per chunk, against 49 of BM25F. Both were measured
  offline only; no build or query time was taken, since neither earned it.
- **All weights fitted** (six folds, held-out repositories): the probes gain because documents sink, and labelled t3code queries ask for documents too. An earlier fit of the old features alone lost .035 on `nl-code` ([fitfile.txt](results/fitfile.txt), without the large trees).
- **The chunk inside the right file**: the best linear mix picks the right one first for 25.1% of the t3code probes, BM25F alone for 24.9%. Chunk vectors help in small trees (32.8% against 29.5%) and hurt on labelled t3code queries (73% against 79%).

### Inherited score (parked)

Code that uses a name often says more about it than the definition does, as the text of a link does for a web page. A definition gets 85% of the score of the best of the 64 best chunks that uses its name, if the name has two or more parts and only one
candidate file defines it. This chooses the chunk, and the file gains 2.5 times what its best score rises. `ng` reads these 64 texts already, so it needs no index data. Its time was not measured.

| | queries | file | span | better / worse |
| --- | ---: | --- | --- | --- |
| labelled, all | 507 | -.002 [-.006, +.002] | -.003 [-.007, +.001] | **13 / 22** |
| `nl-code` | 17 | .000, no list changes its score | .000 | 0 / 0 |
| probes, t3code and large, low | 549 | +.018 [+.009, +.028] | +.015 [+.007, +.025] | 38 / 24 |
| the same, repositories drawn first | | +.015 [-.003, +.039] | | |
| probes, small trees, not low | 1,710 | -.001 [-.004, +.001] | -.003 [-.008, +.001] | 33 / 62 |

The rule was a gain on `nl-code` on dev, and there is none. The probes show that the idea is real on large repositories, and no more. It deserves another look with 100 or more labelled `nl-code` queries on large dev repositories.
Looking for uses in all chunks instead of the 64 texts, or in only 16 texts, gives the same ([anchors.txt](results/anchors.txt)).

### More from the models

| method | result | |
| --- | --- | --- |
| **blink's table trained further** on CodeSearchNet ([csn.py](csn.py), [train.py](train.py)): 1.3 million pairs of a sentence and its code without the comment, negatives from the same repository; same size; the repositories of all benchmarks left out | file @10 / @64 on low probes, t3code: .22 / .40 before, .21 to .23 / .40 to .46 after; large: .46 / .70 before, .45 to .47 / .71 to .72 after ([dense.txt](results/dense.txt)) | rejected |
| the same with names split into words before the tokenizer, trained and not | no better on low probes | rejected |
| **translation table**, stem of a description to stems of code (IBM model 1 on 1.4 million pairs, [translate.py](translate.py)): `wait` gives timeout, sleep, retri, await; `memori` gives mem, size, byte | recall the same within a point, in every group and for six settings; `nl-code` equal ([expand.txt](results/expand.txt)) | rejected |

The translations are right and still do not help: on a large repository `timeout` and `size` are in thousands of chunks, so the target gains no more than its rivals.

## Limits

- Two of the 19 `nl-code` queries contain a word that looks like a name (`macOS`, `GiB`; 013 and 040), so no method here touched them.
- The prototype gives the top 10 of the binary on 919 of 924 dev queries (`lab.py same`). The other five (`http4s`, `libuv`, `zod`) were not looked into.
- The probes' dev repositories chose the settings of the inherited score, so its probe gains are optimistic.
- Not tried: a model that reads question and code together (009: 178 ms and more per query), commit messages (the benchmark checkouts have no history).
- What would decide the class is data: it has 19 labelled dev queries and an interval of ±.04 on 100 held-out ones.

## Files

From `experiments/bench`, with `P="mise x -- uv run --with numpy --with scipy python ../035-nl-code-recall"`. Caches: `_cache/035`.

| command | what |
| --- | --- |
| `dump.patch` on `505b116`, then `ASK=ask DUMP=dump cargo test --release dump_wide -- --ignored` | every file and chunk with every signal, for the queries in `_cache/035/ask`; `dump_postings` after `translate.py` |
| `$P/lab.py`, `$P/where.py`, `. ../_data/zgenv.sh; mise x -- uv run python ../035-nl-code-recall/others.py [semble]` | prototype against binary; ranks of the targets in `ng`; in the other tools |
| `$P/probes.py [whole-REPO..]`, `$P/table.py`, `$P/recall.py` | the probes; one table per query; recall |
| `$P/sweep1.py`, `sweep2.py`, `anchors.py build`, `cheap.py`, `final.py` | pools and features; tests and uses; the inherited score |
| `$P/fitchunk.py`, `fitfile.py`, `fit2.py` | fitted weights |
| `csn.py`, `train.py NAME code\|split LR EPOCHS`, `$P/dense.py NAME..`, `translate.py count`, `table`, `$P/expand.py` | models and translations, python 3.12 |
