# 051 — names from the calling agent

## Plan (committed before any search ran)

**Hypothesis.** `nl-code` fails because the question has no word of the code: 84 of 100 targets on the large tuning sets are not
among the candidates (037, 043). The agent that calls `ng search` is a large model. If it adds 5 to 10 names, APIs and error
texts that such code probably has, the target enters the candidates, with the same index and the same small models in `ng`.

**Names.** `names.py` asks `claude -p` once per query, without tools, project files or settings, from an empty directory. The model
sees the question and the language of the repository, not its name, paths, labels or class. Main model: Claude Opus 5.6 at low
effort, as a caller of `ng`. Prompt, model, answers, tokens and times are kept in `names/`. The owner's plan pays, and the script stops if a
call would be billed as extra usage. Answers are made once and never edited or drawn again, except after a failed call.

**Variants**

| | |
| --- | --- |
| 1 `base` | the question |
| 2 `para` | the question and a paraphrase of about the same length without names: the control for more words (five large sets) |
| 3 `line` | the question and the names in one line, the binary of `main` |
| 3g `guarded` | as 3, but no names when the question has an identifier (`fooBar`, `foo_bar`, `Foo.bar`, `Foo`-like single word) or is one word. A tool description can ask for this |
| 4 `list` | names as a list of their own with a lower weight, a prototype (`names.patch`), tuned |

For variant 4 the knobs are: the weight of the names in BM25F, in Shimmer and in the names of definitions, spelling correction of names on or off, and
the fusion of two separate result lists as an alternative without a change of the ranking. Choice: the highest file NDCG@10 on
`nl-code` among the settings without a significant loss in another class. The choice is also made with one set left out at a time, to show how much of the
gain is tuning.

**Data.** Tuning: semble's dev half, t3code's dev half, `juju`, `otp`, `gravitino`, `velox`. `nl-code`: 119 queries (19 + 4 x 25).
`iggy`, `galaxy`, `orchard`, `flow` are closed: nobody reads their queries, names, labels or failures.

**Metrics.** NDCG@10 by file and by lines, share of `nl-code` queries with a grade-2 file among the candidates, `r100L`, lines in the top 5, number of
lists that get better and worse, wall time, CPU, peak RSS, index, binary, tokens and latency of the agent. Intervals: paired bootstrap, 95%,
200,000 draws, over queries (repositories first for semble's benchmark).

**Threshold.** A recipe passes on the open sets when all of this holds:

1. `nl-code`, 119 queries, against `base`: file NDCG@10 at least +.05, and the intervals by file and by lines are above zero.
2. No other class (five of the large sets together, three of semble's dev half) has an interval below zero, by file or by lines.
3. The query costs `ng` no more than 10% wall time and CPU, and the index and the memory stay.

If several pass, the one with the better file NDCG@10 on `nl-code` is frozen, and 3 or 3g wins when 4 is not better by an interval above zero.
The frozen recipe runs once on the closed sets. It is confirmed when condition 1 holds on their 120 `nl-code` queries and condition 2 on
their other classes. Only then does the code of `ng` change. Every other result is a report without a change of `ng`.
The threshold does not move after the results.

**Checks of the result**

- Memory of public repositories: `fresh.py` finds targets that did not exist before November 2026, after the knowledge cutoff of the model. Only 22 of 119
  `nl-code` queries have one, 11 of them in t3code. So `probe.py` also draws definitions from files added after that date and as many from older files of the same
  repositories. The same model describes both in the style of `nl-code`, without names. Another call, which sees only the description and the
  language, writes the names. Memory shows as a larger gain on the old ones.
- Invented names: share of names that no file has, result by that share, and the names of another query of the same set as the worst case.
- Spelling correction: how often it replaces an unknown name by a similar known one, and the result without it.
- Other callers: Sonnet 5.6 and Haiku 5.5, and a second sample of Opus, on the 119 queries.
- Rivals in the same run with the same names in one line: semble (default and all content) and zvec-grep 0.3.1.

## Frozen recipe (committed before the closed sets were opened)

`frozen.patch` on `a5ccddb`, binary sha256 `be5c903ed825792b`: the words of the names count half in BM25F, Shimmer and the vector of the query. A
name that more than 100 chunks and 8% of all have does not count. Names are ignored when the question has an identifier. All else reads the question alone.
On the open sets it passes conditions 1 and 2 (`results/open-frozen.txt`) and 3 (`results/cost-4.txt`).
