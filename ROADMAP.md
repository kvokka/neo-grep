# Roadmap

[Goal and pull request scope](https://github.com/kvokka/neo-grep/issues/27)

## Owner directions

| Received | Direction | Ends when |
| --- | --- | --- |
| 2027-01-01 | `привести проект в соответствие с инженерными принципами` | The project meets the installed Engineering Principles rules and records the verified revision. |
| 2027-01-01 | `результат - pr от neo-grep` | The owner can review the verified changes in a neo-grep pull request to `main`. |

## Work in order

1. **Verify the project and correct gaps.** Compare the [recorded revision](.engineering-principles.toml)
   with `e6c2cd11e69bfeff036a497b73de03359f2cf5a6`. Check unchanged code too.
   Start with the checks themselves. Verify the search and index contracts, the command and agent interfaces,
   and the published instructions. Readers need to know which settings act on presence and which require a value.
   Check which link exceptions still cover addresses without a page for readers.
   Run the full review, `mise run check` and `mise run docs` before recording the revision.
   Keep the previous revision if any part remains unverified.
2. **Prepare the pull request.** Close any gaps in the evidence, including hosted checks.
   Link each result to a test or document and leave the pull request open for review.

## Constraints

Keep search results, command output, the Model Context Protocol (MCP) contract and user data intact.
Preserve the [check budgets and model limits](engineering/laws/code.md) and
[documentation scope](engineering/laws/documentation.md). Keep every check at least as strict.
Confine edits to dedicated neo-grep worktrees. Leave releases and merges to `main` to the owner.

## Open question

The owner can opt in to a local copy of the shared catalog of environment variables.
Leave the catalog out pending that choice. In either case, keep the [project defaults](mise.toml)
of 600 seconds for the full check and 300 seconds per test.
