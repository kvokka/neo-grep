# Roadmap

[Goal and pull request scope](https://github.com/kvokka/neo-grep/issues/27)

## Owner directions

| Received | Direction | Ends when |
| --- | --- | --- |
| 2027-01-01 | `привести проект в соответствие с инженерными принципами` | Reviewers can verify compliance with the [recorded revision](.engineering-principles.toml). |
| 2027-01-01 | `результат - pr от neo-grep` | The owner can review the changes and their evidence in an open neo-grep pull request to `main`. |

## Program directions

| Received | Direction | Ends when |
| --- | --- | --- |
| 2027-01-01 | [`proceed to final checks.`](https://github.com/kvokka/neo-grep/issues/31) | The program finishes local checks and final review. |
| 2027-01-01 | [`Please keep the confirmation of the Linux installation`](https://github.com/kvokka/neo-grep/issues/27) | The installation guide and its check agree with the completed procedure. |
| 2027-01-01 | [`If a later change affects the walkthrough, verify it again before updating the record.`](https://github.com/kvokka/neo-grep/issues/27) | The published record covers the steps readers follow at final review. |
| 2027-01-01 | [`The program performs its local checks and final review, then marks the PR ready.`](https://github.com/kvokka/neo-grep/issues/27) | The pull request leaves draft. |
| 2027-01-01 | [`Leave #29 open for the owner.`](https://github.com/kvokka/neo-grep/issues/27) | The owner receives the open pull request with results for its final commit. |

## Milestone 9. Record the Linux installation and finish the local review

1. Update the [installation guide](docs/install.md) and [its check](scripts/test_checks.py) together.
   Use the [clean Linux installation](https://github.com/kvokka/neo-grep/blob/39f7611a44732876acc0aeb6248c938061361eb0/installation-time.txt)
   of version `0.1.0` on [commit `d4011d8`](https://github.com/kvokka/neo-grep/commit/d4011d8efc9ac510244b14377b6bc48840c05283).
   It finished at `2027-01-01T14:41:11Z`. Check that the guide has one exact record before the first step.
2. Update the [review evidence](engineering/docs/index-and-installation-checks.md) with the build and network isolation method.
   Tie the three offline searches and the source checksum to the same run.
   Give the [shared index results](https://github.com/kvokka/neo-grep/blob/39f7611a44732876acc0aeb6248c938061361eb0/shared-index.txt)
   their own entry. Keep earlier results with their own revisions.
3. Check how the whole project meets the applicable laws and standards. Cover the Engineering Principles
   changes from `6077f408` to `e6c2cd11` and all project changes since the [earlier review](engineering/docs/index-and-installation-checks.md#earlier-review-scope).
   Link each finding to a test or document. Keep the matching [revision](.engineering-principles.toml).
4. Run `mise run check`, `mise run docs` with web links and `mise exec -- hk check --all`.
   Give reviewers the commit and result of each check. Identify any gaps in the evidence.

## Final review after integration

Verify each criterion on the merged branch and remove this plan. Repeat the local checks on the final commit.
After review, link the evidence in [pull request 29](https://github.com/kvokka/neo-grep/pull/29)
and mark it ready for the owner.

The supervisor checks the [project](.github/workflows/checks.yml), [hooks](.github/workflows/git-hooks.yml)
and [laws and documentation](.github/workflows/laws-and-docs.yml) jobs that run when the draft ends.
The supervisor resolves failures and links the results for the final commit before reporting completion.
If the commit changes, check the new one.

## Constraints and open questions

Preserve search results, command and Model Context Protocol contracts, cache locations, and user data.
Keep the [project limits](engineering/laws/code.md), [documentation scope](engineering/laws/documentation.md),
and all required checks. Confine changes to dedicated neo-grep worktrees. Keep private diagnostics in the T3 step.
Limit work to confirmed gaps. Leave out the optional catalog, releases and merges to `main`.

The program can proceed without further owner decisions.
