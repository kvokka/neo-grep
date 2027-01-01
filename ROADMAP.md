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
| 2027-01-01 | [`Please keep the confirmation of the Linux installation`](https://github.com/kvokka/neo-grep/issues/27) | The guide and its check identify the verified installation. |
| 2027-01-01 | [`If a later change affects the walkthrough, verify it again before updating the record.`](https://github.com/kvokka/neo-grep/issues/27) | The record covers the steps readers follow at final review. |
| 2027-01-01 | [`The program performs its local checks and final review, then marks the PR ready.`](https://github.com/kvokka/neo-grep/issues/27) | The pull request leaves draft. |
| 2027-01-01 | [`Leave #29 open for the owner.`](https://github.com/kvokka/neo-grep/issues/27) | The owner receives the open pull request with results for its final commit. |

## Milestone 13. Report failed builds and verify index use

1. Restore [ShellCheck](hk.pkl) for all handwritten scripts, including the 13 exclusions in
   experiments 047 through 050. Preserve the arguments and meaning of each run and the published results.
2. Make [index builds](docs/indexes.md#what-stays-on-disk) report every failed write and cleanup.
   Keep each failed index intact. A semantic rebuild may recover from damaged input.
   It must never hide a publication failure by trying again. Check both writers through the command,
   including simultaneous failures, interruption with an empty cache path, and retry.
3. Make the [download check](scripts/check_downloads.py) stop its whole job on timeout or interruption,
   including the final retry. Keep verified files and prevent late writes.
4. Reject [semantic fallback](src/search/mod.rs) in the [index check](scripts/check_indexes.py)
   even when a read started and the answer matches a walk. Save enough evidence to tell which search answered.
   The [previous results](https://github.com/kvokka/neo-grep/tree/ccaa712eebafbd71249587bd659e80155dd3409f)
   omit that distinction for four semantic answers.
5. Repeat the [concurrent tasks](engineering/docs/index-and-installation-checks.md#repeated-process-checks)
   under load with the executable they build. Trace failures and passes to revisions, including
   [publication](src/index/build.rs) before and after `7d3277e` and cleanup before and after `e798b0b`.
   Separate fresh reproductions from [missing historical evidence](engineering/docs/index-and-installation-checks.md#earlier-review-scope).
6. Verify one [fresh Linux installation](docs/install.md#verify-a-disposable-installation) of the repaired candidate.
   Check the tool selections, download recovery, locked build, file and link collisions, competing writers,
   and all three offline searches with the same binary. Save the results before cleanup.

## Next milestone. Confirm the run and finish the review

Keep the [installation record](docs/install.md) until the full run succeeds. Then update it and
[its check](scripts/test_checks.py) together. Link the candidate, version, completion time, and results
in the [review guide](engineering/docs/index-and-installation-checks.md).
On the merged branch, recheck each criterion and the applicable laws and standards.

## Evidence still needed

- Identify which original findings and mutations have results tied to a commit. Repeat each reproducible check
  that lacks evidence. Identify any missing inputs and keep unsupported claims out of the report.
- Check whether both [external benchmarks](src/search/parity.rs) run with the [pinned trees](experiments/bench/README.md)
  and [reference data](experiments/019-recipe-port/README.md#files). Outside the default suite, record
  the inputs, results, or exact blockers. Don’t count a skipped test as a pass.
- Account for each unsupported target in the final link report. Check the three escaped newlines in
  [experiment data](experiments/051-agent-names/names/names-opus-semble.jsonl) and two dependency references
  in the [site](docs/site.sh) and [video](video/introduction/package.json). Keep reader links in scope.

## Final handoff

After verifying the merged work, retire the temporary plan. Run `mise run check`, `mise run docs`
with web links and `mise exec -- hk check --all` on the resulting commit. Complete final review.
The workflow then pushes that commit to [pull request 29](https://github.com/kvokka/neo-grep/pull/29)
for `main` and marks it ready for review.

The supervisor verifies the head and resolves any failures. Link [Project checks](.github/workflows/checks.yml),
[Git hooks](.github/workflows/git-hooks.yml), and [Laws and documentation](.github/workflows/laws-and-docs.yml)
for that exact commit. Repeat the checks for any replacement head.
A draft, missing results, or an overrun leaves the handoff open. Leave the pull request open for the owner.

## Constraints

Preserve search answers, command and Model Context Protocol contracts, cache locations, formats, and user data.
Keep the [project limits](engineering/laws/code.md), [Vale scope](engineering/laws/documentation.md),
and [recorded revision](.engineering-principles.toml). Keep all checks at least as strict.
Use dedicated neo-grep worktrees. Keep private diagnostics in the T3 step.
Leave out the optional environment catalog, releases, and merges to `main`.
