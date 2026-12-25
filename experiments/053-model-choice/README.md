# 053: are blink-code-16M-int8 and Shimmer still the right models for `ng search`?

2026-12-25. Plan, committed before any run. The threshold below does not change after the first result.

009 compared static models inside semble, where the dense model ranked chunks. In `ng` a model has another job. blink gives one
vector per file, of 256 bytes, and one per path, and both only order the 64 to 192 candidates of BM25F. Shimmer scores the
text of about 64 chunks. So the choice is made again inside recipe 043, on `main` at `a5ccddb`.

## Hypotheses

1. No published static model beats blink in this place: its two features carry little that BM25F and Shimmer do not have.
2. For the same reason a much smaller table does the same work: fewer dimensions, fewer bits, or no dense model at all.
3. Shimmer cannot be left out (it has the second largest weight), and a sparse table made from a code model can do no harm.

## Variants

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

## Method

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

## Threshold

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

## Frozen before the closed sets

blink-code-16M-int8 with four bits per value (whole numbers from -7 to 7 for up to 3.5 standard deviations of the table), Shimmer as it is, all weights
of today. It passes B and C on the open sets ([open.txt](results/open.txt), [cost.txt](results/cost.txt)). No variant passes A.
`iggy`, `galaxy`, `orchard`, `flow` and the test halves of semble and t3code follow in one run with this binary and that of `main`.
