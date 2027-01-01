# Roadmap

[Goal and pull request scope](https://github.com/kvokka/neo-grep/issues/27)

## Owner directions

| Received | Direction | Ends when |
| --- | --- | --- |
| 2027-01-01 | `привести проект в соответствие с инженерными принципами` | Reviewers can verify compliance with the [recorded revision](.engineering-principles.toml). |
| 2027-01-01 | `результат - pr от neo-grep` | The owner can review the changes and their evidence in an open neo-grep pull request to `main`. |
| 2027-01-01 | [`proceed to final checks.`](https://github.com/kvokka/neo-grep/issues/31) | Reviewers can follow the checks for the final commit of [pull request 29](https://github.com/kvokka/neo-grep/pull/29). |

## Milestone 7. Protect shared indexes and Linux installations

1. Restore the [Linux verification record](docs/install.md) from `8e6faec1`
   and align the [installation check](scripts/test_checks.py). Keep later evidence separate pending approval.
2. With [an empty cache path](docs/indexes.md#ng_index_dir), builders in different directories can write
   the same index at the repository root. Limit each shared output to one writer. Check contention, recovery,
   and later searches with real processes. Preserve where each command reads and writes.
3. Reject missing or invalid [model downloads](scripts/fetch-models.sh) before replacing any good copy.
   Check recovery after a successful transfer that returns unusable data.
4. When [stand setup](AGENTS.md#linux-installation-checks) lacks access to its state directory,
   exit with code 75 and explain how to retry. Check that the refusal leaves existing data intact.
5. Link evidence for the Engineering Principles review from `6077f408` to `e6c2cd11`.
   Distinguish checks on `affe840` before [recording the revision](https://github.com/kvokka/neo-grep/commit/e3acce7ce83b434819f7ae6c3b866b78571ed199)
   from later runs. Identify any missing evidence. Show failures before each fix and passes after it.
   Repeat [index contention](docs/test_examples.py) and [Model Context Protocol (MCP) cancellation](tests/mcp.rs) under load.
   Give the final commit its own results for `mise run check`, `mise run docs` with web links,
   and `mise exec -- hk check --all`.

## Final review after integration

Publish the evidence in [pull request 29](https://github.com/kvokka/neo-grep/pull/29) and mark it ready for review.
Resolve failures and link the [project](.github/workflows/checks.yml), [hooks](.github/workflows/git-hooks.yml)
and [laws and documentation](.github/workflows/laws-and-docs.yml) results for the final commit.
If the commit changes, check the new one. Keep the pull request open. A draft or missing results leave this work open.

## Constraints

Preserve search results, the command and MCP contracts, cache locations, and user data.
Keep the [project limits](engineering/laws/code.md), [documentation scope](engineering/laws/documentation.md),
and all required checks. Confine changes to dedicated neo-grep worktrees. Leave releases and merges to `main` to the owner.
Keep private diagnostics in the T3 step.

## Open decisions

- Until the owner approves a change to the Linux verification record, keep `2026-12-31T13:43:18Z`
  for version `0.1.0`. The successful run on `8e6faec1` supplies evidence for that decision.
- The owner can opt in to a local copy of the shared catalog of environment variables.
  Leave it out pending that choice. Keep the [project defaults](mise.toml).
