# 051 — names from the calling agent

**Verdict: proven and adopted.** Names from the caller raise `nl-code` on 120 closed queries from .054 to .350 by file, **+.297 [+.236, +.359]**, and from .032 to
.285 by lines, **+.254 [+.196, +.315]**. No other class loses, and `docs`, `config-error` and `cross-lang-misc` gain too. `ng search --names` and the
argument `names` of the MCP tool take them. Two limits: part of the gain is the memory that the model has of public code, and the rivals gain as much from the same names.

## Results

### Variants, open sets

`results/variants.txt`, `results/open-frozen.txt`. 119 `nl-code` queries, NDCG@10 against the question alone (.141 file, .113 lines); target in the top 10 .185, among the candidates .244.

| variant | file | span | in top 10 | among candidates | better / worse, file | classes that lose |
| --- | --- | --- | ---: | ---: | --- | --- |
| 2 paraphrase without names | +.157 [+.105, +.212] | +.115 [+.069, +.165] | .471 | .655 | 46 / 13 | config-error, symbol |
| 3 names in the line | +.310 [+.236, +.384] | +.243 [+.179, +.308] | .605 | .849 | 71 / 11 | nl-ident, config-error, symbol, semble semantic and symbol |
| 3g the same, without names when the question has an identifier | +.301 [+.228, +.376] | +.238 [+.174, +.304] | .597 | .840 | 69 / 11 | config-error (span) |
| **4 list, frozen** | **+.277 [+.215, +.341]** | **+.238 [+.180, +.298]** | .580 | .756 (prototype) | 67 / 9 | none |

- The control matters: half of the gain comes from any second wording by a large model. Names add +.152 [+.078, +.227] to it in one line, and the first form of the list +.123 [+.053, +.193].
- `r100L` of 4 on `nl-code`: +.275 [+.204, +.347]. Lines in the top 5: 91 to 96.
- semble's dev half: +.019 [+.006, +.031]. All five large sets: +.103 [+.080, +.125] by file, +.079 [+.059, +.101] by lines.
- `nl-ident` is the class to watch: -.009 [-.022, +.000], 0 lists better and 2 worse, where the question has a name that does not look like one (`Creator`). On the closed sets 3 are better and 0 worse.

### Closed sets, one run

`results/closed.txt`, 720 queries, after the commit of the recipe.

| class | file | difference | span | difference |
| --- | --- | --- | --- | --- |
| all | .510 -> .636 | +.126 [+.105, +.148] | .458 -> .567 | +.109 [+.089, +.130] |
| `nl-code` | .054 -> .350 | +.297 [+.236, +.359] | .032 -> .285 | +.254 [+.196, +.315] |
| `cross-lang-misc` | .190 -> .396 | +.206 [+.144, +.272] | .187 -> .379 | +.192 [+.129, +.257] |
| `docs` | .373 -> .513 | +.141 [+.080, +.203] | .263 -> .400 | +.137 [+.075, +.201] |
| `config-error` | .565 -> .664 | +.100 [+.050, +.152] | .466 -> .526 | +.060 [+.014, +.109] |
| `nl-ident` | .900 -> .912 | +.012 [+.000, +.029] | .823 -> .836 | +.012 [+.000, +.029] |
| `symbol` | .981 -> .981 | .000 | .976 -> .976 | .000 |

`nl-code` gains on each set: `iggy` +.250, `galaxy` +.286, `orchard` +.248, `flow` +.387 by file, all intervals above zero.

### Does the model remember the repositories?

Yes, in part. `probe.py`, 200 definitions, `results/checks.txt`:

| definitions in files | file | difference | span |
| --- | --- | --- | --- |
| added after October 2026, unknown to the model | .052 -> .290 | **+.238 [+.173, +.306]** | +.192 [+.129, +.260] |
| that existed before | .043 -> .491 | +.448 [+.370, +.526] | +.413 [+.338, +.490] |

The gap is +.210 [+.107, +.311]. The answers show it: some name classes of the repository that the question does not hint at. The gain on unknown files is still almost five times the
threshold. It is an upper bound for private code all the same: the new files follow conventions of repositories that the model knows.

### Wrong names, spelling, other callers

- 47% of the compound identifiers guessed for `nl-code` stand in the tree. The gain grows with this share, from +.177 [+.094, +.269] (1 to 34%) to +.393 [+.242, +.543] (over 67%). With none (7 queries) it is +.164 [-.014, +.342].
- Names of another query, the worst case: `docs` -.282, `config-error` -.250, `cross-lang-misc` -.157, `nl-code` -.097, all proven; `nl-ident` and `symbol` ties, since the guard drops the names. In one line without the guard the loss is up to -.80.
- Spelling correction of names changes the score of 1 list of 707, for the worse. It is off: an unknown name is a wrong guess, not a typo.
- `nl-code` by caller, file: Opus 5.6 +.277 [+.215, +.341], a second sample +.289 [+.229, +.352], Sonnet 5.6 +.176 [+.130, +.224], Haiku 5.5 +.112 [+.064, +.161].

