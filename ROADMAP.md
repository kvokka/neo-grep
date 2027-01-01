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

## Milestone 16. Protect files and detect incomplete checks

1. Give the [measurement scripts](experiments/047-final-measurement/README.md#files) private working space.
   Preserve the corpus, existing files, links, and other runs through setup failures, interruption, and cleanup.
   Keep the indexes available to the stages that need them.
2. Make every comparison in experiments 047 through 050 report failures to its caller.
   Check the status of each stage and parallel worker, including [batches in experiment 050](experiments/050-named-files/fuzz.sh).
   Keep the arguments, seeds, rounds, diagnostics, and published results.
3. Require real permission errors and terminal output in the [exact search tests](tests/exact_review.rs).
   Block a check that lacks the means to exercise its assertions.
4. Reject empty or incomplete [external comparisons](src/search/parity.rs).
   Require current results for the [pinned queries](experiments/bench/README.md) in both modes.
   Cover failures in the default suite with disposable inputs.
5. Stop [model installation](scripts/fetch-models.sh) when a directory or a link to one occupies a required filename.
   Preserve its contents. Check all four destinations and [explain recovery](docs/install.md#retry-a-download).
6. Complete the [evidence by revision](engineering/docs/index-and-installation-checks.md#earlier-review-scope).
   Repeat each reproducible check that lacks a result, including failed rendering and missing site output
   on both sides of [ca1ce3d](https://github.com/kvokka/neo-grep/commit/ca1ce3d79f5da4a5bf7ab4d7a15b25099097cb00).
   Identify missing inputs. Separate new observations from the original review.
7. Match each unsupported source link to its location and purpose. Check the three escaped newlines
   in [experiment data](experiments/051-agent-names/names/names-opus-semble.jsonl) and the two dependency
   references in the [site builder](docs/site.sh) and [video commands](video/introduction/package.json).
   Keep every reader link in scope.

## Next milestone. Confirm the installation and finish the review

Verify the [Linux procedure](docs/install.md#verify-a-disposable-installation) after the download repair.
Keep each run separate. Require complete verification before updating the confirmation and its check together.
Check the merged changes for compliance with the applicable laws and standards.

## Open questions for final review

- Identify which original findings still lack an observation tied to a revision. Report each gap and its cause.
- Determine whether the final commit preserves the results of `c93e7fd` on the same 64 trees and 1,491 queries.
  Compare both modes and distinguish any change from differences with the [historical reference](experiments/019-recipe-port/README.md#files).

## Final handoff

After checking each merged criterion, retire this plan. On that commit run `mise run check`, `mise run docs`
with web links and `mise exec -- hk check --all`. Account for every unsupported link and rerun both external comparisons.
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
