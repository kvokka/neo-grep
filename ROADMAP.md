# Roadmap

[Goal and pull request scope](https://github.com/kvokka/neo-grep/issues/27)

## Owner directions

| Received | Direction | Ends when |
| --- | --- | --- |
| 2027-01-01 | `привести проект в соответствие с инженерными принципами` | The project meets the Engineering Principles rules for the revision below and records it after verification. |
| 2027-01-01 | `результат - pr от neo-grep` | The owner can review the verified changes in a neo-grep pull request to `main`. |

## First milestone

🧩 Use the Engineering Principles revision installed in Codex when planning began,
`e6c2cd11e69bfeff036a497b73de03359f2cf5a6`. Read its rules and standards from the plugin's Git history.
Report differences in other installations or later updates. They neither change the target nor prevent recording it.

1. Compare the [recorded revision](.engineering-principles.toml) with that target.
   Check the whole project, starting with the checks themselves. Correct confirmed gaps.
2. Verify the search and index contracts, the command and agent interfaces, and the published instructions.
   Help readers choose a private cache outside the source tree.
   Warn that empty `NG_INDEX_DIR` or `XDG_CACHE_HOME` values can put index and lock files in the source tree.
   Preserve how empty values and relative paths work.
   Check which link exceptions still cover addresses without a page for readers.
3. Complete the review and run `mise run check` and `mise run docs` before recording the target.
   Keep the previous revision if the review lacks either commit or any required evidence.
4. Link each result to a test or document in the pull request. Check the hosted results for the proposed commit,
   resolve failures and leave the pull request open for review.

## Constraints

Keep search results, command output, the Model Context Protocol (MCP) contract and user data intact.
Preserve the [check budgets and model limits](engineering/laws/code.md) and
[documentation scope](engineering/laws/documentation.md). Keep every check at least as strict.
Confine edits to dedicated neo-grep worktrees. Leave releases and merges to `main` to the owner.

## Open question

The owner can opt in to a local copy of the shared catalog of environment variables.
Leave the catalog out pending that choice. In either case, keep the [project defaults](mise.toml)
of 600 seconds for the full check and 300 seconds per test.