### Cost

- `ng`, 20 rounds in turn. `velox`, `juju`, `t3code` on a quiet machine (`results/cost-4.txt`): wall time +1% to +3%, CPU +1% to +1.5%, peak RSS within 1 MB. `otp` had a disturbance at the end of both runs: wall time -3% and +1%, CPU 0 and +1%
  (`cost-4.txt`, `cost-5.txt`). `gravitino` got no quiet run with the frozen binary: under load -2% and +1% CPU (`cost-5.txt`), and the heavier form before it took +0.3% in a quieter one (`cost-2.txt`). Without names the output and the cost are as before. Index format and size are the same, the binary has the same size (67.5 MB).
- Two earlier forms of the recipe failed condition 3 on `velox`, +12% (`cost-1.txt`) and +16% wall time (`cost-2.txt`), before the closed sets were opened: the lists of the guessed words are read one after another. Exact forms and joints of the guesses went, and so did words in more than 8% of the chunks. The accuracy stayed.
  `cost-3.txt` was measured under load. In `cost-4.txt` another job ran at the lowest priority, and jobs of normal priority used less than 15% of the machine.
- The caller: median 88 tokens for the names (95% of all: 260), 2.3 s for a separate call with its start. In a tool call only the tokens are added.

### Rivals with the same names

They get the names in one line, their only input. `results/rivals-open.txt`, `results/rivals-closed.txt`; zvec-grep counts with whole entities, its better form.

| closed sets, with names, file | `ng` | semble | semble all content | zvec-grep | `ng` minus the best |
| --- | ---: | ---: | ---: | ---: | --- |
| all, 720 queries | .636 | .417 | .487 | .535 | +.101 [+.079, +.123] won |
| `nl-code` | .350 | .311 | .315 | .334 | +.016 [-.030, +.061] **tie** |
| `docs` | .513 | .093 | .409 | .447 | +.066 [+.004, +.128] won |
| `config-error` | .664 | .425 | .485 | .536 | +.128 [+.081, +.177] won |
| `cross-lang-misc` | .396 | .232 | .249 | .292 | +.104 [+.037, +.172] won |
| `nl-ident` | .912 | .703 | .721 | .781 | +.131 [+.084, +.180] won |
| `symbol` | .981 | .740 | .746 | .820 | +.161 [+.113, +.212] won |

By lines `ng` wins the same classes, and `nl-code` is a tie (-.007 [-.049, +.035]). Without names all four tools are near zero there (.054, .039, .049, .053). So names are no advantage of `ng` on `nl-code`: any
tool gains +.27 to +.28 from them. The advantage is that `ng` loses nothing elsewhere, while semble and zvec-grep lose symbols (on the open sets -.067 to -.077 by file). The results of the rivals and of `ng` with names were not judged by a pool, so all are lower bounds.
On the open sets `nl-code` with names is a tie too, +.045 [-.006, +.095]. One process per query on `juju` under load, 10 queries: `ng` 24 ms, semble 2.8 s and 650 MB, zvec-grep 2.3 s and 475 MB, about the same with and without names (`cost-rivals.txt`).
`zg --index` reports a failure for three files of `galaxy` and four of `flow` that are not UTF-8. The others are indexed, and those are searched.

### Does an agent fill the argument?

`ng mcp` with the final description, four questions on t3code to Opus 5.6, Sonnet 5.6 and Haiku 5.5: all three gave names for the three questions in plain words. For the question with an identifier Opus and Sonnet left them out, and Haiku gave some, which the guard drops. A smoke test, not a measurement.

## Lessons

- Give a query expansion a control of the same length without the idea. A paraphrase alone brought half of the gain.
- Test memory with files younger than the model. It doubled the gain here.
- Guesses belong in their own list. In the question they change what it asks: the gate, quoted messages and names stop to work.
- Check the cost on the tree with the fewest files. There the lists are the longest part of the query.
- Not tried: a paraphrase next to the names, and names for a second search after a poor first one.

## Reproduce

`names.patch` is the prototype with the knobs of `tune.py`, `frozen.patch` the recipe as it ran on the closed sets; both apply to `a5ccddb`. From `experiments/bench`, with the binaries in `_cache/`
as `ng-main`, `ng-proto` and `ng-frozen`: `names.py`, `lab.py`, `tune.py`, `checks.py`, `cost.py`, `closed.py`, `rivals.py` have their commands on top. The answers for the closed sets are packed, so that no search shows them.
Machine: aarch64 Linux (OrbStack), 9 cores, 11 GB, shared with two other experiments, 2026-12-25 and 26. Claude Code 2.1.355. Measure again after a change of the ranking, of the prompt or of the description of the tool.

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
On the open sets it passes conditions 1 and 2 (`results/open-frozen.txt`) and 3 (`results/cost-4.txt`; when this was committed, that file had no run of `gravitino`, which `cost-3.txt` has under load).
