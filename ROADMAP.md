# Roadmap

[Goal and pull request scope](https://github.com/kvokka/neo-grep/issues/27)

## Owner directions

| Received | Direction | Ends when |
| --- | --- | --- |
| 2027-01-01 | `привести проект в соответствие с инженерными принципами` | Reviewers can verify compliance with the [recorded revision](.engineering-principles.toml). |
| 2027-01-01 | `результат - pr от neo-grep` | The owner can review the verified changes in a neo-grep pull request to `main`. |

## Program directions

| Received | Direction | Ends when |
| --- | --- | --- |
| 2027-01-01 | `For the next architect, use this evidence for the offline step and keep the namespace denial in the report.` | The review report distinguishes the two runs on the same binary. |
| 2027-01-01 | `If repeating the check, a process sandbox that blocks outbound connections works here. Keep host-only tools out of the product's dependencies.` | The offline check and dependency review for this update finish. |
| 2027-01-01 | `proceed to final checks.` | Reviewers have results for the final commit in [pull request 29](https://github.com/kvokka/neo-grep/pull/29). |

## Milestone 5. Start the offline check with a private audit directory

🧩 Help Linux users check a copy of `ng` on `PATH` when nono can’t write to its usual audit directory.
The [installation guide](docs/install.md#check-offline-use) gives the fallback after the first launch.
The shell can fail to open before the user reaches the [first search](docs/first-search.md).

1. Show how to choose a private, writable directory for `XDG_STATE_HOME` before starting nono.
   Keep the audit log outside the isolated shell’s reach. Stop if setup fails.
2. Run the published steps in order in the [command checks](scripts/test_checks.py)
   and [examples](docs/test_examples.py). Check that the first launch uses the private directory
   and that the host keeps its previous settings after success or failure.
3. Repeat the host check with a clean installation of the candidate and real nono.
   Confirm that the shell opens with outbound connections blocked and selects the same binary and version.
   Check all three results and the original source bytes. Record the version and completion time
   in Coordinated Universal Time (UTC). Leave offline use unverified if isolation fails.

## Final review

🧩 Use the T3 step for the two results on [the earlier build](https://github.com/kvokka/neo-grep/commit/01f5666ef1f0cb52629e6d393154fb7675f14ecc).
Give the copy on `PATH` its own result.

Run `mise run check`, `mise run docs` with web links and `mise exec -- hk check --all` on the final commit.
Link the results and evidence for each correction in [pull request 29](https://github.com/kvokka/neo-grep/pull/29).
Mark it ready for review. Verify the [project](.github/workflows/checks.yml), [hooks](.github/workflows/git-hooks.yml),
and [documentation](.github/workflows/laws-and-docs.yml) results for that commit. Resolve failures and leave it open.

## Constraints

Keep search results, command output, the Model Context Protocol (MCP) contract and user data intact.
Preserve the [check budgets and model limits](engineering/laws/code.md) and
[documentation scope](engineering/laws/documentation.md). Keep every check at least as strict.
Confine edits to dedicated neo-grep worktrees. Leave releases and merges to `main` to the owner.

## Open decisions

- Keep the [installation record](docs/install.md) until the owner approves an update.
  Supply evidence of a clean installation, the tested version, and the time the full procedure finished in UTC.
- The owner can opt in to a local copy of the shared catalog of environment variables.
  Leave it out pending that choice. Keep the [project defaults](mise.toml)
  of 600 seconds for the full check and 300 seconds per test.
