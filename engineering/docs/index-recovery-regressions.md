---
type: Guide
title: Reproduce index and installation failures
description: Compare publication, download recovery and index checks on disposable inputs.
tags: [verification, indexing, installation]
---

# Reproduce index and installation failures

These reruns used Linux Arm64 on 2027-01-01 in Coordinated Universal Time (UTC). Use separate disposable copies of each revision
with the four [pinned files](../../scripts/fetch-models.sh) in `models/`.
Copy the tests from each fix to the earlier revision as described below.
Run the same selection on both. A build error or an empty selection leaves the result open.

## Earlier changes

The [original review](index-and-installation-checks.md#earlier-review-scope) lists the checks it recorded.
Its checkpoints can’t recover individual findings for every law or the exact mutations and outputs between checks.
The reruns below compare the same inputs on both revisions.

### Private files

Compare `0bb9d52` with `7d3277e`. Copy [the writer tests](../../docs/index_builds.py) and
[the collision test](../../tests/exact_review/review_2.rs) from `7d3277e`.

```sh
mise run test:examples -- -k test_interrupted_write -k test_extra_indexes \
  -k test_automatic_publication -k test_shared_failed_build
mise run test -- -E 'test(=review_2::review_2_finding_11_a_temporary_file_that_is_there)'
```

The examples and the Rust test found missing temporary paths on the earlier code.
A rebuild removed a fixture before the interruption test could send a signal.
They can’t show what the later interruption would have done. The same selections passed on the fix.

For the same revisions, copy [the task test](../../scripts/test_checks.py) from `7d3277e`.
Run `mise run test:checks -- -k test_examples_keep_the_integration_binary`.
The earlier build replaced the integration executable. The later one kept it.
See [concurrent runs](#concurrent-runs) for overlapping builds.

The rewrite and protocol tests in `7d3277e` cover existing behavior.
In disposable copies of both revisions, shorten the refusal in [main](../../src/main.rs)
to `ng only searches` and replace `2024-11-05` with `2024-11-04` in [the server](../../src/mcp.rs).
Run `mise run test -- -E 'test(=rewriting_is_refused) | test(=a_client_gets_its_answers)'`.
Both earlier tests accepted the changes. Both later tests rejected them.

### Write and cleanup

Compare `ef069dc` with `e798b0b`. Copy [the publication tests](../../src/index/tests.rs) from `e798b0b`.

```sh
mise run test -- -E 'test(=index::tests::a_substituted_temporary_file_is_never_published_or_removed)'
```

The earlier code returned `InvalidData` from cleanup instead of `Other` from the write.
The fix preserved the kind, both messages, the prior index, and the substitute through the retry.

### Other original records

- [Transfer, access and shared writer checks](index-and-installation-checks.md#installation-and-shared-writes)
  identify the regressions on `45686a8` and `9ab0358` and the results on `ca76627` and `6e88a8e`.
- [Reference mutations](index-and-installation-checks.md#new-negative-checks) identify the tests and
  missing inputs on `c1a5e64`. [The installation entry and resume checks](index-and-installation-checks.md#verification-and-resume-checks)
  cover the build instructions, confirmation time, and second shell.
- [The Linux records](index-and-installation-checks.md#linux-installation-records) describe the checks on `2cf01fb`.
  They can’t establish a fresh installation of this revision or recover discarded diagnostics.

## New comparisons

Run these filters from the repaired checkout. For earlier behavior, use the same tests
with the earlier code for the component under test. The [fault tests](../../docs/index_failures.py)
use Linux file size limits and Landlock to deny removal. The [transfer tests](../../scripts/test_tasks.py)
use local copies of the pinned files. For the earlier download controller, replace `timeout=600`
with `timeout=RETRY_SECONDS` in the disposable copy so the test controls the deadline.

```sh
mise run test:checks -- -k test_shell_scripts -k test_retry_ -k test_isolated_inputs
mise run test:examples -- -k test_transient_semantic_write -k test_text_failure -k test_both_writes \
  -k test_semantic_replacement -k test_damaged_reuse -k test_extra_index -k test_interrupted_write -k test_printed_
```

| Earlier behavior | What the check observed after repair |
| --- | --- |
| On `3cc7f22`, both hook selections accepted an unquoted argument in experiment 048. | On `e321f21`, both reported `SC2086` and the corrected scripts passed. |
| On `e321f21`, the first semantic output failed. Both command forms retried and exited 0. | On `7d95656`, both exited 2. The earlier semantic file survived. A separate retry succeeded. |
| When both writes and removals failed, the same earlier command reported the last error and lost the first. After a hidden index failure, it skipped the ignored index without reporting it. | On `7d95656`, each error kept its cleanup failure. The command identified the skipped index and reported independent replacements. |
| In a disposable copy of `7d95656`, writing straight to the semantic destination changed the old file on interruption. Removing the retry during preparation prevented recovery from damaged data. | The unchanged revision passed both tests. The kernel stopped each writer after 128 bytes. Each retry left its private partial file intact. |
| On `7d95656`, a timeout, interruption or launcher exit left a transfer running. The timeout case used two seconds. | On `d27df08`, the controller reaped the job, kept completed files, and left a neighboring process alone. All four downloads passed on retry. |
| On `d27df08`, four damaged semantic reads reported an unused index. All four answers matched and the check passed. The writer test skipped semantic search. | On `f7e2bce`, a late read error stopped verification. With sound indexes all ten pairs passed. |
| The same earlier save step accepted nonempty fragments of each record. | On `f7e2bce`, each changed record failed before publication. |

For the read error, [the command test](../../docs/index_failures.py) damages the outlines after a build.
The header opens. Search reports the unused index and returns the same answer from memory without a walk trace.
The [installation check](../../scripts/check_indexes.py) keeps the diagnostics out of the saved result.

## Concurrent runs

On `f7e2bce`, both [process selections](index-and-installation-checks.md#repeated-process-checks)
ran together ten times from 20:27:29 to 20:27:49 UTC. Each mise task ran its Cargo build
and used the same `target/debug/ng`. Its inode matched the starting value after each round.
Both tasks ran on CPUs 0 and 1 with a busy loop pinned to each CPU.

All 60 writer examples and 40 Rust tests passed. Each Rust selection skipped 122 tests.
The examples covered automatic publication, competing writers, interruption, and retry.
The server tests cancelled queued and running calls, launched four more children and checked
that a direct answer arrived with all child slots busy. To replay an order, set `TEST_SEED`
for each task to its value in the same row.

| Round | Examples | Rust |
| --- | ---: | ---: |
| 1 | `786116979563583974` | `330781901204927367` |
| 2 | `18413299261207125328` | `3618328043886620602` |
| 3 | `10599314405853119696` | `11853122343552137110` |
| 4 | `11100381058834186330` | `14387198184396436266` |
| 5 | `17339592067147955141` | `13649428804970706356` |
| 6 | `17754412780883168006` | `12483002136782778709` |
| 7 | `1380091427007830501` | `4820574335125580904` |
| 8 | `6339747485838200533` | `2974931079673322262` |
| 9 | `6159903855726777871` | `12341426501106051048` |
| 10 | `11388889619367214352` | `9606330589163465503` |
