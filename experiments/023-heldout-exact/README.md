# 023 — exact and structural search on the held-out repositories

Question: do the results of 003, 015 and 018 hold on repositories that nothing was tuned or debugged on?

Corpora: `juju` (Go, 9,670 files) and OpenTripPlanner (Java, 5,534 files) at the commits pinned in 021, with the 30
ripgrep checks and 15 ast-grep checks per repository that 021 wrote before any `ng` run on these trees.

Run: `ng index --only text` in each repository, then `python3 run.py <ng binary>`. It runs ripgrep 16 and `ng grep`,
ast-grep 0.51 and `ng ast` with the same arguments, three times each, keeps the fastest run, compares the sorted
output lines (grep) or the sorted match ranges (ast). Machine load during the run: 2 to 3 on 9 cores.

| | same output | wall lower | CPU lower | total wall | total CPU |
| --- | --- | --- | --- | --- | --- |
| `ng grep` against ripgrep, 60 checks | 60 | 59 | 59 | 618 to 216 ms | 1505 to 404 ms |
| `ng ast` against ast-grep, 30 checks | 30 | 30 | 29 | 6091 to 2226 ms | 51174 to 16749 ms |

Per check: `results.tsv`.

What the first run found: two checks name one file (`doc/user/Changelog.md`, `pom.xml`), and there `ng grep` took
6.5 ms against 1.6 ms. It opened the index, which a named file never uses, and started a walker thread with its own
searcher per core for one file. Fix: named files skip the index, and the walk uses as many threads as there are named
files. After it: 1.7 against 1.6 ms and 3.2 against 3.1 ms (40 runs each, back to back): the same engine doing the
same work, so a tie. One of the two still counts as "not lower" in the table.

Not covered: memory (the script does not record it), flags beyond those the 60 checks use, rule files for `ng ast`.

On `iggy` (Rust) and `galaxy` (Python), the sets of 025, `run.py <ng binary> iggy galaxy`: output equal on 60 of 60 and 30 of 30. Numbers: [025](../025-fair-labels/README.md#exact-and-structural-search).

On `gravitino` (Java) and `velox` (C++), the sets of 036: output equal on 60 of 60 and 30 of 30, `ng ast` uses more CPU than ast-grep on `velox`. `run.py` also records peak RSS since then. Numbers: [036](../036-heldout-sets-2/README.md#exact-and-structural-search).

On `orchard` (C#) and `flow` (PHP), the sets of 042: output equal on 60 of 60 and 30 of 30, `ng ast` is slower than ast-grep on one C# check. Numbers: [042](../042-heldout-sets-3/README.md#exact-and-structural-search).
