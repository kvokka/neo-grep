---
type: Guide
title: Index and installation checks
description: Trace the Engineering Principles review and repeat the checks for pull request 29.
tags: [verification, indexing, installation]
---

# Index and installation checks

Use this record with the check results for the head of [pull request 29](https://github.com/kvokka/neo-grep/pull/29).
For each result, check the revision before comparing runs.

## Linux installation records

The [Linux run](https://github.com/kvokka/neo-grep/blob/39f7611a44732876acc0aeb6248c938061361eb0/installation-time.txt)
on [d4011d8](https://github.com/kvokka/neo-grep/commit/d4011d8efc9ac510244b14377b6bc48840c05283)
finished at `2027-01-01T14:41:11Z` on version `0.1.0`.
It confirms the offline answers and source checksum. The effective configuration and executable paths remain open.
Keep the [installation record](../../docs/install.md) until a fresh run verifies the complete procedure.

1. In the checkout, `git rev-parse HEAD` returned the full candidate hash. The `61/61` result from `mise install`
   doesn’t identify the configuration sources or show that the selections match the 19 project tools.
   The first download attempt reported missing curl. The operator interrupted a slow transfer and ran
   `mise run fetch-models` again. The [download task](../../scripts/fetch-models.sh) checks the two models
   and their tokenizers using four pinned digests.
2. `mise x -- cargo build --locked --release` finished in three minutes and 18 seconds. The release printed `ng 0.1.0`.
   The transcript omits the absolute paths. Matching versions alone can’t identify a binary.
3. The host denied `unshare`. The operator used the printed nono command with the default profile and
   `--block-net`. The launcher reported `net  outbound blocked` and the isolated shell opened.
   It printed `ng 0.1.0` and ran the [first search](../../docs/first-search.md) checks.
4. Exact search found the comment and call on lines 2 and 3. Structural search matched the call at
   `shop.rs:3:5: charge(order)`. Semantic search returned `shop.rs:1-4` with the full function.
   `sha256sum -c -` compared the file with its original digest and printed `shop.rs: OK`.
   The block then printed the candidate, version, and Coordinated Universal Time (UTC).

In a separate [shared index run](https://github.com/kvokka/neo-grep/blob/39f7611a44732876acc0aeb6248c938061361eb0/shared-index.txt)
on the same candidate, writers ran in sibling directories. The second writer reported a busy index and exited 0
while the first still held the lock. The earlier index kept inode `428750002` and its contents.
The first writer exited 0 and replaced it with inode `428750007`.
With `NG_AUTO_INDEX=0`, the root trace showed `candidates`. With `NG_NO_INDEX=1`, the walk returned the same
nonempty match. The checks compared the replacement and the source byte for byte after each query.

### Earlier installations

- The [host copy](https://github.com/kvokka/neo-grep/blob/955ec35765e64fb5eb9cf2244bb7bfb609eb2a4e/offline-host-copy.txt)
  ran version `0.1.0` with outbound traffic blocked. All three searches passed, and the source checksum matched.
  The run ended at `2027-01-01T11:00:17Z`. The transcript omits the build and commit hash.
  The [supervisor on issue 27](https://github.com/kvokka/neo-grep/issues/27) and the
  [milestone record](https://github.com/kvokka/neo-grep/blob/45686a8a0cce3d7eb41b9ef0086b24464d0401fb/ROADMAP.md)
  identify the revision as `8e6faec`.
- [Commit ca76627](https://github.com/kvokka/neo-grep/commit/ca766271652296bc9d52501a38b56f2b9e8cfd5e)
  made `sha256sum` a prerequisite. The task checks each of the four downloads before replacing its file.
  The [retry instructions](../../docs/install.md#retry-a-download) changed with it.
- The [run on 73d74b7](https://github.com/kvokka/neo-grep/blob/c8f9ddaf2208bd1fde452bcb8921a9052a45c13d/model-install.txt)
  passed the revised installation, locked build, and offline searches. It lacks a completion time.
  The time from the host copy belongs to that earlier run alone.

### Verification and resume checks

Run `mise run test:checks -- -k test_linux_build -k test_home_build -k test_profile -k test_reuse_and_shutdown`.
Use a disposable copy for each change. On `3ef6cae`, the old check accepted the December record
after the first instruction if it still came before the shell block.

- On `a264a12`, `test_linux_build` accepted the January record. It failed without the line, with a second copy
  at the end, inside an HTML comment, after the first instruction, or after the first shell command.
  It also failed with `2026-12-31T13:43:18Z`, with `12` seconds in place of `11`, or with version `0.1.1`.
- On `e2563f0`, the same check accepted the prior record. It rejected a missing entry, a duplicate
  and a timestamp with `19` seconds in place of `18`.
- Removing `--locked` from the README alone passed the old check and failed on `a264a12`.
  The check now requires the same build in the README and the guide. The [site check](../../docs/check_install.py) compares the first shell block
  with the home page. `test_profile` checks the commands that the stand prints.
- On `a264a12`, a second shell started at the stand root without the release on `PATH` or a value for
  `$python`. The revised `test_reuse_and_shutdown` failed on those instructions.
  On `11da9be` it passed. The operator now sees where to check the candidate and repeat the shell setup.
  A reused stand still can’t verify a clean installation.

## Project review

The [project scope](https://github.com/kvokka/neo-grep/blob/affe84080d7e9f46c045a7dfcbd4ee13d23c6158/ROADMAP.md)
identifies the target. The [old record](https://github.com/kvokka/neo-grep/blob/affe84080d7e9f46c045a7dfcbd4ee13d23c6158/.engineering-principles.toml)
at `affe840` names `6077f40866279a3433fc75ae4cef91c192e58c26`.
Its child [e3acce7](https://github.com/kvokka/neo-grep/commit/e3acce7ce83b434819f7ae6c3b866b78571ed199)
changed the [record](../../.engineering-principles.toml).
The installed plugin’s `git rev-parse HEAD` matches it at `e6c2cd11e69bfeff036a497b73de03359f2cf5a6`.
For the project changes, run `git diff --stat affe840 11da9be` in neo-grep.
The [project laws](../laws/README.md) stayed the same.

In Engineering Principles, compare the two revisions with
`git diff 6077f408 e6c2cd11 -- laws standards config docs hooks/session mise.toml`.
The review covers ten laws and seven standards.

| Scope | Application to neo-grep |
| --- | --- |
| `common.md`, `verification.md`, `agent-briefs.md` | Reviewers check delegated evidence and investigate independent failures with the original logs. The [results by revision](#results-by-revision) distinguish a compiler failure from missing evidence. [Link exceptions](../../lychee.toml) give reasons for machine inputs and local assets. Reader links stay in scope. |
| `configuration.md`, `mise.md`, `tasks.toml` | [Project settings](../../mise.toml) preserve caller budgets and include the [tasks](../../tasks.toml) that [CI](../../.github/workflows/checks.yml) calls directly. The stand pairs `stand:up` with `stand:down`. [Stand tests](../../scripts/test_stand.py) expect exit 75 and recovery advice for missing prerequisites. The optional `worktree:setup`, `stand:build`, and `stand:e2e` tasks don’t apply. |
| `development.md`, `integrations.md` | [Transfer tests](../../scripts/test_tasks.py) cover missing tools, interruption, validation before replacement, and retry. [Writer tests](../../docs/index_builds.py) cover competing processes, failed writes, and preservation of existing files. |
| `tests.md` | The [Rust runner](../../scripts/test.py) and [Python runner](../../docs/test_examples.py) shuffle by seed and enforce the per-test budget. The [process checks](#repeated-process-checks) cover concurrency under load. |
| `documentation.md`, `writing.md`, `product-docs.md`, `readmes.md` | The [introduction](../../README.md) leads to the [user guides](../../docs/README.md). [Engineering](../README.md) keeps review evidence separate. The [settings reference](../../docs/indexes.md#environment-variables) gives defaults, precedence and the effects of empty values and `0`. |
| `writing-laws.md` | The [code rules](../laws/code.md) state the limits. The [agent instructions](../../AGENTS.md#linux-installation-checks) point to the installation guide for the procedure. |
| `owner.md`, `standards/README.md`, removed `t3-workflows.md` | The agent client handles preset headers. Workflows use [mise tasks](../../tasks.toml) under the shared task catalog. The project has no `t3.json` or local presets. |
| `config/presets.toml` | The comment on the default preset changed. The default `interactive` runs documentation checks, as do `coder` and `writer`. The fixed `utility` preset has none. The [project record](../../.engineering-principles.toml) doesn’t override the preset. |

### Shared checks

The plugin and [project tools](../../mise.toml) pin `kvokka/gh-workflows` at `v0.1.0`.
[Renovate](../../renovate.json) extends its preset.
[`test_shared_pins`](../../scripts/test_checks.py) compares the lock, release, and workflow tags.
The [commit hooks](../../hk.pkl) run `check-markers` and `check-file-lines`.
Edits to installation inputs trigger the project checks. Edits to writer tests trigger the examples.
The [hook workflow](../../.github/workflows/git-hooks.yml) checks all files.
The [documentation workflow](../../.github/workflows/laws-and-docs.yml) runs `check-docs`
and calls `report-laws` and `report-vulnerabilities` for the pull request. Vulnerabilities remain advisory.
The [trusted users list](../trusted-users.toml) limits whose comments automation can pass to agents.

The [owner’s limits](../laws/code.md#checks) permit 300 seconds per test and 600 seconds for the full check.
`mise run check` includes formatting, Clippy, dependency and command checks, Rust tests and `test:checks`.
[Documentation checks](../../docs/README.md#build-and-preview) cover examples, generated pages, prose, and links.

The [project scope](../laws/documentation.md) includes published [measurements](../../BENCHMARKS.md).
Vale leaves the experiment archive and test fixtures alone. The [experiment rules](../laws/experiments.md)
apply to new measurements. This review reuses the existing results.
The [manifest](../../Cargo.toml) sets `unsafe_code = "forbid"`. The [model pins](../../scripts/fetch-models.sh) stay in place,
and the [model size limit](../laws/code.md) remains.

### Product contracts since affe840

| Area | What reviewers can check |
| --- | --- |
| Search | [Exact search](../../tests/oracle.rs) compares output and exit codes with ripgrep. [Structural search](../../tests/ast.rs) compares with ast-grep and refuses rewrites. [Semantic references](../../src/search/parity.rs) check ranking stages and reject missing data. [Index tests](../../tests/search_index.rs) compare memory and disk after edits or damage. |
| Indexes and user data | [Writer exclusion](../../ARCHITECTURE.md#the-index-and-its-freshness) now covers a common root even when launch locks differ. [Build tests](../../docs/index_builds.py) check interruption and publication. [Cache examples](../../docs/test_examples.py) check private permissions and where unset, empty and relative paths put locks and indexes. See [private cache setup](../../docs/indexes.md#choose-a-private-cache). |
| Command line | [Reference tests](../../src/reference.rs) compare help with the exported command tree and parse examples. [Output checks](../../tests/exact_review.rs) cover errors and extra JSON events. See [commands and exit codes](../../docs/commands.md). |
| Model Context Protocol | [Protocol tests](../../tests/mcp.rs) check versions, tool schemas, replies with the same results as the command line, cancellation, and capacity. The [Linux test](../../tests/search_index.rs) checks the limit of three resident scopes, counting the hidden setting. A [resident search](../../docs/agents.md#cancel-a-call) answers before the server reads the next cancellation. |
| Installation | The [project checks](../../scripts/test_checks.py) cover the guide, audit directory protection, host launch failures, and the home page. [Stand recovery](../../scripts/test_stand.py) checks permissions, interrupted setup, cleanup, and preservation of other stands. See the [download recovery steps](../../docs/install.md#retry-a-download). |

## Earlier review scope

The project checks below ran on Linux Arm64 on 2027-01-01.

| Area | Evidence at or before `affe840` | Later corrections |
| --- | --- | --- |
| Checks, dependencies and test budgets | [Independent documentation checks, tool pins and test limits](https://github.com/kvokka/neo-grep/commit/ca1ce3d79f5da4a5bf7ab4d7a15b25099097cb00) | [Installation checks](../../scripts/test_checks.py) compare the build instructions and pin the verification entry. |
| Configuration, commands and documentation | [Cache settings, command examples and link exceptions](https://github.com/kvokka/neo-grep/commit/9ef2d7c1259c9bd6b5f3e8e39670f8b55d4056aa) and [path precedence](https://github.com/kvokka/neo-grep/commit/affe84080d7e9f46c045a7dfcbd4ee13d23c6158) | [Writer exclusion](../../docs/index_builds.py) covers different launch directories. The [index guide](../../docs/indexes.md) keeps the original path rules. |
| Shared data, external tools and recovery | The earlier checks covered a private cache and simultaneous builds from one directory. | [Transfer recovery](https://github.com/kvokka/neo-grep/commit/5f90f0fadeece78186e62ccb69278c52c3180ebd) and [stand recovery](https://github.com/kvokka/neo-grep/commit/3c85f50de341e1b8bc884ba4f755c29e6805ee8f) now also cover [invalid files](../../scripts/test_tasks.py) and [missing access](../../scripts/test_stand.py). |
| Search results and agent calls | The earlier examples checked tool schemas and replies. | [Reference and cancellation checks](https://github.com/kvokka/neo-grep/commit/c1a5e64bdc666a8a52339738226bed7c28f77fa2) cover missing inputs, unexpected output, and child capacity. See [when cancellation takes effect](../../docs/agents.md#cancel-a-call). |

### Local checks before the revision change

The [parent](https://github.com/kvokka/neo-grep/commit/affe84080d7e9f46c045a7dfcbd4ee13d23c6158)
and [record update](https://github.com/kvokka/neo-grep/commit/e3acce7ce83b434819f7ae6c3b866b78571ed199)
name T3 review loop `3dcb021013df28d7a476b5bd4174923b`.
The local checkpoints at 06:55:49 and 06:59:27 UTC both have parent `affe840` and its exact Git tree
`b9d15f5cdee50575e15267d4a9d7748be5a087c4`.
The working tree matched that hash before and after the second round. Each step’s completion marker records `0 0`.
The times below come from the start and finish markers on 2027-01-01, in UTC.

| Step | Time | Local result |
| --- | --- | --- |
| `ci-2` | 06:55:54 to 06:57:22 | [Project checks](https://github.com/kvokka/neo-grep/blob/affe84080d7e9f46c045a7dfcbd4ee13d23c6158/tasks.toml) passed in 87.33 seconds. Rust passed 118 tests and skipped two. Python passed three checks. |
| `check-2-1` | 06:57:23 to 06:57:43 | `mise run docs` passed in 20.32 seconds with 12 examples. `check-docs` ran with web links enabled. It reported 1,410 successes, 362 exclusions, five unsupported targets, and zero errors. |
| `check-2-2` | 06:57:44 to 06:59:15 | [Hooks](https://github.com/kvokka/neo-grep/blob/affe84080d7e9f46c045a7dfcbd4ee13d23c6158/hk.pkl) selected 2,865 files. All 22 checks passed, including the project checks with the same counts, 12 examples, and one guide test with 119 others filtered out. |
| `check-2-3` | 06:59:16 to 06:59:25 | The laws report linked nine documents at `affe840`. The advisory report found four vulnerabilities in Python and yq with no release that fixed them. |

Both [benchmark tests](https://github.com/kvokka/neo-grep/blob/affe84080d7e9f46c045a7dfcbd4ee13d23c6158/src/search/parity.rs)
require external repositories. The source link check warned about five inputs with no files.
The [site checks](https://github.com/kvokka/neo-grep/blob/affe84080d7e9f46c045a7dfcbd4ee13d23c6158/docs/check.sh)
ran offline, with 686 HTML and 36 Markdown successes, 73 and two exclusions respectively, and zero errors.
These totals don’t prove a fresh request to every site.
The advisory report covered 17 tools, three actions, and two Bun lockfiles. It lacked sources for Rust, FFmpeg,
and the harness plugins and omitted Cargo and uv lockfiles.

At 07:00:48 UTC, `e3acce7` changed `appliedCommit` and nothing else. Its message attributes the first three passes to its parent.
The reporting output alone names that revision directly. The snapshots don’t establish the state of every file
between checkpoints. GitHub Actions and check run queries returned zero runs for the parent.
The original itemized review and mutation evidence remain incomplete. Later checks can’t fill those gaps.

## New negative checks

In a disposable copy of `c1a5e64` with both pinned models,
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

For the later `0600` cases, copy [the stand test file](../../scripts/test_stand.py) from `6e88a8e` to a disposable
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

The next run used a private copy of the development build for the examples.
It bypassed the competing build in the examples task. Both loops ran 20 times on the same two CPUs
with a busy process on each.
From `12:19:21 UTC` to `12:19:51 UTC`, all 100 writer and 40 [Model Context Protocol test](../../tests/mcp.rs) executions passed.
The Rust filter skipped 122 tests per round. The writer waits at a named pipe in its private Git configuration.
The tests check that it still runs when competitors finish. The [client](../../tests/common/mod.rs) checks reply
IDs and drains output on shutdown. The server didn’t reply to cancelled queued or running calls. The server could run four new child processes.
A direct indexed answer preceded cancellation with all four slots busy.

To check the current tasks, run these selections concurrently on the same two CPUs with a busy process on each.
Repeat ten times. Keep the printed seeds. The [examples task](../../tasks.toml) now builds the workspace
with Cargo’s test profile and target selection. The [task check](../../scripts/test_checks.py) verifies that
running examples leaves the integration executable in place.

```sh
mise run test:examples -- -k test_concurrent_build -k test_shared_ -k test_automatic_publication
mise run test -- -E 'test(=a_cancelled_call_ends_without_an_answer) | test(=an_indexed_search_replies_before_the_next_cancellation) | test(=a_client_gets_its_answers) | test(=reference::examples_parse)'
```

## Printed Linux checks

Run these selections from the checkout with the [pinned files](../../scripts/fetch-models.sh) in `models/`.
The examples use the local test build. They leave the clean installation and network isolation for a separate run.

```sh
mise run test:checks -- -k test_profile -k test_reuse_and_shutdown -k test_offline_ \
  -k test_incomplete_offline -k test_linux_build -k test_missing_prerequisite
mise run test:examples -- -k test_printed -k test_recent_ignore -k test_shared_ \
  -k test_concurrent_build -k test_documented_settings -k test_private_cache
```

To reproduce the gap, copy the [stand tests](../../scripts/test_stand.py) and the two example modules
([examples](../../docs/test_examples.py) and [builds](../../docs/index_builds.py)) from `e2563f0`
to a disposable checkout of `d6f7bdb`. Leave [setup](../../scripts/stand.py) unchanged.
Run the selections with `-k test_profile -k test_offline_completion` and `-k test_printed_shared_index`.
The original output lacked both the shared build commands and the final command to print Coordinated Universal Time (UTC).

On `e2563f0`, all 12 selected checks and 11 examples passed.

| Correction | Evidence |
| --- | --- |
| Build the selected candidate | `test_profile` checks the order from clone and commit comparison through tool installation, download retries, the locked release build, and binary lookup. |
| Explain a walk after opening the index | `test_recent_ignore_rule` forces a recent Git rule. The root trace showed `index open` and `walk and search`. See the [rebuild steps](../../docs/indexes.md#ng_index_dir). |
| Reproduce competing writes | `test_printed_shared_index` ran the printed commands. Both launches created locks before the pause. The contender reported the busy writer and exited 0 with the earlier index intact. The winner exited 0 and replaced it. |
| Identify the replacement | The root trace showed `candidates` with automatic builds off. The query without the index gave the same nonempty result. Both queries preserved the replacement and source byte for byte. |
| Stop the writer on interruption | `test_printed_interruption` interrupted the controller during contention and checked that the writer had exited. |
| Record one run | `test_offline_completion` checks the order. `test_printed_offline_searches` matched all three answers and the checksum before the candidate, version, and UTC time. `test_incomplete_offline_check` rejected each wrong answer and a changed source. |

For the load check on `e2563f0`, restrict the following command to two CPUs with one busy process per CPU.
Run it five times after the local build finishes. All 35 tests passed.

```sh
PATH_FOR_NG=target/debug mise x -- python -B -m unittest docs/test_examples.py \
  -k test_printed_shared_index -k test_printed_interruption -k test_concurrent_build -k test_shared_
```

## Results by revision

The commit hook ran `mise run check` on the staged implementation for `e2563f0`. It passed.
On `f2ea8f3`, all 34 project checks and 22 examples passed. A dependency failed to compile in
`mise run check`, `mise run docs` with web links and `mise exec -- hk check --all`.
The documentation check also flagged two sentences in this record.

On `ba1fd23`, the prose check passed after the edits. The project and example counts stayed the same.
The same three commands failed while compiling `usage-lib`. Rust rejected the cached copy of
`strum_macros` because its hash differed from the one that `strum` expected.

With matching artifacts on `ba1fd23`, both reference tests passed locally.

```sh
mise run test -- -E 'test(=reference::examples_parse) | test(=reference::command_reference)'
```

Keep each revision’s results together. These checks can’t confirm a clean installation or network isolation.
