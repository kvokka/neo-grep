# bench: score any code-search tool on semble's benchmark

```bash
cd experiments/bench
mise x -- uv run bench.py sync              # once: 63 pinned repos -> experiments/_data/semble-bench (1.3 GB)
mise x -- uv run bench.py run neo-grep      # or: semble, semble-cli, ripgrep, zvec-grep, zvec-grep-short
```

The run prints NDCG@10, recall@10 and MRR@10 per repo, per language, per query category and overall, and writes
`results/<tool>-<timestamp>.json` (summary, per-repo rows, per-query rows with the top-3 paths). Filters:
`--repo NAME` and `--language LANG` (repeatable). `uv run bench.py selftest` checks the metric code.

## Data

`data/` is a copy of semble's `benchmarks/annotations/*.json` and `benchmarks/repos.json` (MIT, commit in
`data/SOURCE_COMMIT`): 1251 queries over 63 repos in 19 languages, categories semantic 703, architecture 344,
symbol 204. Each query lists `relevant` and `secondary` targets (both count, binary gain). Only 34 of 1496 targets
carry a line span; the rest are whole files, so this is a file-ranking benchmark. Each repo is indexed at its
`benchmark_root` (usually the main source dir, median ~0.7 MB).

## Metrics (same as semble's `benchmarks/metrics.py`)

- A hit covers a target if the paths are equal or one is a `/`-suffix of the other, and, when both have line spans,
  the spans overlap. A target counts once, at the rank of the first hit that covers it.
- NDCG@10 = DCG of those ranks / ideal DCG with `min(10, n_targets)` ones. recall@10 = found targets / targets.
  MRR@10 = 1 / rank of the first found target.
