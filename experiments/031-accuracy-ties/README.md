# 031: the ties of recipe 024

Four results were not won: `otp`, `iggy` at span level, the class `nl-code`, and symbol queries on semble's benchmark. Two changes were kept. Both act after the files are ranked and need no new index data.

1. **A symbol query shows the definition first.** A class comes before its constructors, and the file that defines the symbol before the files that use it.
2. **The n-th result shows up to 40 / n lines**: the chunk grows by its neighbours.

| tie | 024 | 031 | 031 minus the best other tool | |
| --- | ---: | ---: | --- | --- |
| `iggy`, span NDCG@10 | .408 | **.419** | **+.044 [+.006, +.085]** zvec-grep | **won** |
| semble's symbol queries, NDCG@10 | .950 | **.968** | +.012 [-.007, +.032] semble (.956) | **tie**, now ahead; +.018 [+.005, +.034] over 024 |
| `otp`, file | .518 | .521 | +.031 [-.000, +.063] semble, all content | **tie** |
| `otp`, span | .452 | .466 | +.012 [-.025, +.048] zvec-grep | **tie** |
| `nl-code`, 100 held-out queries, file / span | .076 / .051 | .076 / .051 | -.016 [-.059, +.024] / -.012 [-.048, +.020] zvec-grep | **tie**, nothing gained |

