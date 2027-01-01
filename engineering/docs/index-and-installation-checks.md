---
type: Guide
title: Index and installation checks
description: Trace the Engineering Principles review and repeat the checks for pull request 29.
tags: [verification, indexing, installation]
---

# Index and installation checks

Use this record with the check results for the head of [pull request 29](https://github.com/kvokka/neo-grep/pull/29).
For each result, check the revision before comparing runs.
See [new reproductions and concurrent runs](index-recovery-regressions.md) for the later repairs.

## Linux installation records

The [disposable installation](../../docs/install.md#verify-a-disposable-installation) of
[71b7ad5](https://github.com/kvokka/neo-grep/commit/71b7ad5b6bfaede4ff69c294a04c5e728fa99649)
finished at `2027-01-01T22:04:29Z` on version `0.1.0`.
The entry relies on [the four results](https://github.com/kvokka/neo-grep/tree/9ab13fe8e768a396d5ceb12616596a8dc1e525c3)
from run 14-2 alone. The supervisor checked the saved file [after cleanup](#check-the-saved-bytes).

Run `git diff 71b7ad5 HEAD` in neo-grep. The diff through `9a5ec4f` contains one roadmap edit.
This review changes the confirmation, its check, and the engineering notes.
Leave verification open for any procedure whose prerequisites, steps, defaults, or expected results change.
The [stand](../../scripts/stand.py) used a fresh Linux profile, a local `git clone --no-local --no-checkout`,
the exact candidate, and `mise install --locked`. The opening GitHub clone and plain `mise install` remain unverified by this run.

### Tools and release

1. The [build and index results](https://github.com/kvokka/neo-grep/blob/9ab13fe8e768a396d5ceb12616596a8dc1e525c3/recovery-commands.txt)
   start with one configuration, `STAND/neo-grep/mise.toml`. The [tool check](../../scripts/verify_tools.py)
   requires the same tool names and one installed, active version per name from that file.
   Compare the 19 rows from ast-grep through yq with [requests](../../mise.toml) and [locks](../../mise.lock).
   Each active version equals its lock. Python resolves from `3.15` to `3.15.3` and
   hyperfine from `latest` to `2.0.0`. The stand compares the manifest, lock, `tasks.toml`, and `Cargo.lock` with Git.
2. Without curl, the task exited 1 before downloading. Interrupting the first Shimmer transfer after data
   arrived gave exit 130. The [controller](../../scripts/check_downloads.py) confirmed that the interruption left neither partial files nor replacements.
   The retry produced all four [pinned digests](../../scripts/fetch-models.sh) for the Shimmer and Blink
   weights and tokenizers. The build ran `mise x -- cargo build --locked --release`.
3. In the [saved record](https://github.com/kvokka/neo-grep/blob/9ab13fe8e768a396d5ceb12616596a8dc1e525c3/recovery-record.txt),
   compare `Build lookup` and `Offline lookup`. Both expected and selected paths show
   `STAND/neo-grep/target/release/ng` with the private prefix replaced. The stand checks the absolute
   and resolved paths. Both stages identify the same candidate, `ng 0.1.0`, and binary `SHA-256`
   `1379fa4c3490308bb40885ddb36970e05d3932f3bef8de06233f0abfc5b2a4e1`.

### Indexes and offline answers

For each of the 19 queries, compare the quoted `Indexed` and `Walked` lines byte for byte.
The [controller](../../scripts/check_indexes.py) sets an empty `NG_INDEX_DIR` and `NG_AUTO_INDEX=0`.
It requires one `candidates` trace for exact search or one `read the semantic index` trace for semantic search.
It rejects a walk or any diagnostic outside the trace, even after a successful read.
Each independent walk sets `NG_NO_INDEX=1`. Both answers must match the fixture with `shop.rs` and `charge(order)`.

| Result | Comparisons | Files and outcomes |
| --- | --- | --- |
| `files 1` through `links 2` in the build results | 8 | Each query passed twice with ordinary files and twice with symlinks at the old `.idx.tmp` and `.sem.tmp` paths. Each build replaced both indexes and preserved the fixtures, link targets, unrelated file, and source. |
| `shared passed` in the same file | 2 | The right writer reported contention and exited 0 while the left held the lock. The right writer left both indexes unchanged. The left exited 0 and replaced both. Both root queries passed. |
| [Failed writes](https://github.com/kvokka/neo-grep/blob/9ab13fe8e768a396d5ceb12616596a8dc1e525c3/write-errors.txt) | 6 | Both queries passed before failure, after failure, and after retry. With a zero file size limit and `SIGXFSZ` ignored, `ng index` reported separate `File too large` errors for text and semantic writes and exited 2. Retrying without the limit replaced both indexes. |
| [Interrupted write](https://github.com/kvokka/neo-grep/blob/9ab13fe8e768a396d5ceb12616596a8dc1e525c3/semantic-interrupt.txt) | 3 | Semantic search passed before interruption, after it, and after retry. `SIGXFSZ` stopped `ng index --only semantic` with a 128-byte partial file at mode `0600`. The retry replaced the semantic index and kept the text index and partial file unchanged. |

Both failures preserved both prior indexes, the source, and unrelated files. The retries also preserved
the source and unrelated files. The controller compares inodes, change times, modes, and contents or link destinations.
It requires a new inode and a nonempty regular file at mode `0600` for each replacement.
The record gives the results and inode changes. It omits the private snapshots and raw diagnostics.

The [fault tests](../../docs/index_failures.py) reject missing traces and late read errors even when answers agree.
See `test_printed_read_error`, both `test_printed_missing_` cases, and `test_printed_bad_recovery`.
[The walk test](../../docs/index_builds.py) changes a Git rule after indexing and rejects fallback after a semantic read.
The [save test](../../scripts/test_isolation.py) rejects missing, truncated, or reordered evidence before publication.

The saved record confirms `net  outbound blocked` in the [nono fallback](../../docs/install.md#check-offline-use).
It leaves the `unshare` namespace route open. Compare the [first search](../../docs/first-search.md)
with the offline answers. Exact search found the comment and call on lines 2 and 3.
Structural search matched `shop.rs:3:5: charge(order)`. Semantic search returned the function at `shop.rs:1-4`.
The source checksum passed (`shop.rs: OK`) before the final candidate, version, and Coordinated Universal Time (UTC).

### Check the saved bytes

Download the raw [recovery-record.txt](https://github.com/kvokka/neo-grep/blob/9ab13fe8e768a396d5ceb12616596a8dc1e525c3/recovery-record.txt). Run this in its directory.
Keep the line feed after the time. Exclude the opening description and final checksum line.

```sh
python3 - <<'PYTHON'
from hashlib import sha256
from pathlib import Path

lines = Path("recovery-record.txt").read_bytes().splitlines(keepends=True)
saved = b"".join(lines[1:-1])
print(len(saved), sha256(saved).hexdigest())
PYTHON
```

Expect `9018` and `d9740fb548719eab5c34a7c290b3874de15af4429efcdfac21784bc66c1230e7`.
The published checksum precedes cleanup. After the workflow removed the stand in `stand-down-14-2`,
the [supervisor](https://github.com/kvokka/neo-grep/issues/43#issuecomment-8292345559)
ran `LC_ALL=C sha256sum -c` with that checksum and observed `OK` at `2027-01-01T22:06:19Z`.

In automation, [test_isolated_inputs](../../scripts/test_isolation.py) runs the printed `CLEANUP` and `VERIFY`
commands on disposable inputs without inherited stand settings. It repeats cleanup, checks the saved bytes
and a neighboring stand, then rejects a truncated or missing record.
A later attempt on identical code failed while formatting the Git transcript. Its T3 step holds the details.
This confirmation excludes that attempt.

### Earlier installations

The [run](https://github.com/kvokka/neo-grep/tree/ccaa712eebafbd71249587bd659e80155dd3409f) on [2cf01fb](https://github.com/kvokka/neo-grep/commit/2cf01fb3ee7e170f37b89eb429903a68d99e5421)
finished at `2027-01-01T18:45:21Z` on version `0.1.0`. The tool list excluded the parent’s jq.
The operator verified the retry digests, release lookups, nono answers, and source checksum.
The [earlier review](https://github.com/kvokka/neo-grep/blob/71b7ad5b6bfaede4ff69c294a04c5e728fa99649/engineering/docs/index-and-installation-checks.md#linux-installation-records) links each result. The public files omit the binary digest.
All eight collision pairs matched. The contention check skipped semantic search.
The traces couldn’t rule out a fallback to memory on four semantic reads. They contribute nothing to the [19 indexed comparisons](#indexes-and-offline-answers). See the [later regression](index-recovery-regressions.md#new-comparisons).

The [earlier Linux run](https://github.com/kvokka/neo-grep/blob/39f7611a44732876acc0aeb6248c938061361eb0/installation-time.txt)
on [d4011d8](https://github.com/kvokka/neo-grep/commit/d4011d8efc9ac510244b14377b6bc48840c05283)
finished at `2027-01-01T14:41:11Z` on version `0.1.0`.
After missing curl and an interrupted transfer, the retry succeeded. The locked release build took
three minutes and 18 seconds. The host denied `unshare`. The nono shell confirmed the three answers
and source checksum. The `61/61` count from `mise install` can’t identify the configuration
or selected versions. The transcript omits the absolute paths. Matching versions alone can’t identify a binary.

In a separate [shared index run](https://github.com/kvokka/neo-grep/blob/39f7611a44732876acc0aeb6248c938061361eb0/shared-index.txt)
on the same candidate, writers ran in sibling directories. The second writer reported a busy index and exited 0
while the first still held the lock. The earlier index kept inode `428750002` and its contents.
The first writer exited 0 and replaced it with inode `428750007`.
With `NG_AUTO_INDEX=0`, the root trace showed `candidates`. With `NG_NO_INDEX=1`, the walk returned the same
nonempty match. The checks compared the replacement and the source byte for byte after each query.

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
The [entry checks](../../scripts/test_checks.py) under `-k test_linux_build` require the exact line after the title.
They reject the previous time, either adjacent second, version `0.1.1`, omission, duplication,
an HTML comment, and placement after the first instruction. Select `-k test_stand_guide` for the recovery steps.

With the guide from `658f6bb` and the check from `a4d8814`, the check failed at the old time.
On `658f6bb` the guide passed. Repeat with one change per disposable copy. Each change failed the check.

- Restore `2027-01-01T14:41:11Z`, change the seconds to `20` or `22`, or change the version to `0.1.1`.
- Delete the line, append a second copy, wrap the line in an HTML comment, or move it below the first instruction.

On `3ef6cae`, the old check accepted the December record after the first instruction if it still came before the shell block.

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
In the installed Engineering Principles checkout, `git rev-parse HEAD` returned
`e6c2cd11e69bfeff036a497b73de03359f2cf5a6`, the same value as `record.appliedCommit`.
The [local results](#local-checks-before-the-revision-change) precede the change to the record.

For the project changes, run `git diff --stat affe840 HEAD` in neo-grep at the build under review.
Use `git diff affe840 e3acce7` to isolate the record and `git log --oneline e3acce7..HEAD` for later work.
The [project laws](../laws/README.md) and the recorded revision haven’t changed since `e3acce7`.

### Shared revision changes

A shallow marketplace clone can lack the earlier revision. You need read access to the Engineering Principles
source repository. From an empty directory, clone its full history from the marketplace’s `origin`.
Adjust the Claude Code marketplace path for your installation.

```sh
marketplace="$HOME/.claude/plugins/marketplaces/engineering-principles"
git clone "$(git -C "$marketplace" remote get-url origin)" principles-review
cd principles-review
git rev-parse 6077f408 e6c2cd11
git diff --stat 6077f408 e6c2cd11
git diff 6077f408 e6c2cd11 -- laws standards config hooks/session
```

Compare the two hashes with the old and new records in the [project review](#project-review).
The second diff covers ten laws and seven standards, including one removal.
The plugin’s own setup, site, tests, and assets stay outside project checks.
The shared environment catalog and workflow release didn’t change.

| Changed files | What to check in neo-grep |
| --- | --- |
| `common.md`, `verification.md`, `agent-briefs.md` | Start with the failed step. Keep the log and check delegated findings on the same revision. The [results by revision](#results-by-revision) separate compiler failures from missing evidence. The session hook now points to [lychee.toml](../../lychee.toml) for exceptions. Each entry explains a machine input or local asset. Reader links stay in scope. |
| `configuration.md`, `mise.md`, `tasks.toml` | [Project settings](../../mise.toml) preserve caller budgets and include [tasks](../../tasks.toml) that [CI](../../.github/workflows/checks.yml) calls by name. The stand pairs `stand:up` with `stand:down`. [Stand tests](../../scripts/test_stand.py) require exit 75 and recovery advice for missing prerequisites. The project omits the optional `worktree:setup`, `stand:build`, and `stand:e2e` tasks. |
| `development.md`, `integrations.md` | [Transfers](../../scripts/fetch-models.sh) limit curl time and retries and verify each file before replacement. [Transfer tests](../../scripts/test_tasks.py) cover missing tools, interruption, invalid bytes, and retry. Both index writers share [publication](../../src/index/build.rs). See the [writer checks](#indexes-and-offline-answers). |
| `tests.md` | The [Rust runner](../../scripts/test.py) and [Python runner](../../docs/test_examples.py) shuffle by seed and enforce the test budget. [Rust commands](../../tests/common/environment.rs) clear the environment and use a private home. The examples give ng a temporary home and a path to the test binary. [Process checks](#repeated-process-checks) cover concurrency under load. [Disposable inputs](../../scripts/test_isolation.py) replace network and build tools while running the printed shell. |
| `documentation.md`, `writing.md`, `product-docs.md`, `readmes.md` | The [introduction](../../README.md) leads to the [user guides](../../docs/README.md). [Engineering](../README.md) keeps review evidence separate. Check the [settings reference](../../docs/indexes.md#environment-variables) for defaults, precedence, and the effects of empty values and `0`. Run `test_documented_settings`, `test_build_switches`, and `test_cache_locations` in the [examples](../../docs/test_examples.py). |
| `writing-laws.md` | The [code rules](../laws/code.md) state the limits. The [agent instructions](../../AGENTS.md#linux-installation-checks) link to the installation guide for the procedure. |
| `owner.md`, `standards/README.md`, removed `t3-workflows.md` | The agent client handles preset headers. The task catalog replaces the separate workflow configuration. The project has neither `t3.json` nor a preset override. The change to `config/presets.toml` clarifies when the client uses `interactive` by default. The values didn’t change. The default `interactive`, `coder`, and `writer` presets run documentation checks. The fixed `utility` preset skips them. |

### Shared checks

Review these files at the checked commit.

- **Checks, dependencies, Git hooks, shared repositories, and the shared checks standard.**
  The plugin and [project tools](../../mise.toml) pin `kvokka/gh-workflows` at `v0.1.0`.
  The [lock](../../mise.lock) selects `0.1.0`. Both shared workflows use `@v0.1.0`.
  [Renovate](../../renovate.json) extends its preset. [`test_shared_pins`](../../scripts/test_checks.py)
  checks the workflow tags and lock, Vale download versions, ast-grep crate pins, and the site and video builder revision.
  The [commit hooks](../../hk.pkl) run `check-markers` and `check-file-lines`. Changes to installation inputs
  trigger project checks and changes to writer tests trigger examples.
- **Continuous integration and credentials.** [Project checks](../../.github/workflows/checks.yml) run on the
  pull request head with read access and a ten-minute timeout. The [hook workflow](../../.github/workflows/git-hooks.yml)
  checks all files. The [documentation workflow](../../.github/workflows/laws-and-docs.yml) runs `check-docs`
  and calls `report-laws` and `report-vulnerabilities` for the pull request. Vulnerabilities remain advisory.
  Publication on `main` uses a separate [Pages job](../../.github/workflows/docs-site.yml).
- **Commands, code boundaries, and environment catalog.** The [owner](../laws/code.md#checks)
  sets limits of 500 lines per source file, 300 seconds per test, and 600 seconds for the full check.
  The project uses `TEST_BUDGET_SECONDS` and `CI_BUDGET_SECONDS` with those time limits.
  The [original scope](https://github.com/kvokka/neo-grep/blob/affe84080d7e9f46c045a7dfcbd4ee13d23c6158/ROADMAP.md#open-question)
  leaves a local catalog to the owner. The project keeps one Rust binary.
  The [command dispatcher](../../src/main.rs) and [agent server](../../src/mcp.rs) share search code.
  The contract tests compare answers across entry points. They don’t enforce every module dependency.
  The [manifest](../../Cargo.toml) sets `unsafe_code = "forbid"`. The [index](../../src/index.rs) uses `read_exact_at`
  and the [model code](../../src/search/vector.rs) embeds bytes.
  `mise run check` runs formatting, pedantic Clippy, the [rule on lint exceptions](../../scripts/no-lint-exception.yml),
  cargo-shear, cargo-machete, cargo-deny, command validation, Rust tests, and `test:checks`.
- **Git, irreversible actions, secrets, and trusted users.** Commit trailers identify the issue and run.
  The [trusted users list](../trusted-users.toml) limits whose comments automation can pass to agents.
  [Stand tests](../../scripts/test_stand.py) require refusal of substituted markers and directories.
  They check interrupted removal, retry, and preservation of other stands.
  [`test_isolated_inputs`](../../scripts/test_isolation.py) checks that saved evidence omits private paths,
  prompts, control characters, and synthetic credentials.
- **Documentation, Vale, and the document catalog.** The [project scope](../laws/documentation.md)
  covers root pages, agent instructions, laws, guides, and published [measurements](../../BENCHMARKS.md).
  [Vale settings](../../.vale.ini) pin Guide `v0.2.1` and its digest and exclude experiments, scripts, and fixtures.
  The [experiment rules](../laws/experiments.md) and shared experiments law apply to new measurements.
  This review reuses existing results. The [model pins](../../scripts/fetch-models.sh) still select
  Shimmer and Blink within the [`tiny` size limit](../laws/code.md).
- **Site, command reference, and videos.** The [site build](../../docs/site.sh) uses the pinned builder
  and the [video registry](../../video/registry.toml). The [reference generator](../../docs/reference.py)
  reads the parser export and tool schemas. [Bundle checks](../../docs/.vitepress/links.js)
  compare links in `llms-full.txt` with the Markdown copies.
  [Site checks](../../docs/check.sh) check HTML and Markdown fragments offline.
  In `mise run docs`, `docs:prose` checks source links with web access.
  `test_independent_docs` and `test_site_links` cover a failed build, missing output, and broken links.
- **Plugin updates, releases, infrastructure, logging, and migrations.** The installed revision matches
  the record. Releases, infrastructure provisioning, and service logging fall outside these changes.
  The [text writer](../../src/index/build.rs) and [semantic writer](../../src/search/store.rs)
  changed how they replace cache files. The formats didn’t change, so users don’t need to migrate data.

### Product contracts since affe840

The shared interface and test laws apply to the command line and Model Context Protocol (MCP).
Use the test names with the [project runners](../../AGENTS.md#checks).

| Area | Executable evidence |
| --- | --- |
| Exact search | [`prints_what_ripgrep_prints`](../../tests/oracle.rs) compares output and exit codes. [Split tests](../../tests/grep_split.rs) compare pieces with whole files. [Output checks](../../tests/exact_review.rs) cover errors and extra JSON events. |
| Structural search | [`prints_what_ast_grep_prints` and `prefilter_and_index_do_not_change_the_result`](../../tests/ast.rs) check agreement with ast-grep and with walks. `rewriting_is_refused` starts with a real match. It checks exit 2 and the unchanged file and directory after each refusal. |
| Semantic search | [Reference tests](../../src/search/parity.rs) check chunks, terms, ranking stages, and results. [`the_index_gives_the_same_results_as_memory` and `damage_never_changes_a_result`](../../tests/search_index.rs) compare answers across edits and damage. |
| Indexes and user data | [Writer exclusion](../../ARCHITECTURE.md#the-index-and-its-freshness) covers a common root even when launch locks differ. [Build tests](../../docs/index_builds.py) cover automatic builds, interruption, and retry. [Cache examples](../../docs/test_examples.py) check private modes and where unset, empty, and relative paths put locks and indexes. |
| Command line | [`command_reference` and `examples_parse`](../../src/reference.rs) compare help with the exported command tree and parse examples. See [commands and exit codes](../../docs/commands.md). |
| MCP | [Protocol tests](../../tests/mcp.rs) check versions, the `search`, `grep`, and `ast` schemas, command output parity, errors, cancellation, and capacity. [Resident search](../../docs/agents.md#cancel-a-call) answers before the next cancellation. The [Linux test](../../tests/search_index.rs) checks the limit of three resident scopes, counting the hidden setting. |
| Installation | The [project checks](../../scripts/test_checks.py) cover prerequisites, build commands, procedure order, audit directory protection, host launch failures, and the home page. See [download recovery](../../docs/install.md#retry-a-download). |

### Changes after the record

Read the [earlier review](#earlier-review-scope) and [negative checks](#new-negative-checks) alongside
the [resume checks](#verification-and-resume-checks) through `11da9be`. The following regressions came later.
Test code shows coverage. Use the results for each revision to see which tests ran.

- [Commit 7d3277e](https://github.com/kvokka/neo-grep/commit/7d3277e35b0b4e18b3f2ef321baaa8f0de737e97)
  moved the locked `tempfile` dependency into the binary and introduced private publication.
  `test_interrupted_write` preserves the old index and partial file through retry.
  `test_extra_indexes` distinguishes a failed write from the empty marker for the ignored tree size limit.
  [Collision tests](../../tests/exact_review/review_2.rs) also protect the hidden and ignored indexes.
  The same change strengthened rewrite and protocol checks and aligned the examples with Cargo’s test build.
  `test_examples_keep_the_integration_binary` checks that the examples keep the same executable.
- [Commit e798b0b](https://github.com/kvokka/neo-grep/commit/e798b0b2a7380fcb6abd7965621c187bae022b57)
  added the [combined write and cleanup case](index-recovery-regressions.md#write-and-cleanup).
  At that revision `test_printed_shared_index` checked nine answer pairs. `test_printed_semantic_fallback`
  changes a Git rule and requires rejection of a walk after a semantic read.
  `test_isolated_inputs` tries a wrong commit, an edited lockfile, foreign settings, a different Bun version,
  missing and extra tool names, and a save before completion. [`test_incomplete_offline_check`](../../scripts/test_stand.py)
  rejects a different executable at the same version, changed bytes, uncertain isolation, wrong answers,
  a source edit, and a resumed run.
- The [earlier installations](#earlier-installations) cover the procedure through `2cf01fb`.
  See the [new comparisons](index-recovery-regressions.md#new-comparisons) for the following repairs.
  [Commit e321f21](https://github.com/kvokka/neo-grep/commit/e321f218c69a9dadc4a1eb1676abc4ead0080a50)
  restored ShellCheck coverage for archived scripts in experiments 047 through 050.
  [Commit 7d95656](https://github.com/kvokka/neo-grep/commit/7d9565673b730b642b68f0b1bbf396653ec40b4c)
  reports each failed or skipped index. Semantic preparation can retry without damaged input.
  Publication runs once. [Commit d4b2c3d](https://github.com/kvokka/neo-grep/commit/d4b2c3dd7d47ec053f4e58aa85bf5ce2d6f1c377)
  made `test_damaged_reuse` corrupt the source outline and require `0 files reused, 1 made`.
- [Commit d27df08](https://github.com/kvokka/neo-grep/commit/d27df081abfa4a3a4cb8ca444bd67c0e6b91d0e1)
  stops the download and waits for its workers on timeout, interruption, or launcher exit.
  [Commit f7e2bce](https://github.com/kvokka/neo-grep/commit/f7e2bce0c64ec180cde20561b220179612d66b06)
  extended the writer check to ten pairs and rejected fallback and incomplete saves. It also corrected
  [reference counts](../../src/search/parity.rs) for files without definitions.
- [Commit 0766bd4](https://github.com/kvokka/neo-grep/commit/0766bd492801d7fb137b50be0f08c6117e5a2fae)
  added [nine recovery pairs](#indexes-and-offline-answers). `test_printed_recovery` checks the errors,
  retries, and files. [71b7ad5](#check-the-saved-bytes) made cleanup and verification repeatable from a fresh shell.

The verification standard applies to [installation](../../docs/install.md) and the unchanged
[first search tutorial](../../docs/first-search.md). The [index reference](../../docs/indexes.md)
shows the time `2027-01-01T06:33:44Z` from [the private cache example](https://github.com/kvokka/neo-grep/blob/9ef2d7c1259c9bd6b5f3e8e39670f8b55d4056aa/docs/indexes.md#choose-a-private-cache).
The directory creation, build, and two trace commands match that revision.
That time can’t verify the later rebuild steps under `NG_INDEX_DIR` or the write and cleanup errors.
The [writer tests](../../docs/index_builds.py) cover recovery.

A separate check on the development build of `658f6bb` exercised the rebuild on version `0.1.0`.
With `NG_INDEX_DIR` empty and automatic builds off, the root query after a subdirectory build
showed `index open` and `walk and search`. After three seconds and a second build in the same
subdirectory, the trace showed `candidates`. Both answers and the source matched.
This check covers the exact query. It doesn’t establish a new verification time for the whole reference.

## Earlier review scope

The project checks below ran on Linux Arm64 on 2027-01-01. See [later comparisons on the original revisions](check-review.md).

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
The checkpoints don’t identify a finding and result for each original law or standard.
They don’t tie every original mutation to a revision and an observed failure.
Later regressions and mutation results can’t establish those earlier outcomes.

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

Keep local counts and timings with the checked commit in the review report.
The default suite skips [benchmark_trees and benchmark_queries](../../src/search/parity.rs).
At handoff, compare the base and final head on the same [pinned inputs](../../experiments/bench/README.md)
in default and hidden modes. Report differences with the [historical reference](../../experiments/019-recipe-port/README.md#files)
apart from changes since the base. Check the hosted results on that final head.
