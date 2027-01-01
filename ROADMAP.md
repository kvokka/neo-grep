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
| 2027-01-02 | [`Use that complete run alone, ng 0.1.0 at 2027-01-01T22:04:29Z.`](https://github.com/kvokka/neo-grep/issues/43) | The record and its check agree with the [accepted run](https://github.com/kvokka/neo-grep/tree/9ab13fe8e768a396d5ceb12616596a8dc1e525c3). |
| 2027-01-02 | `Preserve it separately.` | The review distinguishes the Git transcript failure in the later attempt from the accepted evidence. |
| 2027-01-02 | `Proceed to the verification record and final handoff. No main merge.` | The owner receives the open pull request for review. |

## Milestone 15. Confirm the Linux installation

1. Match the [saved record](https://github.com/kvokka/neo-grep/blob/9ab13fe8e768a396d5ceb12616596a8dc1e525c3/recovery-record.txt)
   to [71b7ad5](https://github.com/kvokka/neo-grep/commit/71b7ad5b6bfaede4ff69c294a04c5e728fa99649).
   Check that later changes preserve the prerequisites, steps, defaults, and expected results.
2. Update the [installation guide](docs/install.md) and [its check](scripts/test_checks.py) together.
   Require one visible, exact confirmation before the first instruction.
3. In the [review guide](engineering/docs/index-and-installation-checks.md#linux-installation-records),
   link the build, all 19 indexed comparisons, both recoveries, and the offline search results from that run.
   Show readers how to check the saved bytes. Credit the supervisor for checking the checksum after cleanup.
   Identify where [automation](scripts/test_isolation.py) runs the printed cleanup commands.
4. Update the [project review](engineering/docs/index-and-installation-checks.md#project-review) for the branch under review.
   Trace the applicable laws and standards to checks, documents, and results by revision.
   Keep [new reproductions](engineering/docs/index-recovery-regressions.md) separate from gaps in the
   [original evidence](engineering/docs/index-and-installation-checks.md#earlier-review-scope).
5. Run `mise run check`, `mise run docs` with web links, and `mise exec -- hk check --all`.
   Report skipped tests, unsupported links, and any blockers for the reviewed commit.

## Open questions for final review

- **Coverage.** Identify any criteria that lack evidence on the merged branch. Include changes since the
  [revision update](https://github.com/kvokka/neo-grep/commit/e3acce7ce83b434819f7ae6c3b866b78571ed199).
- **Search results.** Check both [external comparisons](src/search/parity.rs) for differences between the base and final commit.
  Use the same [pinned inputs](experiments/bench/README.md) in default and hidden modes.
  Distinguish changes since the base from differences with the [historical reference](experiments/019-recipe-port/README.md#files).

## Final handoff

After verifying the merged work, retire this plan. Repeat the local checks on the final commit and complete review.
The workflow then pushes that commit to [pull request 29](https://github.com/kvokka/neo-grep/pull/29)
for `main` and marks it ready.

The supervisor checks the external comparisons and links [Project checks](.github/workflows/checks.yml),
[Git hooks](.github/workflows/git-hooks.yml), and [Laws and documentation](.github/workflows/laws-and-docs.yml)
for that head. Resolve failures and repeat verification for any replacement head.
A draft, missing results, or an overrun leaves the handoff open.

## Constraints

Preserve search answers, command and Model Context Protocol contracts, cache locations, formats, and user data.
Keep the [project limits](engineering/laws/code.md), [Vale scope](engineering/laws/documentation.md),
and [recorded revision](.engineering-principles.toml). Keep all checks at least as strict.
Use dedicated neo-grep worktrees. Keep private diagnostics in the T3 step.
Leave out the optional environment catalog, releases, and merges to `main`.
