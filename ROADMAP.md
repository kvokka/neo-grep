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
   Test failed and interrupted transfers with a substitute for curl. Check that a retry works,
   partial files disappear, and completed downloads survive.
2. Check that the [build instructions](README.md#build) and [installation guide](docs/install.md)
   agree on prerequisites and that the [home page](docs/.vitepress/theme/Home.vue) shows the full build.
   Test the package version and the [first search](docs/first-search.md) with the built binary.
3. Prepare an isolated Linux environment for QA with `stand:up` and `stand:down`.
   Run `mise run check` and `mise run docs` with web links. Include the local results and links to evidence
   in the build summary. Give reviewers a way to repeat the Engineering Principles comparison from
   `6077f40866279a3433fc75ae4cef91c192e58c26` to `e6c2cd11e69bfeff036a497b73de03359f2cf5a6`.
4. QA checks out the candidate commit after cloning and verifies it before setup.
   Check the missing tool message, recovery from an interrupted download, the real downloads,
   the locked release build, and the first search offline outside the checkout.
   Keep the installation guide's verification date until the complete procedure succeeds.

## Review the final commit

After QA, the program adds the evidence to [pull request 29](https://github.com/kvokka/neo-grep/pull/29)
once it contains the final changes.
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
