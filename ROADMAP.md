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
| 2027-01-01 | [`Please keep the confirmation of the Linux installation`](https://github.com/kvokka/neo-grep/issues/27) | The guide and its check identify the verified installation. |
| 2027-01-01 | [`If a later change affects the walkthrough, verify it again before updating the record.`](https://github.com/kvokka/neo-grep/issues/27) | The record covers the steps readers follow at final review. |
| 2027-01-01 | [`The program performs its local checks and final review, then marks the PR ready.`](https://github.com/kvokka/neo-grep/issues/27) | The pull request leaves draft. |
| 2027-01-01 | [`Leave #29 open for the owner.`](https://github.com/kvokka/neo-grep/issues/27) | The owner receives the open pull request with results for its final commit. |

## Milestone 12. Confirm the Linux installation and review the changes

1. Update the [installation record](docs/install.md) and its [check](scripts/test_checks.py) together.
   Use the [fresh run](https://github.com/kvokka/neo-grep/tree/ccaa712eebafbd71249587bd659e80155dd3409f)
   on [2cf01fb](https://github.com/kvokka/neo-grep/commit/2cf01fb3ee7e170f37b89eb429903a68d99e5421).
   It finished at `2027-01-01T18:45:21Z` on version `0.1.0`.
   Reject missing, hidden, repeated, misplaced, or inaccurate records.
2. Link the four results in the [review evidence](engineering/docs/index-and-installation-checks.md#linux-installation-records).
   Show how to check tool selection, download recovery, the locked build, index safety, and offline searches
   with the same binary. Link the [Rust test](src/index/tests.rs) that covers a write failure when cleanup also fails.
3. Check how the whole project applies the installed laws and standards. Include changes since the
   [revision update](https://github.com/kvokka/neo-grep/commit/e3acce7ce83b434819f7ae6c3b866b78571ed199).
   Trace each criterion to tests or documentation. Keep the limits of the
   [earlier review](engineering/docs/index-and-installation-checks.md#earlier-review-scope) visible.
4. Run `mise run check`, `mise run docs` with web links and `mise exec -- hk check --all`.
   Record the revision, skipped benchmarks, link coverage, and any gaps.

## Final handoff

After the build merges into the program branch, verify each criterion there.
Remove this temporary plan once the evidence covers the work. Check the final commit again
and mark [pull request 29](https://github.com/kvokka/neo-grep/pull/29) ready for review.
The supervisor resolves hosted failures and links [Project checks](.github/workflows/checks.yml),
[Git hooks](.github/workflows/git-hooks.yml), and [Laws and documentation](.github/workflows/laws-and-docs.yml)
for that commit. Check any replacement commit before handing it to the owner.

## Constraints and open questions

Preserve search results, command and Model Context Protocol contracts, cache locations, and user data.
Keep the [project limits](engineering/laws/code.md), [documentation scope](engineering/laws/documentation.md),
and required checks. Work in dedicated neo-grep worktrees. Leave private diagnostics in the T3 step.
Leave out the optional catalog, releases and merges to `main`.

Reviewers still need to know which original review and mutation results they can trace to a revision.
Keep new results separate from gaps in the original evidence. The work can proceed without further owner decisions.
