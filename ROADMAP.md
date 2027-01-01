# Roadmap

[Goal and pull request scope](https://github.com/kvokka/neo-grep/issues/27)

## Owner directions

| Received | Direction | Ends when |
| --- | --- | --- |
| 2027-01-01 | `привести проект в соответствие с инженерными принципами` | Reviewers can verify compliance with the [recorded revision](.engineering-principles.toml). |
| 2027-01-01 | `результат - pr от neo-grep` | The owner can review the changes and evidence in an open neo-grep pull request to `main`. |
| 2027-01-02 | [`Keep the reviewed changes on the program branch and carry the outstanding QA checks forward.`](https://github.com/kvokka/neo-grep/issues/39) | The new run confirms tool selection, the build, index safety, and offline use. |
| 2027-01-02 | `The stand must set up the conflicting ancestor itself, avoid a fallback walk on newly created files, and preserve clean text evidence without trailing interactive prompts.` | One run shows the conflicting setting, the selected inputs, both indexed searches, and clean output. |
| 2027-01-02 | `Rerun on a fresh installation.` | One fresh profile supplies all four results for the same candidate. |

## Program directions

| Received | Direction | Ends when |
| --- | --- | --- |
| 2027-01-01 | [`proceed to final checks.`](https://github.com/kvokka/neo-grep/issues/31) | The program finishes local checks and final review. |
| 2027-01-01 | [`Please keep the confirmation of the Linux installation`](https://github.com/kvokka/neo-grep/issues/27) | A complete run verifies the replacement record. |
| 2027-01-01 | [`If a later change affects the walkthrough, verify it again before updating the record.`](https://github.com/kvokka/neo-grep/issues/27) | The record covers the steps readers follow at final review. |
| 2027-01-01 | [`The program performs its local checks and final review, then marks the PR ready.`](https://github.com/kvokka/neo-grep/issues/27) | The pull request leaves draft. |
| 2027-01-01 | [`Leave #29 open for the owner.`](https://github.com/kvokka/neo-grep/issues/27) | The owner receives the open pull request with results for its final commit. |

## Milestone 11. Repeat the Linux installation and index checks

The [previous check](https://github.com/kvokka/neo-grep/issues/39) lacks reproducible evidence.
Keep the [installation record](docs/install.md) until a fresh run succeeds.

1. Have [stand setup](scripts/stand.py) create a distinct parent setting inside its own profile.
   Compare the [selected tools and versions](scripts/verify_tools.py) with the candidate. Reject outside settings.
   A new profile must leave earlier profiles intact.
2. Make the printed commands cover download recovery, the locked build, and both index collision cases.
   Let new files and locks settle [before rebuilding](docs/indexes.md#ng_index_dir).
   Show that the text and semantic searches use the indexes and match a walk.
   Keep the competing writers in a separate tree.
3. Preserve the original [index write error](src/index/build.rs) if cleanup also fails.
   Protect the earlier index and unrelated files on both failure paths.
4. Compare the actual release path and version before and inside [network isolation](docs/install.md#check-offline-use).
   Keep clean text from one run through the offline results and checksum. Close the shells before cleanup.

## Next milestone. Confirm the installation

After all four checks pass, update the installation record and its [check](scripts/test_checks.py) together.
Link the run, candidate, version, and actual completion time in the
[review evidence](engineering/docs/index-and-installation-checks.md#linux-installation-records).

## Final review and handoff

Check the merged branch for each criterion and each applicable law and standard.
Run `mise run check`, `mise run docs` with web links and `mise exec -- hk check --all` on the final commit.
Link results by revision in [pull request 29](https://github.com/kvokka/neo-grep/pull/29).
Identify skipped benchmarks, link coverage, and gaps in the [original review](engineering/docs/index-and-installation-checks.md#earlier-review-scope).
Keep new results separate from missing evidence.

After review, mark the pull request to `main` ready. The supervisor resolves hosted failures
and links [Project checks](.github/workflows/checks.yml), [Git hooks](.github/workflows/git-hooks.yml),
and [Laws and documentation](.github/workflows/laws-and-docs.yml) for the final commit.
If the head changes, verify the new commit. Keep the pull request open.

## Constraints and open questions

Preserve search results, command and Model Context Protocol contracts, cache locations, and user data.
Keep the [project limits](engineering/laws/code.md), [documentation scope](engineering/laws/documentation.md),
and required checks. Work in dedicated neo-grep worktrees. Leave private diagnostics in the T3 step.
Leave out the optional catalog, releases and merges to `main`.

Reviewers need to identify which earlier review and mutation results they can trace to a revision.
A fresh run must still show whether the same build passes each Linux check.
The program can proceed without further owner decisions.
