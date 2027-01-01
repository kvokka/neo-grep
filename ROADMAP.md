# Roadmap

[Goal and pull request scope](https://github.com/kvokka/neo-grep/issues/27)

## Owner directions

| Received | Direction | Ends when |
| --- | --- | --- |
| 2027-01-01 | `привести проект в соответствие с инженерными принципами` | Reviewers can verify compliance with the [recorded revision](.engineering-principles.toml). |
| 2027-01-01 | `результат - pr от neo-grep` | The owner can review the verified changes in a neo-grep pull request to `main`. |
| 2027-01-01 | `For the next architect, use this evidence for the offline step and keep the namespace denial in the report.` | The review report distinguishes the two runs on the same binary. |
| 2027-01-01 | `If repeating the check, a process sandbox that blocks outbound connections works here. Keep host-only tools out of the product's dependencies.` | The offline check and dependency review for this update finish. |
| 2027-01-01 | `proceed to final checks.` | Reviewers have results for the final commit in [pull request 29](https://github.com/kvokka/neo-grep/pull/29). |

## Milestone 4. Verify the installation guide and prepare the review

🧩 Check the [command for a copy on the host’s search path](docs/install.md#check-offline-use).
The [automated check](scripts/test_checks.py) inspects its arguments.
The [offline result](https://github.com/kvokka/neo-grep/tree/3f4772a6a1e9737c5f60c45d426ba99cb586104f)
covers the separate command for a disposable installation.

1. Review the whole project under the [recorded revision](.engineering-principles.toml), including changes
   since the first review. Close gaps in tests and instructions. Keep the revision fixed.
2. Help Linux readers confirm which copy of `ng` runs and when to stop if isolation fails.
   Check that the published host command selects that copy even with spaces in the path.
   Keep the sandbox optional. Test both a missing launcher and a refusal to start.
3. Run `mise run check`, `mise run docs` with web links and `mise exec -- hk check --all`.
   Link each correction to a test or guide and record the commit and results for reviewers.
4. Verify the host command with the installed release in an empty directory outside the checkout.
   Confirm that the host blocks outbound connections. Compare the version, the three
   [search results](docs/first-search.md), and the original source bytes.
   Record the completion time in Coordinated Universal Time (UTC).

## Final review

After the milestone merges, check the final branch and add the evidence to
[pull request 29](https://github.com/kvokka/neo-grep/pull/29). Mark it ready for review.
Verify the [project](.github/workflows/checks.yml), [hooks](.github/workflows/git-hooks.yml),
and [documentation](.github/workflows/laws-and-docs.yml) results for that commit.
Resolve failures and link the results. Leave the pull request open.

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
