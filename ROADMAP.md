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
   and prepare a disposable Git repository. With [`NG_INDEX_DIR` empty](docs/indexes.md#ng_index_dir),
   run `ng index` first in one directory and then in its sibling. Keep both lock files and let the tree settle
   for more than two seconds. Explain in the index guide why new locks or recent Git rules can force
   a root search to walk until another build.
2. From those directories, overlap two `ng index` commands. The second must report the busy writer
   and exit 0 before the first finishes. Show that the first replaces the earlier text index.
   With automatic builds off, check that the root search uses the replacement and returns the same matches
   as a search with `NG_NO_INDEX` set. Compare the source bytes before indexing and after both searches.
   Check the order of the installation instructions locally and run the printed index commands with
   the local build. Use the installed candidate for the [outstanding check](https://github.com/kvokka/neo-grep/issues/36).
3. Match the [installation record](docs/install.md) to the [offline check of the host copy](https://github.com/kvokka/neo-grep/blob/955ec35765e64fb5eb9cf2244bb7bfb609eb2a4e/offline-host-copy.txt)
   of `0.1.0` at `2027-01-01T11:00:17Z`. The supervisor and the [milestone record](https://github.com/kvokka/neo-grep/blob/45686a8a0cce3d7eb41b9ef0086b24464d0401fb/ROADMAP.md)
   identify the build as `8e6faec`. The [later run on `73d74b7`](https://github.com/kvokka/neo-grep/blob/c8f9ddaf2208bd1fde452bcb8921a9052a45c13d/model-install.txt)
   covers the clone, downloads, and build but lacks a completion time.
   Verify any further change to the procedure before updating the record.
4. Link each correction to its check in the [review evidence](engineering/docs/index-and-installation-checks.md).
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
