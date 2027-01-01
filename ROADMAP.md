# Roadmap

[Goal and pull request scope](https://github.com/kvokka/neo-grep/issues/27)

## Owner directions

| Received | Direction | Ends when |
| --- | --- | --- |
| 2027-01-01 | `привести проект в соответствие с инженерными принципами` | Reviewers can verify compliance with the [recorded revision](.engineering-principles.toml). |
| 2027-01-01 | `результат - pr от neo-grep` | The owner can review the verified changes in a neo-grep pull request to `main`. |

## Milestone 6. Verify the installation and agent guides for review

🧩 Finish the Engineering Principles review with evidence that readers can check.

1. Match the [Linux installation record](docs/install.md) to the
   [clean installation and offline search](https://github.com/kvokka/neo-grep/blob/955ec35765e64fb5eb9cf2244bb7bfb609eb2a4e/offline-host-copy.txt).
   Use the tested version and the time the procedure finished. Keep the steps unchanged.
2. Help [agent users](docs/agents.md) tell when the server can cancel a search and when it can still reply.
   The [server](src/mcp.rs) can answer a semantic query itself or send it to a child process.
   Use the real server to check edits and cancellation on both paths. Check the fallback with `NG_NO_INDEX` set.
   Align the [user guide](README.md#ng-mcp), [architecture](ARCHITECTURE.md#ng-mcp),
   and [entry points](AGENTS.md#entry-points) with those results.
3. Review the whole project under the [recorded revision](.engineering-principles.toml),
   including changes since the first review. Run `mise run check`, `mise run docs` with web links
   and `mise exec -- hk check --all`. Give reviewers the commit, results, and a test or guide for each correction.

## Final review

🧩 Keep the namespace refusal and the separate sandbox result for the
[earlier build](https://github.com/kvokka/neo-grep/commit/01f5666ef1f0cb52629e6d393154fb7675f14ecc)
distinct from the check of the copy on `PATH`. Refer to the T3 step for details.

After integration, link the evidence in [pull request 29](https://github.com/kvokka/neo-grep/pull/29).
When the pull request leaves draft, verify the [project](.github/workflows/checks.yml),
[hooks](.github/workflows/git-hooks.yml) and [documentation](.github/workflows/laws-and-docs.yml)
results for its final commit. Resolve failures and leave the pull request open.

## Constraints

Keep search results, command output, the Model Context Protocol (MCP) contract and user data intact.
Preserve the [check budgets and model limits](engineering/laws/code.md) and
[documentation scope](engineering/laws/documentation.md). Keep every check at least as strict.
Confine edits to dedicated neo-grep worktrees. Leave releases and merges to `main` to the owner.

## Open decision

The owner can opt in to a local copy of the shared catalog of environment variables.
Leave it out pending that choice. Keep the [project defaults](mise.toml) of 600 seconds
for the full check and 300 seconds per test.
