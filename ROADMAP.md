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
| 2027-01-02 | [`Use that complete run alone, ng 0.1.0 at 2027-01-01T22:04:29Z.`](https://github.com/kvokka/neo-grep/issues/43) | The [installation record](docs/install.md) and its check identify the [accepted run](engineering/docs/index-and-installation-checks.md#linux-installation-records) until a complete run replaces it. |
| 2027-01-02 | `Preserve it separately.` | Final review keeps the later failure in its T3 step separate from the accepted evidence. |
| 2027-01-02 | `Proceed to the verification record and final handoff. No main merge.` | The owner receives the open pull request for review. |

## Milestone 17. Confirm the Linux installation and finish the review

1. Match [the saved installation](https://github.com/kvokka/neo-grep/blob/9d124adcda8d3f06e89c70462332b91ee942daa7/linux-install.txt)
   to [the candidate](https://github.com/kvokka/neo-grep/commit/e1371eca42c3b02ac370da26feb241d1fdc86643).
   Confirm the build, 19 indexed answers, both recoveries, and all three offline searches.
   Match the saved bytes to the checksum the supervisor verified after cleanup.
   Keep the [tokenizer retry](https://github.com/kvokka/neo-grep/blob/9d124adcda8d3f06e89c70462332b91ee942daa7/model-destination.txt)
   separate from the installation record.
2. Check that the [procedure](docs/install.md#verify-a-disposable-installation) still matches that run.
   Update the confirmation and [its check](scripts/test_checks.py) together for version `0.1.0` at
   `2027-01-02T01:00:46Z`. Show readers how to [verify the saved bytes](engineering/docs/index-and-installation-checks.md#check-the-saved-bytes).
   Explain who checks the checksum after cleanup when the workflow manages the profile.
3. Bring the [project review](engineering/docs/index-and-installation-checks.md#project-review) through the merged changes.
   Trace each applicable law and standard to evidence, including the [download and comparison checks](engineering/docs/check-review.md#required-checks).
   Distinguish later reproductions from original observations.
4. Run `mise run check`, `mise run docs` with web links and `mise exec -- hk check --all`.
   Report results, skips and blockers for the commit under review.

## Open questions for final review

- Identify findings that lack evidence for the revision under review. Explain how missing inputs limit verification.
- Determine whether the final commit preserves the answers of `c93e7fd` on all 64 trees and 1,491 queries in each mode.
  Separate changes since the base from differences with the [historical reference](experiments/019-recipe-port/README.md#files).

## Final handoff

After verifying each merged criterion, retire this plan. Repeat all three local checks on that commit.
The supervisor [accounts for source links](engineering/docs/check-review.md#reconcile-source-links)
and checks both [external comparisons](src/search/parity.rs) on the same [pinned inputs](experiments/bench/README.md)
in default and hidden modes.

After final review the workflow publishes the commit and marks [pull request 29](https://github.com/kvokka/neo-grep/pull/29)
ready for review. Confirm that it targets `main`.
The supervisor confirms the published head and links [Project checks](.github/workflows/checks.yml),
[Git hooks](.github/workflows/git-hooks.yml), and [Laws and documentation](.github/workflows/laws-and-docs.yml)
for that commit. A draft, missing results, failures, or an overrun leave the handoff open.
Repeat verification for any replacement head. Leave the pull request open.

## Constraints

Preserve search answers, command and Model Context Protocol contracts, cache locations, formats, and user data.
Keep the [project limits](engineering/laws/code.md), [Vale scope](engineering/laws/documentation.md),
and [recorded revision](.engineering-principles.toml). Keep all checks at least as strict.
Use dedicated neo-grep worktrees. Keep private diagnostics in the T3 step.
Leave out the optional environment catalog, releases and merges to `main`.
