# Roadmap

[Goal and pull request scope](https://github.com/kvokka/neo-grep/issues/27)

## Owner directions

| Received | Direction | Ends when |
| --- | --- | --- |
| 2027-01-01 | `привести проект в соответствие с инженерными принципами` | Reviewers can verify compliance with the [recorded revision](.engineering-principles.toml). |
| 2027-01-01 | `результат - pr от neo-grep` | The owner can review the changes and evidence in an open neo-grep pull request to `main`. |

## Program directions

| Received | Direction | Ends when |
| --- | --- | --- |
| 2027-01-01 | [`proceed to final checks.`](https://github.com/kvokka/neo-grep/issues/31) | The program finishes local checks and final review. |
| 2027-01-01 | [`Please keep the confirmation of the Linux installation`](https://github.com/kvokka/neo-grep/issues/27) | A complete run verifies the replacement record. |
| 2027-01-01 | [`If a later change affects the walkthrough, verify it again before updating the record.`](https://github.com/kvokka/neo-grep/issues/27) | The record covers the steps readers follow at final review. |
| 2027-01-01 | [`The program performs its local checks and final review, then marks the PR ready.`](https://github.com/kvokka/neo-grep/issues/27) | The pull request leaves draft. |
| 2027-01-01 | [`Leave #29 open for the owner.`](https://github.com/kvokka/neo-grep/issues/27) | The owner receives the open pull request with results for its final commit. |

## Milestone 10. Protect user files and verify the Linux build

1. Keep the executable stable while the [hooks](hk.pkl) and [tasks](tasks.toml) run tests and examples.
   Repeat the affected commands under load. Check child calls and automatic index builds.
2. Protect unrelated files and links when [text](src/index/build.rs) and [semantic](src/search/store.rs)
   writers publish indexes. Check successful builds, interrupted writes, failures and retries with an empty
   [cache path](docs/indexes.md#ng_index_dir). Preserve writer exclusion and private permissions.
3. Check every [protocol version](tests/mcp.rs) and verify that [refused rewrites](tests/ast.rs) leave the tree intact.
4. Make [stand recovery](scripts/stand.py) explain lost access after interruption and exit 75.
   Preserve the reservation and other profiles through refusal, retry, and cleanup.
5. Isolate mise from host and parent settings. Verify the [project tools](mise.toml), locked release,
   shared writes and offline searches on one clean Linux candidate. Record the effective inputs and compare
   the release paths before and inside isolation. Hide private prefixes.
6. Correct the [review evidence](engineering/docs/index-and-installation-checks.md#earlier-review-scope).
   Trace the local checks on `affe840` to the first review loop before `e3acce7`.
   Distinguish those results from later tests and hosted checks.

## Next milestone

Keep the current confirmation until the Linux run succeeds. Then update the
[installation record](docs/install.md) and its [check](scripts/test_checks.py) together.
Link the run in the review evidence.
The [earlier run](engineering/docs/index-and-installation-checks.md#linux-installation-records) establishes
the offline answers and source checksum. It leaves the effective configuration and release paths unverified.

## Final review and handoff

Verify each criterion on the merged branch. Run `mise run check`, `mise run docs` with web links
and `mise exec -- hk check --all` on the final commit. Link evidence by revision in
[pull request 29](https://github.com/kvokka/neo-grep/pull/29).
Keep the limits of the local results on `3f0f899` visible. The suite skipped two tests that need benchmark repositories.
The link checker used its cache and reported five unsupported targets.
Identify gaps in the original review and mutation records. GitHub returned zero runs for `affe840`.

After review, mark the pull request to `main` ready. The supervisor resolves hosted failures
and links [Project checks](.github/workflows/checks.yml), [Git hooks](.github/workflows/git-hooks.yml),
and [Laws and documentation](.github/workflows/laws-and-docs.yml) for the final commit.
If the head changes, verify the new commit. Keep the pull request open.

## Constraints and open questions

Preserve search results, command and Model Context Protocol contracts, cache locations, and user data.
Keep the [project limits](engineering/laws/code.md), [documentation scope](engineering/laws/documentation.md),
and required checks. Work in dedicated neo-grep worktrees. Leave private diagnostics in the T3 step.
Leave out the optional catalog, releases and merges to `main`.

Reviewers still need to establish which original results survive and whether one clean run confirms
the project tools and release paths. The program can proceed without further owner decisions.
