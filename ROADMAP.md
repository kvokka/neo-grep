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
| 2027-01-01 | [`The program performs its local checks and final review, then marks the PR ready.`](https://github.com/kvokka/neo-grep/issues/27) | The pull request leaves draft. |
| 2027-01-01 | [`Leave #29 open for the owner.`](https://github.com/kvokka/neo-grep/issues/27) | The owner receives the open pull request with results for its final commit. |

## Milestone 8. Check a shared index from a fresh Linux profile

1. Make [stand setup](AGENTS.md#linux-installation-checks) print the commands to build the candidate
   and run two overlapping `ng index` commands from sibling directories in a disposable Git repository.
   With [`NG_INDEX_DIR` empty](docs/indexes.md#ng_index_dir), the second command must report the busy writer
   and exit 0 before the first finishes. Check that the first succeeds and a traced root query uses its index.
   Compare the matches with `NG_NO_INDEX` set and compare the source bytes before and after both searches.
2. Match the [installation record](docs/install.md) to the [verified host copy](https://github.com/kvokka/neo-grep/blob/955ec35765e64fb5eb9cf2244bb7bfb609eb2a4e/offline-host-copy.txt)
   of `0.1.0` at `2027-01-01T11:00:17Z`. Keep the [later installation check](https://github.com/kvokka/neo-grep/blob/c8f9ddaf2208bd1fde452bcb8921a9052a45c13d/model-install.txt)
   for the changed download requirements separate. Verify any further change to the procedure before updating the record.
3. Link each correction to its check in the [review evidence](engineering/docs/index-and-installation-checks.md).
   Keep results for each commit distinct. List missing evidence and save new results.

## Final review after integration

Apply Engineering Principles to the whole project in the final review. Include changes since the [revision review](engineering/docs/index-and-installation-checks.md#earlier-review-scope).
Run `mise run check`, `mise run docs` with web links and `mise exec -- hk check --all` on the final commit.
Link the evidence in [pull request 29](https://github.com/kvokka/neo-grep/pull/29) and mark it ready after final review.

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
