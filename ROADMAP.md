# Roadmap

[Goal and pull request scope](https://github.com/kvokka/neo-grep/issues/27)

## Owner directions

| Received | Direction | Ends when |
| --- | --- | --- |
| 2027-01-01 | `привести проект в соответствие с инженерными принципами` | The project meets the [recorded Engineering Principles revision](.engineering-principles.toml) and reviewers can verify the results. |
| 2027-01-01 | `результат - pr от neo-grep` | The owner can review the verified changes in a neo-grep pull request to `main`. |

## Milestone 2. Verify the Linux build

🧩 Give readers one list of prerequisites and a way to recover from a failed model download.

1. Check for the tools that [model downloads](scripts/fetch-models.sh) need before writing to disk.
   Test that a failed transfer preserves existing files and that a retry works.
2. Follow the [installation guide](docs/install.md) from a clean Linux environment.
   Build the binary, check its version and run the [first search](docs/first-search.md) outside the checkout.
3. Give reviewers the comparison from `6077f40866279a3433fc75ae4cef91c192e58c26` to
   `e6c2cd11e69bfeff036a497b73de03359f2cf5a6` and links to the tests and instructions for each result.
   Run `mise run check` and `mise run docs` with web links.

## Review the final commit

Add the evidence to [pull request 29](https://github.com/kvokka/neo-grep/pull/29) once it contains the final changes.
Mark it ready for review to start the [hosted checks](.github/workflows/checks.yml).
Verify the project, hooks, and documentation jobs on that commit. A draft skips those jobs.
Resolve failures and link the results before handing the open pull request to the owner.

## Constraints

Keep search results, command output, the Model Context Protocol (MCP) contract and user data intact.
Preserve the [check budgets and model limits](engineering/laws/code.md) and
[documentation scope](engineering/laws/documentation.md). Keep every check at least as strict.
Confine edits to dedicated neo-grep worktrees. Leave releases and merges to `main` to the owner.

## Open question

The owner can opt in to a local copy of the shared catalog of environment variables.
Leave the catalog out pending that choice. In either case, keep the [project defaults](mise.toml)
of 600 seconds for the full check and 300 seconds per test.
