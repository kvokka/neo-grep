# Roadmap

[Goal and pull request scope](https://github.com/kvokka/neo-grep/issues/27)

## Owner directions

| Received | Direction | Ends when |
| --- | --- | --- |
| 2027-01-01 | `привести проект в соответствие с инженерными принципами` | Reviewers can verify compliance with the [recorded revision](.engineering-principles.toml). |
| 2027-01-01 | `результат - pr от neo-grep` | The owner can review the changes and evidence in an open neo-grep pull request to `main`. |

## Program directions

| Received | Direction | Ends when |
| --- | --- | --- |
| 2027-01-01 | [`proceed to final checks.`](https://github.com/kvokka/neo-grep/issues/31) | The program finishes local checks and final review. |
| 2027-01-01 | [`Please keep the confirmation of the Linux installation`](https://github.com/kvokka/neo-grep/issues/27) | The guide and its check identify the verified installation at handoff. |
| 2027-01-01 | [`If a later change affects the walkthrough, verify it again before updating the record.`](https://github.com/kvokka/neo-grep/issues/27) | The record covers the steps readers follow at final review. |
| 2027-01-01 | [`The program performs its local checks and final review, then marks the PR ready.`](https://github.com/kvokka/neo-grep/issues/27) | The pull request leaves draft. |
| 2027-01-01 | [`Leave #29 open for the owner.`](https://github.com/kvokka/neo-grep/issues/27) | The owner receives the open pull request with results for its final commit. |
| 2027-01-02 | `Preserve it separately.` | Final review keeps the later failure in its T3 step separate from the accepted evidence. |
| 2027-01-02 | `Proceed to the verification record and final handoff. No main merge.` | The owner receives the open pull request for review. |

## Milestone 18. Protect comparison runs and reject missing evidence

1. Require a permission denial before the [closed pipe check](tests/grep_split.rs) can pass.
   Keep experiment 049 from writing [command exports](src/reference.rs) to a caller’s directory.
2. Give the [semantic measurements](experiments/029-search-cost/cost.py) and
   [resident runs](experiments/030-resident-mode/resident.py) their own daemon state.
   Confirm that the run owns the process and address serving its queries before measuring or stopping the server.
   Cover the callers in 029, 032, 047, and 049 and the [t3code benchmark](experiments/bench/t3.py).
   [Experiment 002](experiments/002-zvec-grep/README.md#process-and-packaging) records a shared address.
   Test a refused bind and a client connecting to a neighboring server. Reject both.
   Protect neighboring jobs and their data through failure, interruption, cleanup, and retry.
3. Require evidence that each [indexed accuracy query](experiments/047-final-measurement/accuracy.sh)
   in 047 and 049 used its index. Keep the memory run independent.
   For [paired intervals](experiments/019-recipe-port/interval.py), check each mode and query order
   with the references and checksums from its own export. Reject exports without checksums.
   Keep the [base comparison](experiments/019-recipe-port/README.md#verify-a-revision) independent of intervals.
4. Reject matching execution errors in [003](experiments/003-exact-structural-baselines/run.sh)
   and [047](experiments/047-final-measurement/measure.py), including timing runs.
   Keep valid no-match results and intentional invalid inputs.
   Make [fuzz batches](experiments/047-final-measurement/batches.sh) fail on unexpected worker errors
   or zero comparisons. Report documented ripgrep limits apart from completed comparisons.
5. Run the affected [commit checks](hk.pkl) when a contributor stages one change to a comparison input or
   the [saved record instructions](engineering/docs/index-and-installation-checks.md#check-the-saved-bytes).
   Verify each repair on disposable inputs. Update the rerun instructions and
   [review evidence](engineering/docs/check-review.md#required-checks).
   Align the [agent instructions](AGENTS.md#linux-installation-checks) and the review with the
   [division of cleanup duties](docs/install.md#workflow-cleanup).

## Open questions for review

- Check whether zvec-grep 0.3.1 lets the server and client select a private address.
  Without confirmation, stop before measuring when another server owns `127.0.0.1:7999`.
  Distinguish verified behavior of the real tool from tests with a substitute.
- Identify any checks that still need external tools or data. List the missing inputs for the checked revision.
- Determine whether the final commit preserves the answers of `c93e7fd` across 64 trees and 1,491 queries per mode.
  Distinguish changes since the base from differences with the historical recipe.

## Final handoff

1. Trace each criterion to merged tests or documentation. Retire this plan and verify the resulting commit.
   Run `mise run check`, `mise run docs` with web links and `mise exec -- hk check --all`.
   The supervisor repeats [both corpus comparisons](experiments/019-recipe-port/README.md#verify-a-revision)
   and [accounts for source links](engineering/docs/check-review.md#reconcile-source-links) on that commit.
2. After local checks and code review pass, the supervisor publishes the verified replacement for
   `a18545463425a97b8edd3b42ea342c52527cdf54`. Check that [pull request 29](https://github.com/kvokka/neo-grep/pull/29)
   targets `main` and its head matches the full reviewed commit ID. Mark it ready and leave it open.
3. Before claiming completion, confirm the open, ready state and link the results on that head
   from [Project checks](.github/workflows/checks.yml), [Git hooks](.github/workflows/git-hooks.yml),
   and [Laws and documentation](.github/workflows/laws-and-docs.yml).
   A draft, missing result, failure, or overrun keeps the handoff open. Verify any replacement head again.

## Constraints

Preserve search answers, command and Model Context Protocol contracts, cache locations, formats, and user data.
Keep the [project limits](engineering/laws/code.md), [Vale scope](engineering/laws/documentation.md),
[recorded revision](.engineering-principles.toml), and [Linux confirmation](docs/install.md).
Keep checks at least as strict. Preserve historical measurements and keep the optional environment catalog out of scope.
Use dedicated neo-grep worktrees. Keep private diagnostics in the T3 step. Leave out releases and merges to `main`.