- Overall = mean over repos (semble's headline convention); mean over queries is printed next to it. Per language =
  mean of repo means; per category = mean over queries.

## Adapters

An adapter is `search(repo_path, query, top_k) -> [{"path", "start_line", "end_line"}, ...]`, ranked, paths relative
to `repo_path`. `start_line`/`end_line` may be `None` (the hit covers the whole file). Add one to `ADAPTERS` in
`bench.py`. An exception scores 0 for that query and is recorded in the result file.

| name | what it runs |
| --- | --- |
| `semble` | semble 0.9.1 Python API in process, one index per repo, built on the first query |
| `semble-cli` | `semble search Q PATH -k K --max-snippet-lines 0` per query (process start + index load each time) |
| `ripgrep` | floor: query words (len > 2, minus stopwords) as `rg -i -F -e w1 -e w2 ...`, files ranked by match count |
| `neo-grep` | stub: `ng search --json -k K QUERY` in the repo dir, one JSON object per line: `{"path", "start_line", "end_line", "score"}`. `NG_BIN` overrides the command (e.g. `NG_BIN="/path/to/ng"`) |
| `zvec-grep` | zvec-grep 0.3.1, one process per query (direct mode), a hit is the whole entity. Needs the install of [002](../002-zvec-grep/README.md) in `_data/zg-install` |
| `zvec-grep-short` | the same, a hit is the lines that the CLI prints. On this benchmark only 34 targets have lines, and 9 of 1251 queries score differently |

zvec-grep writes its index into the tree, so its adapters copy each repository to `_data/semble-bench-zg/` (a reflink on btrfs) and
index the benchmark root there on the first query. Use a fresh disposable checkout for a cold build.
Give simultaneous jobs separate checkouts, indexed copies and result files.

Latency in the result file (`first_ms`, `p50_ms`) is wall time per adapter call on a shared machine: use it to
compare tools run back to back, not as an absolute number.

## Reference results on this machine

| tool | NDCG@10 | recall@10 | MRR@10 |
| --- | ---: | ---: | ---: |
| `ng search`, recipe 043 | 0.8853 | 0.9719 | 0.8764 |
| `ng search`, recipe 040 | 0.8873 | 0.9719 | 0.8791 |
| `ng search`, recipe 037 | 0.8864 | 0.9719 | 0.8785 |
| `ng search`, recipe 031 | 0.8893 | 0.9711 | 0.8817 |
| `ng search`, recipe 024 | 0.8856 | 0.9703 | 0.8773 |
| semble (API) | 0.8556 | 0.9653 | 0.8374 |
| zvec-grep 0.3.1, whole entities | 0.7922 | 0.9418 | 0.7624 |
| zvec-grep 0.3.1, printed lines | 0.7858 | 0.9349 | 0.7563 |
| ripgrep floor | 0.5926 | 0.8332 | 0.5319 |

Files: `results/semble-full.json`, `results/ripgrep-full.json`, `../043-tune-gravitino-velox/results/043-semble-bench.json`, `../040-symbol-repair/results/040-semble-bench.json`, `../037-tune-otp-juju/results/037-semble-bench.json`, `../031-accuracy-ties/results/031-semble-bench.json`, `../028-recipe-024-port/results/024-semble-bench.json`,
`../029-search-cost/results/bench-zvec-grep*.json`. semble's README has 0.670 for zvec-grep: that is version 0.2.1, see
[029](../029-search-cost/README.md#why-sembles-readme-says-670).

## t3code query set (`t3.py`)

240 labeled queries with line spans and grades on one large repository
([005-t3code-evalset](../005-t3code-evalset/README.md)). Metric definitions, baselines and failure analysis:
[010-t3code-eval](../010-t3code-eval/README.md).

```bash
cd experiments/bench
mise x -- uv run t3.py sync                          # once: clone of t3code without .repos/ (T3CODE overrides the source)
NG_BIN=/path/to/ng mise x -- uv run t3.py run neo-grep   # prints the tables, writes results/t3-neo-grep-fair.json
mise x -- uv run t3.py table results/t3-*.json       # compare result files side by side
mise x -- uv run t3.py selftest
```

Tools: those of `bench.py` plus `semble-all` (code, docs and config), `ripgrep-hidden`, `zvec-grep` (a hit is the
whole entity) and `zvec-grep-short` (a hit is the lines the CLI prints). The zvec-grep adapters need the index in
`_data/t3code-zg` and the [server setup](#zvec-grep-server) below. `--scope default` runs on the real checkout, with the
vendored `.repos/`. semble needs 2.6 GB (fair) or 5 GB (default): prefix it with `flock ../_cache/heavy.lock`.
To score an in-process pipeline from Python: `t3.evaluate(search, root)` returns the per-query rows and the summary.

### zvec-grep server

Use the [0.3.1 install](../002-zvec-grep/README.md) and its model cache. On Linux, allow access to
`/proc/net/tcp` and the child’s file descriptors. The t3code adapter and the resident measurements
start `zg --server run --listen` in a private home on a random high loopback port.
The [server](https://github.com/zvec-ai/zvec-grep/blob/v0.3.1/rust/crates/zg-daemon/src/controller.rs)
records its address and query URL separately. The [client](https://github.com/zvec-ai/zvec-grep/blob/v0.3.1/rust/crates/zg-daemon/src/lib.rs)
reads that URL from the same home in server mode. Port zero is invalid. The default address in 002
remains available to other jobs. Direct mode needs no server.

The [helper](daemon.py) checks readiness, the child PID, the record and the listening socket.
It stops only its own child. A bind conflict, changed listener, failed query or failed shutdown
invalidates the run. Leave other servers and their files alone. Check the error and retry the stage
to get a new home and port. Discard partial results. The regression tests use a substitute on loopback.
Confirm the installed binary’s behavior before publishing a measurement.

### Held-out and tuning sets (`--scope juju`, `otp`, `iggy`, `galaxy`, `gravitino`, `velox`, `orchard`, `flow`)

150 queries each on juju/juju (Go) and OpenTripPlanner (Java), from [021-heldout-sets](../021-heldout-sets/README.md), and on apache/iggy (Rust) and galaxyproject/galaxy
(Python), from [025-fair-labels](../025-fair-labels/README.md), and on apache/gravitino (Java) and velox (C++), from [036-heldout-sets-2](../036-heldout-sets-2/README.md). Same metrics, tools and result format.
**`iggy` and `galaxy`: never tune on them, do not read their queries or failures, and run them once per future recipe.**
**`orchard` (OrchardCMS/OrchardCore, C#) and `flow` (flow-php/flow, PHP), 210 queries each**, from [042-heldout-sets-3](../042-heldout-sets-3/README.md), are held out too: one run per frozen recipe, and nobody reads their queries before it.
**`juju` and `otp` are tuning sets since [037](../037-tune-otp-juju/README.md), `gravitino` and `velox` since [043](../043-tune-gravitino-velox/README.md)**: their queries, labels and failures may be read.

A scope uses `queries-fair.jsonl`, the first labels plus those of the blind pools of 025 and [034](../034-blind-judging/README.md) (`by: pool-025`, `pool-034`; `gravitino` and `velox`: `pool-036`; `orchard` and `flow`: `pool-042`; `iggy`, `galaxy`, `gravitino` and `velox` also `pool-041`). `queries.jsonl` next to it has the first labels only. The stored runs `neo-grep`
and `neo-grep-020` are of recipes 017 and 020, which [028](../028-recipe-024-port/README.md) replaced; those of recipe 024 are in its `results/`, those of 031 in [031](../031-accuracy-ties/README.md)'s, those of 037 in [037](../037-tune-otp-juju/README.md)'s, those of 040 in [040](../040-symbol-repair/README.md)'s, those of the present recipe in [043](../043-tune-gravitino-velox/README.md)'s. The runs of
recipe 031 on `gravitino` and `velox` are in 036's `results/`, 037 was not run there.

```bash
mise x -- uv run t3.py sync --scope iggy                                # pinned checkout in _data/heldout/
NG_BIN=/path/to/ng mise x -- uv run t3.py run neo-grep --scope iggy     # writes results/t3-neo-grep-iggy.json
mise x -- uv run t3.py table results/t3-*-iggy.json
mise x -- uv run python ../021-heldout-sets/rescore.py                  # after a label change: scores the stored hits again
mise x -- uv run --with numpy python ../025-fair-labels/scores.py juju otp iggy galaxy   # first labels against fair ones, with the bootstrap
```

zvec-grep writes its index into the tree, so it searches a clone next to the checkout:
`git clone --no-hardlinks juju juju-zg && cd juju-zg && zg --index .` in `_data/heldout/` (with the variables of `_data/zgenv.sh`).
