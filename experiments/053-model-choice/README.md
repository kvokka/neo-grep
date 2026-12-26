# 053: are blink-code-16M-int8 and Shimmer still the right models for `ng search`?

2026-12-26. **Yes. Both stay, and no code of `ng` changed.** No published static model is better in either place, and both models earn their place.

1. **Nothing beats blink.** 27 tables from Hugging Face took its place, 15 of them from July 2026 or later. None has an interval above zero, with the weights of today or with weights fitted for it.
2. **Nothing beats Shimmer.** `shimmer-multilingual` is level and 30 times larger. Tables made from two code models with Shimmer's own method are no better.
3. **Without blink** `ng` loses .025 on semble's repositories and .021 on the large trees at file level, **without Shimmer** nothing on semble's and .019 on the trees, without both .044 and .048.
4. **One smaller form came close: blink with four bits per value.** The binary gets 8 MB (11.8%) smaller, and it passed the threshold on the open sets. **It failed on the closed ones**: on semble's test half the lower bound is −.0069 where −.005 was the limit,
   and `cross-lang-misc` at span level is [−.0050, −.0000]. The threshold was fixed before, so it is not adopted. The change is kept as [four-bits.patch](four-bits.patch).

NDCG@10, difference from `ng` at `a5ccddb`, 95% paired bootstrap. "Semble" is its dev half, 817 queries in 41 repositories. "Trees" are `t3code` (dev half), `juju`, `otp`, `gravitino` and `velox`, 707 queries.

## What each model is worth

| | semble, file | trees, file | trees, span | classes with a loss |
| --- | --- | --- | --- | --- |
| `ng` today | .8922 | .5639 | .5159 | |
| no blink | −.0254 [−.0389, −.0122] | −.0213 [−.0285, −.0146] | −.0181 [−.0256, −.0112] | 6 of 9, `docs` −.059 |
| no blink, Shimmer scores the path | −.0171 [−.0287, −.0056] | −.0215 [−.0289, −.0148] | −.0184 [−.0260, −.0115] | 7 of 9 |
| blink for the path only | −.0115 [−.0218, −.0015] | −.0213 [−.0286, −.0147] | −.0184 [−.0258, −.0115] | 6 of 9 |
| blink for the file only | −.0058 [−.0132, +.0015] | −.0002 [−.0008, +.0005] | −.0001 [−.0007, +.0007] | semantic |
| no Shimmer | +.0026 [−.0076, +.0125] | −.0190 [−.0270, −.0113] | −.0167 [−.0250, −.0086] | `docs` −.068, `config-error` −.040 |
| no Shimmer, blink scores the texts | +.0035 [−.0053, +.0121] | −.0130 [−.0206, −.0055] | −.0129 [−.0204, −.0055] | `docs`, `config-error`, `symbol` |
| neither | −.0436 [−.0637, −.0244] | −.0479 [−.0594, −.0368] | −.0384 [−.0499, −.0276] | 7 of 9, `docs` −.149 |

New weights do not make up for a missing model ([less.txt](results/less.txt)). The two are not the same signal twice: the vector of the file is what the trees need from blink, and the words of prose are what they need from Shimmer.

## Another dense model

The table is used with 32-bit values and all its dimensions, which is more than `ng` could ship. "Weights of today" were fitted when blink was there, so "own weights" gives every model, blink too, the same search for its weights and compares the two results.

