---
type: Guide
title: Index and installation checks
description: Trace the Engineering Principles review and repeat the checks for pull request 29.
tags: [verification, indexing, installation]
---

# Index and installation checks

Use this record with the check results for the head of [pull request 29](https://github.com/kvokka/neo-grep/pull/29).
The runs below took place on Linux Arm64 on 2027-01-01. The full check has 600 seconds and each test has 300 seconds.

## Earlier review scope

The [original scope](https://github.com/kvokka/neo-grep/blob/affe84080d7e9f46c045a7dfcbd4ee13d23c6158/ROADMAP.md)
covers the whole project. In Engineering Principles, `git diff 6077f408 e6c2cd11 -- laws standards`
shows changes in ten laws and seven standards. The [project laws](../laws/README.md) stayed the same.
The installed revision matches the [record](../../.engineering-principles.toml), `e6c2cd11`.

| Area | Evidence at or before `affe840` | Later corrections |
| --- | --- | --- |
| Checks, dependencies and test budgets | [Independent documentation checks, tool pins and test limits](https://github.com/kvokka/neo-grep/commit/ca1ce3d79f5da4a5bf7ab4d7a15b25099097cb00) | [Installation checks](../../scripts/test_checks.py) compare the build instructions and pin the verification entry. |
| Configuration, commands and documentation | [Cache settings, command examples and link exceptions](https://github.com/kvokka/neo-grep/commit/9ef2d7c1259c9bd6b5f3e8e39670f8b55d4056aa) and [path precedence](https://github.com/kvokka/neo-grep/commit/affe84080d7e9f46c045a7dfcbd4ee13d23c6158) | [Writer exclusion](../../docs/index_builds.py) covers different launch directories. The [index guide](../../docs/indexes.md) keeps the original path rules. |
| Shared data, external tools and recovery | The earlier checks covered a private cache and simultaneous builds from one directory. | [Transfer recovery](https://github.com/kvokka/neo-grep/commit/5f90f0fadeece78186e62ccb69278c52c3180ebd) and [stand recovery](https://github.com/kvokka/neo-grep/commit/3c85f50de341e1b8bc884ba4f755c29e6805ee8f) now also cover [invalid files](../../scripts/test_tasks.py) and [missing access](../../scripts/test_stand.py). |
| Search results and agent calls | The earlier examples checked tool schemas and replies. | [Reference and cancellation checks](https://github.com/kvokka/neo-grep/commit/c1a5e64bdc666a8a52339738226bed7c28f77fa2) cover missing inputs, unexpected output, and child capacity. See [when cancellation takes effect](../../docs/agents.md#cancel-a-call). |

[Commit e3acce7](https://github.com/kvokka/neo-grep/commit/e3acce7ce83b434819f7ae6c3b866b78571ed199)
changed the recorded revision and nothing else. Its message reports that project checks, web documentation and shared hooks
passed on its parent `affe840`. The GitHub Actions and check run queries for that parent returned zero runs.
The available evidence lacks the original logs, totals, times, and itemized review. A later run can’t verify the earlier execution.

The [offline transcript](https://github.com/kvokka/neo-grep/blob/955ec35765e64fb5eb9cf2244bb7bfb609eb2a4e/offline-host-copy.txt)
shows version `0.1.0`, blocked outbound traffic, three searches and a matching source checksum at
`2027-01-01T11:00:17Z`. The [milestone record](https://github.com/kvokka/neo-grep/blob/45686a8a0cce3d7eb41b9ef0086b24464d0401fb/ROADMAP.md)
identifies the build as `8e6faec1`. The transcript omits the commit hash.
The [installation guide](../../docs/install.md) retains the approved entry from that revision.

## New negative checks

The available evidence lacks the original mutation logs. In a disposable copy of `c1a5e64` with both pinned models,
the following selection passed five tests and skipped 119.

```sh
mise run test -- -E 'test(search::parity::) | test(=finding_18_json_has_no_summary)'
```

Use disposable inputs each time. In [the reference data](../../tests/recipe), empty the `files` object
in `reference.json`, the `queries` array in `reference-043.json` and the object in `results-043.json`.
Empty `terms` in `experiments/017-consolidation/golden.json`. Have `ng grep` print an extra
`{"type":"summary"}` line before dispatch. All five tests failed. The [reference checks](../../src/search/parity.rs)
identified each empty collection. The [grep comparison](../../tests/exact_review.rs) showed the extra line.

Restore `reference-043.json` and remove `bm25f` from its first query. Leave every other field intact.
With `-E 'test(=search::parity::every_stage_of_a_query_matches_the_reference)'`,
one test failed at `bm25f` with a missing value. The filter skipped 123 tests.

## Installation and shared writes

Run these selections with an unprivileged account and the four [pinned files](../../scripts/fetch-models.sh) in `models/`.
To see the original failures, use a disposable checkout of `45686a8` and leave its production code unchanged.
From `ca76627`, copy `docs/index_builds.py`, `docs/test_examples.py`, and the three Python test modules for checks, tasks, and stands in `scripts/`.

```sh
mise run test:checks -- -k test_linux_build -k test_invalid_download -k test_state_access -k test_busy_state
mise run test:examples -- -k test_concurrent_build -k test_shared_
```

For the later `0600` cases, copy only [the stand tests](../../scripts/test_stand.py) from `6e88a8e` to a disposable
checkout of `9ab0358`. Run `mise run test:checks -- -k test_state_access` there and on `6e88a8e`.

| Case | Before the fix | After the fix (`ca76627` unless noted) |
| --- | --- | --- |
| Linux record | The later date failed the approved entry check. | The guide passed. Removing, duplicating or replacing the entry failed on disposable copies. |
| Successful transfer with invalid content | Missing files lacked retry guidance. Empty, truncated, and altered files replaced the destination. | All 32 combinations stopped at the affected file and passed on retry with the real pinned bytes. |
| Stand access | Modes `0300` and `0500` both gave exit 1. | Both gave 75 with retry instructions. The task preserved the other stand, data, and attributes. Retry and two cleanups passed. Contention still gave exit 1. |
| Entering the state directory | On `9ab0358`, mode `0600` on `STAND_STATE` gave exit 1. The same mode on its parent gave 75 without retry instructions. | On `6e88a8e`, all four cases gave 75 with retry instructions. Each preserved the other stand, data, and attributes. Retry and two cleanups passed. |
| Shared output | A second writer published during the first build. Automatic writers removed the temporary file. | Contenders left the files intact. Root searches used both indexes and matched searches without indexes. Interruption and a failed write preserved previous data. |

## Repeated process checks

On `ca76627`, two preliminary runs that built both Cargo profiles concurrently each had one failure.
One child never opened its pipe. One automatic build didn’t create its launch lock.
The builds exchanged the executable at `target/debug/ng`. Replacing a running server’s executable in a disposable
directory also made its next child launch fail. A third pass of ten rounds succeeded.

For a repeatable run, build once with `mise x -- cargo build --locked`. Copy `target/debug/ng` to a private
directory and set `PATH_FOR_NG` to its absolute directory. Run the two commands concurrently, each in a loop
of 20 iterations. Restrict both loops to the same two CPUs with one busy process per CPU.

```sh
mise x -- python -B -m unittest docs/test_examples.py -k test_concurrent_build -k test_shared_
mise run test -- -E 'test(=a_cancelled_call_ends_without_an_answer) | test(=an_indexed_search_replies_before_the_next_cancellation)'
```

From `12:19:21 UTC` to `12:19:51 UTC`, all 100 writer and 40 [Model Context Protocol test](../../tests/mcp.rs) executions passed.
The Rust filter skipped 122 tests per round. The writer waits at a named pipe in its private Git configuration.
The tests check that it still runs when competitors finish. The [client](../../tests/common/mod.rs) checks reply
IDs and drains output on shutdown. The server didn’t reply to cancelled queued or running calls. The server could run four new child processes.
A direct indexed answer preceded cancellation with all four slots busy.
