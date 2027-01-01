# Roadmap

[Goal and pull request scope](https://github.com/kvokka/neo-grep/issues/27)

## Owner directions

| Received | Direction | Ends when |
| --- | --- | --- |
| 2027-01-01 | `привести проект в соответствие с инженерными принципами` | Reviewers can verify compliance with the [recorded revision](.engineering-principles.toml). |
| 2027-01-01 | `результат - pr от neo-grep` | The owner can review the verified changes in a neo-grep pull request to `main`. |
| 2027-01-01 | `For the next architect, use this evidence for the offline step and keep the namespace denial in the report.` | The review report distinguishes the two runs on the same binary. |
| 2027-01-01 | `If repeating the check, a process sandbox that blocks outbound connections works here. Keep host-only tools out of the product's dependencies.` | The offline check and dependency review for this update finish. |

## Milestone 3. Verify offline use and recover interrupted checks

🧩 Let Linux testers finish the [first search](docs/first-search.md) when the host denies a network namespace.

1. Update the [stand instructions](scripts/stand.py) to explain how to block outbound connections for the installed
   binary with a sandbox on the host. Leave offline use unverified if neither method can enforce isolation.
2. Check all three results and compare the example source before and after the searches.
   Use the independent result for [the tested build](https://github.com/kvokka/neo-grep/commit/01f5666ef1f0cb52629e6d393154fb7675f14ecc).
   After the full procedure succeeds, record the tested version and the time it finished in Coordinated Universal Time
   in the [installation guide](docs/install.md).
3. Make the [stand](AGENTS.md#linux-installation-checks) safe to restart or remove after an interruption
   while it records ownership or removes the profile. Test both interruptions and protect other directories.
4. Run `mise run check`, `mise run docs` with web links and the shared hooks.
   Link each correction to its evidence for reviewers.

## Final review

After verification, put the results in [pull request 29](https://github.com/kvokka/neo-grep/pull/29).
Mark it ready for review once it contains the final commit. Check the [project](.github/workflows/checks.yml),
[hooks](.github/workflows/git-hooks.yml), and [documentation](.github/workflows/laws-and-docs.yml) jobs on that commit.
Resolve failures and link the results before handing the open pull request to the owner.

## Constraints

Keep search results, command output, the Model Context Protocol (MCP) contract and user data intact.
Preserve the [check budgets and model limits](engineering/laws/code.md) and
[documentation scope](engineering/laws/documentation.md). Keep every check at least as strict.
Confine edits to dedicated neo-grep worktrees. Leave releases and merges to `main` to the owner.

## Open question

The owner can opt in to a local copy of the shared catalog of environment variables.
Leave the catalog out pending that choice. Keep the [project defaults](mise.toml)
of 600 seconds for the full check and 300 seconds per test.
