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

## Milestone 14. Check index recovery on Linux

The [installation commands](scripts/stand.py) cover collisions and competing writers.
They omit two recovery checks for the installed binary.
The [last installation](https://github.com/kvokka/neo-grep/tree/6251ac8f9b0e8852a63f15ffc7f5954743a27e15)
can’t confirm those recoveries.

1. Have `mise run stand:up` print both recovery commands before offline search.
   Use the same locked build in separate disposable Git trees with an empty `NG_INDEX_DIR`.
2. Force both writes to fail in one `ng index` call. Expect exit 2 and an error for each index.
   Check that both indexes and the source remain intact.
   Retry without the limit. Expect two replacements and unchanged answers.
3. Interrupt `ng index --only semantic` after it writes data. Check both old indexes, unrelated files
   and the partial file’s mode of `0600`. Retry with the partial file in place.
   Expect a new semantic index and the original text index. Compare the indexed answer with a walk.
4. Test the printed commands and the [instructions](docs/install.md#verify-a-disposable-installation) together.
   Keep the [existing comparisons](scripts/check_indexes.py). Require both recovery results in the same
   [saved record](docs/install.md#save-the-results) as the build, index checks, and offline searches.

## Next milestone. Confirm the installation

Keep the current [confirmation](docs/install.md) and [its check](scripts/test_checks.py) together until
one fresh run verifies the revised procedure. Then update both and link the candidate, version, completion
time, and results in the [review guide](engineering/docs/index-and-installation-checks.md).
Repeat the run if the instructions or expected results change again.

## Open questions for final review

- **Coverage of the merged branch.** Identify any gaps in the [project review](engineering/docs/index-and-installation-checks.md#project-review).
  Check the applicable laws and standards, including changes since the [recorded revision](.engineering-principles.toml).
  Distinguish [reproductions](engineering/docs/index-recovery-regressions.md) from observations missing
  in the [original records](engineering/docs/index-and-installation-checks.md#earlier-review-scope).
- **Search results on the final commit.** Check for differences from the base in both
  [external comparisons](src/search/parity.rs). Record the [pinned inputs](experiments/bench/README.md)
  and results or blockers outside the default suite. Distinguish changes since the base from differences
  with the [historical reference](experiments/019-recipe-port/README.md#files).

## Final handoff

After checking each criterion on the merged branch, retire this plan.
Run `mise run check`, `mise run docs` with web links and `mise exec -- hk check --all` on that commit.
Account for unsupported links and keep all reader links in scope. Complete final review.
The workflow then pushes that commit to [pull request 29](https://github.com/kvokka/neo-grep/pull/29)
for `main` and marks it ready for review.

The supervisor verifies the head and resolves any failures. Link [Project checks](.github/workflows/checks.yml),
[Git hooks](.github/workflows/git-hooks.yml), and [Laws and documentation](.github/workflows/laws-and-docs.yml)
for that exact commit. Repeat the checks for any replacement head.
A draft, missing results, or an overrun leaves the handoff open. Leave the pull request open for the owner.

## Constraints

Preserve search answers, command and Model Context Protocol contracts, cache locations, formats, and user data.
Keep the [project limits](engineering/laws/code.md), [Vale scope](engineering/laws/documentation.md),
and [recorded revision](.engineering-principles.toml). Keep all checks at least as strict.
Use dedicated neo-grep worktrees. Keep private diagnostics in the T3 step.
Leave out the optional environment catalog, releases, and merges to `main`.