**The price of the second change is output.** The top 5 has 92 lines instead of 64 on the held-out sets and 89 instead of 57 on t3code (semble with all content: 116 and 74, zvec-grep's entities: 362 and 804).
On t3code the median answer with `-k 10` has 29% more bytes. **The accuracy per line did not get better**: `r100L`, the span recall in the first 100 returned lines, rose on the tuning half (.794 to .817), but not on the
other half of t3code (.700 to .699) and not on the held-out sets (.479 to .472, -.007 [-.017, +.003]). On `otp` it fell by .019 [-.038, -.001]. What the lines buy is `cov5`, the share of the answer that the top 5
contains: .362 to .403 (+.042 [+.031, +.054]). `CONTEXT = 0` in `recipe.rs` switches this change off alone.

A hit is one shared line, so longer results can only gain NDCG at span level. Read the span gain with that in mind.

## All sets

Frozen as commit `53a3ab8`, then one run per set. Paired bootstrap, 10,000 draws; on semble's benchmark repositories are drawn first. Every table, with all classes: [decision.txt](results/decision.txt).

| NDCG@10 | 024 | 031 | 031 - 024 | 031 - the best other |
| --- | ---: | ---: | --- | --- |
| semble's benchmark, all 63 | .8856 | **.8893** | +.0037 [+.001, +.008] | +.034 [+.016, +.052] semble |
| dev, 41 | .8906 | .8955 | +.0048 [+.001, +.011] | +.029 [+.009, +.051] semble |
| test, 22 | .8762 | .8778 | +.0017 [-.002, +.006] | +.042 [+.011, +.075] semble |
| t3code, file / span | .800 / .707 | **.801 / .738** | +.000 [+.000, +.001] / +.031 [+.018, +.046] | +.154 [+.120, +.188] / +.170 [+.127, +.214] |
| t3code, dev | .828 / .753 | .828 / .788 | .000 / +.036 [+.017, +.058] | +.170 [+.116, +.229] / +.222 [+.161, +.284] |
| t3code, test | .778 / .671 | .779 / .698 | +.000 [+.000, +.001] / +.027 [+.010, +.048] | +.132 [+.089, +.175] / +.128 [+.071, +.187] |
| `juju` | .539 / .486 | **.543 / .499** | +.004 [+.001, +.006] / +.013 [+.004, +.026] | +.088 [+.045, +.132] / +.119 [+.075, +.163] |
| `otp` | .518 / .452 | **.521 / .466** | +.003 [+.001, +.004] / +.013 [+.004, +.026] | +.031 [-.000, +.063] / +.012 [-.025, +.048] |
| `iggy` | .461 / .408 | **.461 / .419** | +.001 [+.000, +.002] / +.011 [+.002, +.027] | +.038 [+.003, +.078] / +.044 [+.006, +.085] |
| `galaxy` | .502 / .437 | **.503 / .450** | +.001 [+.000, +.003] / +.013 [+.002, +.026] | +.088 [+.041, +.138] / +.098 [+.051, +.146] |
| all 600 held out | .505 / .446 | **.507 / .458** | +.002 [+.001, +.003] / +.013 [+.007, +.019] | +.066 [+.045, +.087] / +.068 [+.047, +.090] |

- No class of any set has a lower file or span NDCG@10 than with 024.
- By class over the 600 queries, 031 minus the best other at span level: config-error +.082, cross-lang-misc +.083, nl-ident +.125, symbol +.043 [+.008, +.082], docs +.064 [+.004, +.127] (with 024 a tie), nl-code -.012.
- **Still a proven loss on one set: `otp` symbols at span level**, .953 against zvec-grep's .995, -.042 [-.089, -.003].
- **Unjudged results.** 77 of the 3,000 in the held-out top 5 share no line with a label or a judged candidate (024: 18): `juju` 24, `otp` 18, `iggy` 16, `galaxy` 19. They are in [unjudged.jsonl](unjudged.jsonl), not
  labelled here. They count as wrong, so the held-out numbers are a lower bound. A result that touches a judged place only with its context counts as judged.
- No query of a held-out set was read. Only the aggregates above were.

What each part gives, all queries of the two benchmarks (`variants.py parts`):

| | semble's benchmark | its symbol queries | t3code span | lines top 5 |
| --- | --- | --- | --- | ---: |
| first definition first | +.0011 [+.000, +.004] | +.007 [+.000, +.018] | .000 | 57 |
| + `DEFINES` | +.0020 [-.000, +.006] | +.013 [+.001, +.027] | .000 | 57 |
| + `NAMED` | +.0029 [-.000, +.007] | +.018 [+.004, +.034] | .000 | 57 |
| context alone | +.0009 [+.000, +.002] | +.000 | +.031 [+.018, +.046] | 89 |

## The recipe as a diff against 024

```
share(chunk)  = BM25F share of the file's best chunk, as before
              + 2 if it has the first definition of a wanted name in the file, + 1 for a later one of the same name     (was: + 1 for all)
if the whole query is one symbol (SYMBOL of 017), for a file that defines it:
  value(file) += NAMED = 1     if the file is called like the symbol, in any case
  the best chunk of the file   += DEFINES = 3; further chunks do not get it
result n (from 1): the chunk, plus the neighbour that makes the smaller range, while the range has at most CONTEXT / n = 40 / n lines
                   A chunk that an earlier result shows is skipped. No line is shown twice.
```

[lab.py](lab.py) is the prototype. `lab.py same`: the binary gives its top 10 on **1,491 of 1,491 queries**, and lab.py with the settings of 024 gives that of the old binary on 1,491 of 1,491.
`tests/recipe/reference-031.json` is checked by `cargo test`; the results of a query were not compared there before.

**Cost**, t3code, 240 queries in random order, both binaries next to each other ([cost.py](cost.py)), median (p95):

| | 024 | 031 |
| --- | ---: | ---: |
| wall, quiet, 1 round | 7.29 ms (10.30) | 7.32 ms (10.34) |
| wall, load 9 to 11, 5 rounds | 14.99 (25.91) | 15.18 (25.64) |
| again, 5 rounds | 17.70 (27.93) | 17.60 (27.62) |
| CPU, the same three runs | 18.10, 20.20, 20.10 ms | 18.11, 20.19, 20.02 ms |
| peak RSS, files copied the same way | 31.7 MB | 32.0 MB |
| printed, `-k 10` | 5.9 KB | 7.6 KB |

RSS differs by 2 MB between two copies of one binary, by how the file lies in the page cache. Compare copies made the same way.

## Causes

**Symbols.** On the 135 dev queries 024 was behind semble on 13:

| cause | queries | example |
| --- | ---: | --- |
| a constructor has the name of its class, and all definitions of a name counted the same | 2 | `ObjectMapper`: lines 291 to 302 came first, the class is at 93 |
| a user of the symbol before a file that defines it | 2 | `PreparedRequest`: `sessions.py` before `models.py` |
| a partial class in many files | 2 | `SqlMapper`: 27 files, `SqlMapper.DontMap.cs` (11 lines) before `SqlMapper.cs` |
| two files define it, the label has one | 1 | `basic_format_args`: `args.h` before `base.h` |
| the label is not a definition of the name | 4 | `Router` -> `mux.go`, `ZodType` -> the file with `$ZodType`, `FromRequest` is defined outside of the benchmark's root |
| not a symbol, but a phrase | 2 | "node version manager nvm integration" |

The first cause is the largest in real use. A new probe, `again` (a name that its own file defines more than once, the answer is the first definition): span .750 -> .962 on t3code (238 queries), .788 -> .998 on semble's dev repositories (382).

**Span.** The label is usually not in the rest of the definition that the result is a part of. It is in the next chunk: the function below a type, the paragraph below a heading, the statement after the first line of a file.

**`nl-code`.** On the t3code dev half 6 of 19 queries have no target among the candidates, 1 has it behind rank 10, 12 have it in the first 5. In the other five classes no query lacks its target. So the words are missing, not the order.

**`otp`.** Not diagnosed query by query, to keep the set. By class: config-error and nl-ident are ahead of zvec-grep at span level; symbol (-.042), nl-code (-.031) and docs (-.023) are behind.
zvec-grep returns 399 lines in the top 5 there and has .377 at the lines it prints. The interval is ±.037 wide, so a win needs +.037, three times what 031 gains.

## Methods

Tuning halves: 41 repositories of semble, 107 queries of t3code, 8,470 probes (those of 024 and `again`). "Probes" is t3code / semble's repositories, span NDCG@10.

### What a result shows

t3code, change of span NDCG@10 against 024 (.7525, r100L .794, 55 lines in the top 5):

| method | span | r100L | cov5 | lines | |
| --- | --- | ---: | ---: | ---: | --- |
| **the whole definition**, if it has at most 30, 60, 120 lines | .000, .000, +.002 [+.000, +.005] | .784, .773, .752 | .726, .765, .774 | 63, 76, 115 | **rejected**: more lines, no new answers |
| the same for the first result only, 120 lines | .000 | .794 | .744 | 65 | rejected |
| neighbours up to 15, 20, 30 lines for every result | +.019, +.026, +.042 | .805, .799, .773 | .748, .755, .791 | 71, 85, 122 | worse per line than by rank |
| the same, but not for a whole definition | +.005, +.008, +.013 | .794, .782, .776 | .737, .741, .763 | 64, 72, 94 | rejected: misses most of the gain |
| neighbours for the first result only, 40 lines | +.027 | .806 | .756 | 79 | |
| 20 / n, 30 / n | +.017, +.029 | .809, .808 | .735, .756 | 64, 75 | |
| **40 / n** | **+.036 [+.017, +.058]** | **.817** | .771 | **88** | **kept**: the best r100L with the fewest lines |
| 60 / n, 80 / n | +.045, +.048 | .817, .778 | .804, .821 | 116, 146 | |
| which neighbour: smaller, next, better BM25F, same header | +.036, +.027, +.036, +.036 | .817, .803, .817, .817 | | 88 to 89 | no difference, the simplest kept |
| `GAP` 4, 5, 6 with context | +.027, +.026, +.024 | .806, .798, .795 | | 87 | rejected; semble +.002 to +.003 |

### Symbols

| method | semble's symbols, dev (.9336) | probes: `again` | `dup` | `name` | |
| --- | --- | --- | --- | --- | --- |
| first definition first | +.010 [+.000, +.027] | +.201 / +.195 | .000 / -.002 | .000 | **kept** |
| + `DEFINES` 3 for the best chunk | +.016 [+.002, +.035] | +.212 / +.210 | +.035 / +.013 | +.006 / +.008 | **kept**; 2 to 5 give symbols the same within .001 |
| + for every chunk that defines it | the same | +.212 / +.210 | +.027 / +.025 | the same | rejected: overloads push other files down, no net gain |
| + for the file, all its chunks, with `NAMED` 2 | +.021 against +.024 | +.212 / +.210 | +.025 / +.015 | the same | rejected: `basic_format_args` gets three chunks of one file |
| + `NAMED` 1 | +.024 [+.007, +.046] | the same | +.035 / +.013 | the same | **kept**; 2 is the same |
| the gate of 024 open if several files define the symbol | +.011 alone, .000 on top of `NAMED` | .000 | -.013 / -.011 | .000 | rejected, `NAMED` does it without the loss |
| `DEFINES` for a name inside a sentence: 1, 2, 3 | semantic -.000, -.003, -.005 | | | `name+` +.002 to +.009 | rejected |
| **one lowercase word is a symbol too** (`between`, `inject`) | .000, no labelled query moves | | +.036 / +.040 | .000 / +.016 | **parked**: the probes are drawn from definitions, so they prove nothing here. Needs labelled queries of one plain word |

020 found no gain in "exact type" and "file named after the symbol". Its gate was open on these queries, and it judged the whole benchmark. With 024 the gate is shut on symbols, so here they do gain.

### `nl-code`

For queries of 6 or more words without a name, each of `bm`, `dens`, `shimmer`, `file_vec`, `def_name`, `is_test` at .5, 1.5 and 2 times its weight, and two pairs (`variants.py nl`): **no interval above zero on `nl-code`**. The best is
`is_test` x 2, +.019 [+.000, +.058], one query. `file_vec` x 2 loses .033. The weights are where they should be, and the missing targets need words that the query does not have. 017 already found that a dense list adds .001
end to end. Not tried: anything with a model that is not bundled.

## Files

From `experiments/bench`, with `P="mise x -- uv run --with numpy python ../031-accuracy-ties"`.

| file | what |
| --- | --- |
| `ask.py`, `dump.patch` | the queries and the probes, and the test that dumps all candidates of `ng` before the gate into `_cache/031`. The patch is for commit `34ffcb9` |
| `$P/lab.py same [024]` | prototype against binary (`NG_BIN`); `golden ../../tests/recipe/reference-031.json` writes the fixture |
| `$P/context.py`, `$P/variants.py symbol`, `nl`, `parts` | the tables of methods |
| `$P/decide.py` | [decision.txt](results/decision.txt) and [unjudged.jsonl](unjudged.jsonl) from the stored runs |
| `cost.py ROUNDS BIN...` | time, memory and output of binaries next to each other |
