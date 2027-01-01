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
| 2027-01-01 | [`If a later change affects the walkthrough, verify it again before updating the record.`](https://github.com/kvokka/neo-grep/issues/27) | A full run of the current steps supplies the version and completion time. |
| 2027-01-01 | [`The program performs its local checks and final review, then marks the PR ready.`](https://github.com/kvokka/neo-grep/issues/27) | The pull request leaves draft. |
| 2027-01-01 | [`Leave #29 open for the owner.`](https://github.com/kvokka/neo-grep/issues/27) | The owner receives the open pull request with results for its final commit. |

## Milestone 8. Check a shared index from a fresh Linux profile

1. Make [stand setup](AGENTS.md#linux-installation-checks) print the commands to build the candidate
   and prepare a disposable Git repository. With [`NG_INDEX_DIR` empty](docs/indexes.md#ng_index_dir),
   run `ng index` first in one directory and then in its sibling. Keep both lock files and let the tree settle
   for more than two seconds. Explain in the index guide why new locks or recent Git rules can force
   a root search to walk until another build.
2. The printed commands must hold the first builder while it owns the lock. Keep the controls outside
   the repository. Release the builder after the sibling reports the busy writer and exits 0.
   Limit each wait and show how to stop both processes on failure. Prove that the first builder replaces the earlier text index.
   With automatic builds off, check that a traced root search uses the replacement and returns the same
   matches as a search with `NG_NO_INDEX` set. Compare the source bytes before indexing and after both searches.
   Run the commands as printed with the local build, without extra timing controls.
   Use the installed candidate for the [outstanding check](https://github.com/kvokka/neo-grep/issues/36).
3. Keep the [installation entry](docs/install.md) and [its check](scripts/test_checks.py) unchanged.
   The [offline check of the host copy](https://github.com/kvokka/neo-grep/blob/955ec35765e64fb5eb9cf2244bb7bfb609eb2a4e/offline-host-copy.txt)
   predates the [model checksum checks](https://github.com/kvokka/neo-grep/commit/ca766271652296bc9d52501a38b56f2b9e8cfd5e).
   The [later installation](https://github.com/kvokka/neo-grep/blob/c8f9ddaf2208bd1fde452bcb8921a9052a45c13d/model-install.txt)
   lacks a completion time. Have setup print commands for the end of a clean installation.
   After confirming isolation, three successful searches, and a matching source checksum,
   show the version and use `date -u` to report completion in Coordinated Universal Time (UTC).
4. Link each correction to its check in the [review evidence](engineering/docs/index-and-installation-checks.md).
   Keep results for each commit distinct. List missing evidence and save new results.

## Next milestone. Record the verified Linux installation

Update the guide and its check together from a complete run of the current procedure.
Keep verification open until the evidence ties the candidate, version, and UTC completion time to that run.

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