| model | date | licence | table | MB | semble, weights of today | trees, file, weights of today | semble, own weights | trees, file, own weights |
| --- | --- | --- | ---: | ---: | --- | --- | --- | --- |
| [blink-code-16M](https://huggingface.co/minishlab/blink-code-16M) | 2026-11-19 | MIT | 62,500 x 256 | 64 | −.0008 [−.0027, +.0008] | −.0003 [−.0007, +.0001] | −.0046 [−.0097, +.0000] | −.0003 [−.0031, +.0023] |
| [potion-code-16M](https://huggingface.co/minishlab/potion-code-16M) | 2026-04-02 | MIT | 61,826 x 256 | 64 | −.0038 [−.0112, +.0034] | −.0039 [−.0091, +.0013] | −.0048 [−.0146, +.0047] | −.0036 [−.0096, +.0024] |
| [potion-code-16M-v2](https://huggingface.co/minishlab/potion-code-16M-v2) | 2026-07-04 | MIT | 63,457 x 256 | 32 | −.0053 [−.0128, +.0022] | −.0017 [−.0062, +.0027] | −.0071 [−.0166, +.0023] | +.0001 [−.0053, +.0053] |
| [miru-codev3-tokenlearn](https://huggingface.co/Takara-DS1/miru-codev3-tokenlearn) | 2026-09-22 | MIT | 81,525 x 256 | 84 | −.0057 [−.0155, +.0037] | −.0037 [−.0085, +.0008] | −.0101 [−.0217, +.0025] | −.0011 [−.0070, +.0048] |
| [miru-codev3-distill-fuse](https://huggingface.co/Takara-DS1/miru-codev3-distill-fuse) | 2026-09-22 | MIT | 81,525 x 256 | 83 | −.0023 [−.0095, +.0051] | −.0021 [−.0071, +.0030] | −.0039 [−.0127, +.0049] | −.0001 [−.0059, +.0059] |
| [jina-code-static-256](https://huggingface.co/astanguyen/jina-code-static-256) | 2026-08-10 | Apache-2.0 | 61,053 x 256 | 31 | −.0345 [−.0468, −.0229] | −.0262 [−.0350, −.0178] | −.0333 [−.0480, −.0178] | −.0140 [−.0226, −.0058] |
| [CodeRankEmbed-Model2Vec](https://huggingface.co/dominguesm/CodeRankEmbed-Model2Vec) | 2026-05-28 | MIT | 61,826 x 256 | 64 | −.0038 [−.0112, +.0034] | −.0039 [−.0091, +.0013] | −.0048 [−.0146, +.0047] | −.0036 [−.0096, +.0024] |
| [codemalt](https://huggingface.co/sarthak1/codemalt) | 2025-05-25 | Apache-2.0 | 29,528 x 256 | 15 | −.0185 [−.0308, −.0069] | −.0137 [−.0205, −.0072] | −.0206 [−.0340, −.0072] | −.0091 [−.0174, −.0011] |
| [static-bge-code-v1-st](https://huggingface.co/WiseIntelligence/static-bge-code-v1-st) | 2026-03-12 | MIT | 151,644 x 512 | 155 | −.0307 [−.0462, −.0158] | −.0195 [−.0279, −.0118] | −.0286 [−.0430, −.0136] | −.0089 [−.0179, −.0001] |
| [octen-embedding-8b-static-256](https://huggingface.co/jeadie/octen-embedding-8b-static-256) | 2026-08-20 | MIT | 151,644 x 256 | 78 | −.0378 [−.0556, −.0207] | −.0254 [−.0344, −.0171] | −.0319 [−.0477, −.0151] | −.0118 [−.0210, −.0028] |
| [blink-8M](https://huggingface.co/minishlab/blink-8M) | 2026-11-08 | MIT | 30,000 x 256 | 31 | −.0065 [−.0151, +.0019] | −.0076 [−.0124, −.0027] | −.0071 [−.0174, +.0036] | −.0047 [−.0107, +.0014] |
| [blink-multilingual-64M-int8](https://huggingface.co/minishlab/blink-multilingual-64M-int8) | 2026-11-24 | MIT | 250,000 x 256 | 64 | −.0104 [−.0194, −.0020] | −.0078 [−.0129, −.0029] | −.0090 [−.0197, +.0015] | −.0031 [−.0088, +.0027] |
| [lattice-retrieval](https://huggingface.co/erikkaum/lattice-retrieval) | 2026-08-06 | MIT | 30,522 x 1024 | 125 | −.0109 [−.0206, −.0010] | −.0026 [−.0074, +.0018] | −.0074 [−.0171, +.0027] | −.0013 [−.0070, +.0044] |
| [pebble-25m](https://huggingface.co/waypoint-ML/pebble-25m) | 2026-11-24 | Apache-2.0 | 48,000 x 512 | 98 | −.0110 [−.0196, −.0026] | −.0066 [−.0117, −.0016] | −.0146 [−.0257, −.0036] | −.0083 [−.0148, −.0018] |
| [bekko-static-embedding-v1](https://huggingface.co/hotchpotch/bekko-static-embedding-v1) | 2026-09-14 | MIT | 200,000 x 1024 | 410 | −.0075 [−.0166, +.0018] | −.0074 [−.0126, −.0025] | −.0087 [−.0196, +.0023] | −.0050 [−.0110, +.0011] |
| [bekko-static-v1-slim-32k](https://huggingface.co/flowercomputers/bekko-static-v1-slim-32k) | 2026-11-05 | MIT | 32,000 x 1024 | 66 | −.0104 [−.0204, −.0004] | −.0122 [−.0175, −.0070] | −.0047 [−.0163, +.0073] | −.0071 [−.0134, −.0009] |
| [bekko-static-v1-slim-50k](https://huggingface.co/flowercomputers/bekko-static-v1-slim-50k) | 2026-11-05 | MIT | 50,000 x 1024 | 102 | −.0086 [−.0181, +.0006] | −.0119 [−.0174, −.0065] | −.0075 [−.0177, +.0029] | −.0099 [−.0166, −.0032] |
| [stable-static-embedding-fast-retrieval-mrl-en-v2](https://huggingface.co/RikkaBotan/stable-static-embedding-fast-retrieval-mrl-en-v2) | 2026-05-12 | Apache-2.0 | 30,522 x 512 | 63 | −.0156 [−.0257, −.0059] | −.0144 [−.0207, −.0083] | −.0210 [−.0345, −.0073] | −.0093 [−.0165, −.0021] |
| [static-retrieval-mrl-en-v1](https://huggingface.co/sentence-transformers/static-retrieval-mrl-en-v1) | 2024-10-24 | Apache-2.0 | 30,522 x 1024 | 125 | −.0126 [−.0235, −.0020] | −.0114 [−.0173, −.0055] | −.0182 [−.0319, −.0047] | −.0062 [−.0131, +.0005] |
| [potion-base-32M](https://huggingface.co/minishlab/potion-base-32M) | 2025-01-22 | MIT | 63,091 x 512 | 129 | −.0107 [−.0212, −.0007] | −.0075 [−.0130, −.0022] | −.0145 [−.0268, −.0025] | −.0011 [−.0078, +.0058] |
| [potion-retrieval-32M](https://huggingface.co/minishlab/potion-retrieval-32M) | 2025-01-23 | MIT | 63,091 x 512 | 129 | −.0150 [−.0257, −.0049] | −.0070 [−.0128, −.0014] | −.0177 [−.0311, −.0042] | −.0030 [−.0098, +.0037] |
| [potion-base-8M](https://huggingface.co/minishlab/potion-base-8M) | 2024-10-29 | MIT | 29,528 x 256 | 30 | −.0092 [−.0196, +.0009] | −.0079 [−.0138, −.0023] | −.0149 [−.0274, −.0026] | −.0052 [−.0125, +.0023] |
| [potion-base-4M](https://huggingface.co/minishlab/potion-base-4M) | 2024-10-29 | MIT | 29,528 x 128 | 15 | −.0107 [−.0214, −.0006] | −.0098 [−.0158, −.0039] | −.0151 [−.0275, −.0026] | −.0041 [−.0115, +.0033] |
| [potion-base-2M](https://huggingface.co/minishlab/potion-base-2M) | 2024-10-29 | MIT | 29,528 x 64 | 8 | −.0130 [−.0243, −.0021] | −.0101 [−.0165, −.0037] | −.0174 [−.0309, −.0030] | −.0009 [−.0086, +.0068] |
| [usem-1m-en](https://huggingface.co/veeso/usem-1m-en) | 2026-12-12 | MIT | 16,000 x 64 | 4 | −.0134 [−.0251, −.0024] | −.0113 [−.0179, −.0050] | −.0163 [−.0297, −.0028] | −.0082 [−.0155, −.0010] |
| [usem-500k-en](https://huggingface.co/veeso/usem-500k-en) | 2026-12-12 | MIT | 8,000 x 64 | 2 | −.0133 [−.0252, −.0020] | −.0110 [−.0176, −.0045] | −.0185 [−.0317, −.0058] | −.0092 [−.0168, −.0020] |
| [static-nomic-384-pten-v2](https://huggingface.co/cnmoro/static-nomic-384-pten-v2) | 2026-05-29 | Apache-2.0 | 32,000 x 384 | 52 | −.0124 [−.0237, −.0017] | −.0162 [−.0226, −.0103] | −.0138 [−.0256, −.0023] | −.0113 [−.0186, −.0042] |

Classes and the span level are in [dense.txt](results/dense.txt).

- `CodeRankEmbed-Model2Vec` is the same table as `potion-code-16M`: every score is equal.
- The models trained on code are the nearest, as in 009. General English models lose more on semble's repositories.
- More bits do not help: blink with 32-bit values is level with its int8 form, which `ng` ships.

## Another sparse model

| in the place of Shimmer | values | semble, file | trees, file | trees, span |
| --- | ---: | --- | --- | --- |
| `shimmer-multilingual`, 2026-12-08, MIT, 26 MB | 3.0 M | +.0005 [−.0045, +.0059] | −.0005 [−.0038, +.0027] | −.0001 [−.0045, +.0046] |
| made from `blink-code-16M` | .51 M | −.0018 [−.0078, +.0043] | −.0043 [−.0094, +.0005] | −.0058 [−.0109, −.0012] |
| made from `potion-code-16M-v2` | .95 M | −.0008 [−.0068, +.0052] | −.0002 [−.0045, +.0041] | −.0008 [−.0060, +.0045] |
| Shimmer without related tokens | .03 M | −.0033 [−.0115, +.0043] | −.0093 [−.0142, −.0047] | −.0084 [−.0132, −.0041] |
| Shimmer, power 2 for rare tokens, as its card says | .08 M | −.0010 [−.0055, +.0032] | −.0017 [−.0055, +.0021] | −.0017 [−.0060, +.0024] |

[sparse.txt](results/sparse.txt). `sparse_from` in `models.py` follows [the published method](https://minish.ai/blog/2026-12-11-sparse-models/). From blink-8M it gives Shimmer itself, with equal scores on all queries, so the tables from code models are what the authors would have made.
Both places at once with the nearest models: semble −.008 to +.0015, trees −.007 to −.002, no interval above zero ([both.txt](results/both.txt)).

## Smaller

| blink, weights of today | table | semble, file | trees, file | trees, span | passes |
| --- | ---: | --- | --- | --- | --- |
| **256 values of 4 bits, cut at 3.5 deviations** | 8 MB | +.0002 [−.0033, +.0037] | −.0004 [−.0016, +.0008] | +.0002 [−.0010, +.0013] | **B, C** |
| the same, cut at 3 | 8 MB | −.0005 [−.0038, +.0028] | −.0007 [−.0020, +.0005] | −.0001 [−.0011, +.0008] | B, C |
| the same, cut at 2.5 / 4 | 8 MB | −.0006 / −.0015 | −.0006 / −.0026* | −.0007 / −.0024* | B / none |
| 192 principal axes, 8 bits | 12 MB | −.0005 [−.0041, +.0031] | −.0017 [−.0034, −.0003] | −.0011 [−.0028, +.0003] | B |
| 192 principal axes, 4 bits | 6 MB | −.0011 [−.0047, +.0025] | −.0021 [−.0039, −.0004] | −.0003 [−.0019, +.0016] | B |
| 128 principal axes, 8 bits | 8 MB | −.0018 [−.0073, +.0033] | −.0020 [−.0044, +.0004] | −.0006 [−.0034, +.0020] | none |
| 256 values of 3 / 2 / 1 bits | 6 / 4 / 2 MB | −.0023 / −.0138* / −.0068* | −.0018 / −.0121* / −.0050* | −.0014 / −.0109* / −.0057* | C / none / none |
| 64 / 32 principal axes, 8 bits | 4 / 2 MB | −.0040 / −.0076 | −.0040* / −.0043 | −.0024 / −.0035 | C / none |

`*`: the interval is below zero. More in [small.txt](results/small.txt) and [between.txt](results/between.txt).

**The frozen form in the closed run**, one run, both binaries on the same queries ([closed.txt](results/closed.txt)):

| | queries | `main` | 4 bits | difference | limit −.005 |
| --- | ---: | ---: | ---: | --- | --- |
| `iggy`, `galaxy`, `orchard`, `flow`, file | 720 | .5102 | .5096 | −.0006 [−.0026, +.0011] | held |
| the same, span | 720 | .4578 | .4575 | −.0002 [−.0020, +.0013] | held |
| t3code, test half, file / span | 133 | .7927 / .7059 | .7926 / .7059 | −.0001 [−.0008, +.0005] / −.0000 [−.0007, +.0005] | held |
| **semble, test half**, 22 repositories | 434 | .8725 | .8716 | −.0009 [−.0069, +.0048] | **not held** |
| **`cross-lang-misc`, span** | 141 | .2511 | .2490 | −.0021 [−.0050, −.0000] | **a class with a loss** |
| `config-error`, file / span | 143 | .5863 / .4826 | .5899 / .4856 | +.0036 [+.0005, +.0076] / +.0030 [+.0004, +.0066] | gain |

The means are close to zero, so this reads as "not shown to be as good" and not as "worse". 22 repositories know a difference to ±.006 only, which is wider than the limit: such a check fails often even when nothing is lost. That is a fault of the plan, seen too late to change it.
Over all 1,251 queries of semble and all 1,560 of the trees, open and closed, the differences are −.0002 [−.0032, +.0029], −.0005 [−.0016, +.0005] and −.0000 [−.0010, +.0009] ([all.txt](results/all.txt)). This table was made after the closed run and half of it is tuning data.

## Cost of the four bits

The four bits against `main`, warm queries in random order, 2,675 pairs on t3code and 3,750 each on `juju` and `velox`; builds, 8 pairs each ([cost.txt](results/cost.txt)). The ratio is the median of the pairs. "Copy" is `main` a second time.

| | t3code | `juju` | `velox` | copy, t3code |
| --- | --- | --- | --- | --- |
| binary | **67.5 → 59.5 MB** | | | |
| query, wall | 1.003 [.981, 1.022] | 1.005 [.985, 1.020] | .998 [.977, 1.014] | .982 [.962, 1.003] |
| query, CPU | .993 [.987, 1.002] | .996 [.989, 1.004] | .996 [.988, 1.006] | .999 [.991, 1.008] |
| query, peak RSS | .991 [.988, .993] | .987 [.985, .988] | .989 [.987, .990] | 1.001 [.999, 1.004] |
| build, CPU | 1.013 [.959, 1.068] | .978 [.929, 1.067] | 1.009 [.995, 1.046] | 1.019 [.905, 1.056] |
| build, peak RSS | .957 [.937, .966] | .949 [.937, .989] | .960 [.944, .984] | .989 [.976, 1.001] |
| index | 52.2 MB, the same | 32.2 MB, the same | 37.2 MB, the same | |

## Against the other tools

`ng` as shipped, open sets, same queries ([others.txt](results/others.txt)). The difference is `ng` minus the tool.

| | semble, file | trees, file | trees, span |
| --- | --- | --- | --- |
| semble 0.9.1 | +.026 [+.007, +.047] | +.149 [+.127, +.171] | +.185 [+.162, +.209] |
| semble, all content | +.031 [+.012, +.051] | +.092 [+.074, +.110] | +.139 [+.117, +.161] |
| zvec-grep 0.3.1, whole entities | +.099 [+.075, +.125] | +.083 [+.065, +.101] | +.093 [+.074, +.112] |
| zvec-grep, printed lines | +.109 [+.083, +.136] | +.083 [+.065, +.101] | +.134 [+.113, +.155] |

No class is lost. These are tuning data for `ng`; the held-out comparison is in 043 and 044. One process per query on t3code, 40 queries in turns, and one build ([cost-others.txt](results/cost-others.txt)):

| | query, wall / CPU | query, peak RSS | build, wall / CPU | build, peak RSS | index |
| --- | --- | ---: | --- | ---: | ---: |
| `ng`, `main` | 10.5 / 23.3 ms | 28 MB | 3.3 / 19.3 s | 337 MB | 72 MB with the text index |
| `ng`, 4 bits | 9.4 / 22.7 ms | 29 MB | 3.3 / 19.5 s | 335 MB | 72 MB |
| semble | 2,378 / 3,382 ms | 925 MB | 14.0 / 29.1 s | 2,591 MB | 535 MB |
| zvec-grep | 1,281 / 1,306 ms | 556 MB | 182.8 / 343.2 s | 1,974 MB | 1,053 MB |

## The survey

[survey.py](survey.py) asked Hugging Face on 2026-12-25 for three tags, 20 names and three authors: 1,529 repositories, of which 857 name a static model ([found.tsv](results/found.tsv)). A second look went through everything created since 2026-12-10 with a tag for embeddings, sparse encoders or code.
Sixteen of the 857 are newer than the survey of 004 (2026-12-15), and none fits. Left out:

| | why |
| --- | --- |
| [hal-static-embedding-harrier-v1](https://huggingface.co/marcel/hal-static-embedding-harrier-v1) (2026-12-23), and the two before it | 384 to 446 MB of int8 |
| [BergPiece](https://huggingface.co/berg-embed/BergPiece-50k) 25k, 50k, 100k (2026-12-21) | a tokenizer without vectors, for models that are not published; no licence |
| Privoid-Potion (2026-12-23), sukkela, ambore, Bielik, usem in other languages, StaRSE | made for another language |
| [luxical-two](https://huggingface.co/DatologyAI/luxical-two) (2026-11-23) | 2.1 GB |
| [static-query-splade-code-docs](https://huggingface.co/Arvind0101/static-query-splade-code-docs), SPLADE-Code | CC BY-NC-SA, and a transformer reads the documents |
| static-retrieval-multilingual-69m, embeddinggemma-model2vec, bge_en_icl_distilled | over 32 million values, for many languages or general English, a family that loses here already |
| ixos-code, potion-code ONNX, int8 copies | the same weights as a model in the table |
| code-y-static, web-guard, intent models | classifiers on a table that was tested |

## How far to trust this

- **The variants "between" (3 bits, 160 to 224 axes, other cuts) and the powers of Shimmer came after the plan**, the first of them after the first results. The rule of the plan chose the cut at 3.5 among the two that passed.
- **The plan did not say which weights count for the threshold.** The threshold is applied to the weights of today, because the recipe that would ship has them. Fitted weights are worse than those of today even for the models of today: trees −.0044 [−.0084, −.0005]. 1,524 queries do not carry a new fit, which 037 and 043 found too.
- 93 variants were compared with 15 class intervals each. A class with a small loss or none is often chance, on the open sets as on the closed ones.
- The candidates of BM25F were fixed. A model that would find other files was the subject of 035, 037 and 043.
- The prototype gives the scores of the binary on all 1,524 open queries, for `main` and for the four bits.
- Other jobs ran on the machine during the measurement of cost. The copy of `main` shows the noise.
- Seen on the way, not touched: the test `a_big_binary_file` failed twice in about ten runs under load. ripgrep itself drops the output of one file in 2 of 400 runs of `rg -uuu -C1`. `ng` gave the same output in all 400.

## Plan

2026-12-25, committed before any run. The threshold below did not change after the first result.

009 compared static models inside semble, where the dense model ranked chunks. In `ng` a model has another job. blink gives one
vector per file, of 256 bytes, and one per path, and both only order the 64 to 192 candidates of BM25F. Shimmer scores the
text of about 64 chunks. So the choice is made again inside recipe 043, on `main` at `a5ccddb`.

### Hypotheses

1. No published static model beats blink in this place: its two features carry little that BM25F and Shimmer do not have.
2. For the same reason a much smaller table does the same work: fewer dimensions, fewer bits, or no dense model at all.
3. Shimmer cannot be left out (it has the second largest weight), and a sparse table made from a code model can do no harm.

### Variants

| group | what |
| --- | --- |
| dense, another model | every static table on Hugging Face that is English or code, may be shipped, and fits the size class: see the survey. First with 32-bit values at its full width, which is its best case. The ones that are level or better also in a form of at most 16 MB |
| dense, smaller | blink with 192, 128, 96, 64, 32 dimensions (first ones, and principal axes of the table), with 8, 4, 2 and 1 bits |
| sparse, another model | `shimmer-multilingual`; a table built from blink-code with the published method of Shimmer |
| sparse, smaller | Shimmer without its related tokens (the diagonal) |
| both | the best dense with the best sparse |
| without blink | no file and no path vector; and Shimmer scores the words of the path instead |
| without Shimmer | no score of the text; and the cosine of the same 64 texts with the dense model instead |
| without both | |

"Tiny" means: one table lookup per token, no network that runs, at most 32 million parameters in the binary. Contextual transformers and
rerankers belong to 052 and are left out, so are the names that an agent guesses (051).

### Method

- The candidates of a query do not depend on a model, so [dump.patch](dump.patch) writes them once from the code of `main`, with the 14
  features, the texts that Shimmer reads, the texts of the files, and what the last step needs. `features.py` puts another model in the place of
  the three features `file_vec`, `path_vec` and `shimmer`. `lab/` ranks. The prototype has to give the top 10 of the
  binary before anything else is run.
- **Weights.** Every variant, the present models included, gets the same search: the weights of its own features (`file_vec`, `path_vec`,
  `shimmer`) by coordinate steps on NDCG@10 over the same factors 0 to 3 of the present weights. Each set is judged with the weights fitted on the
  other sets: `t3code`, `juju`, `otp`, `gravitino`, `velox`, and semble's dev half in five folds of repositories. So nothing is judged by weights that saw it.
  The result with the weights of today is shown next to it, and one with all 14 weights fitted.
- **Data.** Tuning only: semble's dev half (817 queries, 41 repositories), the dev half of t3code (107), `juju`, `otp`, `gravitino`, `velox` (150 each).
  `iggy`, `galaxy`, `orchard`, `flow`, and the test halves of semble and t3code are closed. They are run once, for one frozen recipe that passed on the open
  sets, and nobody reads their queries. If nothing passes, they are not run at all.
- **Measures.** NDCG@10 at file level, and at span level on the large trees. Every class. Lines in the top 5. Paired bootstrap, 95%, 10,000 draws; on semble's set repositories are drawn first,
  on the trees queries inside each tree.
- **Cost**, for what passes on accuracy, back to back with `main` and under the shared lock: wall and CPU time of a warm query, peak RSS, time of the build, size of the index and of the binary.
- semble 0.9.1 and zvec-grep 0.3.1 are run on the same open sets.

### Threshold

The baseline is `ng` as shipped, with its shipped weights. A variant passes on the open sets if A or B holds, and C.

- **A, better.** The interval of the difference is above zero at file level on semble's dev half and on the five large trees together, the span level of the trees has its
  lower bound at −.005 or higher, and no cost grows: binary at most +1 MB, index +2%, and no interval of wall time, CPU time or RSS above +3%.
- **B, as good and cheaper.** The lower bound is −.005 or higher at file level on semble's dev half, and at file and at span level on the five trees. And at least one is true: the
  binary is 10% smaller (6.7 of 67.5 MB), the index is 10% smaller, CPU or wall time of a query is 5% lower, CPU time of the build is 5% lower, RSS is 10% lower. No other cost grows as in A.
- **C, no class pays.** No class of semble's dev half (3), and no class of the trees at file or span level (6 each), has an interval that is wholly below zero.
- The licence allows shipping in a binary under MIT.

If several pass, A comes before B, then the larger gain, then the larger saving. **One** recipe is frozen and run once on the closed sets. It is confirmed if the same rule holds
there: for A, the pooled interval of the four closed trees is above zero at file level; for B, its lower bound is −.005 or higher at both levels, there and on the test halves of semble and t3code; C holds.
Otherwise the pull request has the experiment only.

### Frozen before the closed sets

blink-code-16M-int8 with four bits per value (whole numbers from -7 to 7 for up to 3.5 standard deviations of the table), Shimmer as it is, all weights
of today. It passes B and C on the open sets ([open.txt](results/open.txt), [cost.txt](results/cost.txt)). No variant passes A.
`iggy`, `galaxy`, `orchard`, `flow` and the test halves of semble and t3code follow in one run with this binary and that of `main`.

## Files

From `experiments/bench`, with `P="mise x -- uv run --with numpy --with scipy --with safetensors --with tokenizers python ../053-model-choice"`. Caches: `_cache/053`.

| file | what |
| --- | --- |
| `$P/survey.py OUT`, `cards.py OUT ID...`, `fetch.py CARDS OUT` | the list, the cards, the tables at the commit of the survey |
| `$P/common.py`, then `dump.patch` on `a5ccddb` with `ASK=dir DUMP=dir cargo test --release dump_053 -- --ignored` | the queries, and what the ranking needs to know about them |
| `$P/features.py` | the features of `ng` from the prototype against those of the binary |
| `cargo build --release --manifest-path lab/Cargo.toml` into `_cache/053/lab-target`, `$P/run.py ROUND...`, `$P/report.py ROUND...` | the variants (`dense small less sparse between both`), their fits, the tables |
| `$P/binary.py OUT open\|rest\|closed BIN...`, `$P/table.py OUT` | two binaries on a set. `closed` is a run on held-out sets |
| `$P/others.py TOOL...`, `$P/table.py binary-open others` | semble and zvec-grep on the open sets |
| `$P/cost.py ROUNDS BUILDS BIN...`, `$P/cost_others.py QUERIES` | time, memory, size |
| `four-bits.patch`, `$P/golden.py` | the change of `ng` that was not adopted, and the fixture of its tests |
