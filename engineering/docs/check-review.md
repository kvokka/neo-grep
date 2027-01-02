---
type: Guide
title: Trace the original project checks
description: Compare the recorded checks with later tests of the same revisions.
tags: [verification, testing]
---

# Trace the original project checks

Use the [original results](index-and-installation-checks.md#local-checks-before-the-revision-change)
to establish what passed before the project recorded Engineering Principles.
Use the comparisons below to see which defects the checks detect.

## Original review

The [plan at f6dd83a](https://github.com/kvokka/neo-grep/blob/f6dd83ae416544dfd7ad82fad5d77420098a28e7/ROADMAP.md)
covers the checks, search contracts, private caches, and link exceptions.
The [checks at ca1ce3d](https://github.com/kvokka/neo-grep/commit/ca1ce3d79f5da4a5bf7ab4d7a15b25099097cb00)
added three Python tests to the project checks and a local hook.
The [cache guide and examples at 9ef2d7c](https://github.com/kvokka/neo-grep/commit/9ef2d7c1259c9bd6b5f3e8e39670f8b55d4056aa)
added six examples covering private storage, paths, switches, and competing builds.
That change also removed the site address from the exclusions and moved the remaining exceptions into Lychee’s configuration.

The checkpoints around the local checks on 2027-01-01 match the tree of
[affe840](https://github.com/kvokka/neo-grep/commit/affe84080d7e9f46c045a7dfcbd4ee13d23c6158).
The totals cover 118 Rust passes with two skips, three Python checks, 12 examples, and 22 hook checks.
The [record change at e3acce7](https://github.com/kvokka/neo-grep/commit/e3acce7ce83b434819f7ae6c3b866b78571ed199)
changed `appliedCommit` alone and credits its parent with the passes.

The checkpoints lack the original edits, commands, and individual failure logs between snapshots.
They can’t identify every law finding, prove which mutations ran, or recover the responses from external sites.
The record omits hosted results for that parent.

## Later comparisons

These observations come from separate disposable extracts made with `git archive` on Linux Arm64 on
2027-01-01 Coordinated Universal Time (UTC), after the record change. Run the commands under `mise x --` with the project tools.
Use a fresh private home and restore each input before the next case.
The first comparisons use `f6dd83a` and its child `ca1ce3d`.

### Site output

Copy [the check tests](https://github.com/kvokka/neo-grep/blob/ca1ce3d79f5da4a5bf7ab4d7a15b25099097cb00/scripts/test_checks.py)
to the earlier copy. There, import `unittest.TestCase` as `TimedCase` because the earlier examples lack that class.
Keep the tasks and site checker from each revision.

```sh
python -B -m unittest scripts.test_checks.Checks.test_independent_docs
python -B -m unittest scripts.test_checks.Checks.test_site_links
python -B -m unittest scripts.test_checks.Checks.test_shared_pins
```

Each selection failed on the parent and passed on the child.
For the first test, the site builder printed `failed-build` and exited 1.
Cargo, Python and the prose checker logged their calls and returned success.
The disposable `mise run docs --offline` must fail and still invoke both independent checks.
Both revisions exited 1 and called the examples. The parent skipped prose. The child called `check-docs --offline`.

For the second test, the builder returned success. Lychee 0.24.2 warned about unmatched patterns
and the earlier checker accepted both missing pages. To isolate each failure, repeat `./docs/check.sh`
with the test’s valid `#help` links in both pages before each change. Expect success in the first case and failure in the others.

| Input in `docs/.vitepress/dist` | Exit on `f6dd83a` | Exit on `ca1ce3d` |
| --- | --- | --- |
| Both pages intact | 0 | 0 |
| Remove `index.html` or truncate it to zero bytes | 0 each | 1 each, naming `index.html` |
| Remove `indexes.md` or truncate it to zero bytes | 0 each | 1 each, naming `indexes.md` |
| Link to `#bad-html` in HTML | 1 | 1 |
| Link to `#bad-markdown` and `absent.md` in Markdown | 1 | 1 |
| Break both formats together | 1, all three errors | 1, all three errors |

### Pins and test isolation

The third selection required Vale 3.33.2. It stopped at `linux-arm64-musl` on the parent.
Comparing every Vale platform address in `mise.lock` with `mise.toml` also found 3.33.1 on
`linux-x64-baseline`, `linux-x64-musl` and `linux-x64-musl-baseline`. All matched on the child.

On `ca1ce3d`, repeat `test_shared_pins` with each change alone. Each exited 1 at the changed pin.
The unchanged selection exited 0. These checks compare declarations without downloading artifacts.

- Change the first ast-grep crate pin to `=0.51.3`.
- Replace `@v` with `@old-v` in the shared job in each of the two workflow files for hooks and laws.
- Shorten the site workflow revision by four characters.
- Change its first digit from `5` to `0` in `docs/site.sh` or the video package’s update command.

Run `NG_REFERENCE_DIR=export TEST_BUDGET_SECONDS=300 python -B scripts/test.py -E 'test(=probe)'`
with a Cargo double. Return one test named `probe` for `nextest list`. Log the variable at both calls
and fail `nextest run` if it survives. Resolve `mise which` from the tool path.
Both calls inherited `export` on the parent and the runner exited 1. Both lacked it on the child and the runner exited 0.

For Python, put an unused executable named `ng` on the path. In `probe.py`, derive `CheckBudget` from
`docs.test_examples.Shop`. In `test_limit`, raise `SIGALRM` if the test installed a handler.
Run `python -B -m unittest probe.CheckBudget.test_limit` with `TEST_BUDGET_SECONDS` set to 0 and then 300.
Both runs should fail. The parent passed both without a timer. The child rejected zero at setup and raised
`TimeoutError` on the signal. This exercises the handler without waiting for the deadline.

### Structural queries

Use the [fixture setup](https://github.com/kvokka/neo-grep/blob/ca1ce3d79f5da4a5bf7ab4d7a15b25099097cb00/tests/ast.rs)
through the write of `other/broken.h`, including `src/nul.ts`. From each tree run ast-grep 0.51.4.

```sh
ast-grep run -p 'console.log($$$)' --json=stream
ast-grep run -p 'console.log($$$)' -l markdown --json=stream
ast-grep run -p 'throw new Error($M)' --json=stream
```

Both revisions returned 7, 2 and 12 matches for `log-any-language`, `md-meta` and `throw-any-language`.
Each included `other/notes.md` at zero-based lines 2 and 4. The parent expected the archived counts
of 5, 0 and 10. The child checks both lines and adds two to each count. The archive retains the original counts.
The child moves the fixture out of Cargo’s target directory. To check the counts and the index,
run this selection with the pinned models and the original `tests/fixtures/ast/queries.jsonl`.
Then empty that file in each disposable copy and repeat.

```sh
mise run test -- --test ast -E 'test(=prefilter_and_index_do_not_change_the_result)'
```

With intact input the parent exited 100 because it found seven matches and expected five. The child passed.
With empty input the parent passed without comparing a query. The child exited 100 with
`no structural queries in queries.jsonl`. Each run selected one test and left out three.

### Cache and agent examples

Run `python -B -m unittest docs.test_examples.Shop.test_documented_settings` with the source and README
from each revision. Each original page passed. With the `affe840` index guide, `9ef2d7c` missed the
code span around `HOME`. The [parser at 192d8ee](https://github.com/kvokka/neo-grep/commit/192d8ee8c16013bb63f474581e0630d9d8c26f8d)
and `affe840` accepted it. With a plain `HOME` heading, replace `An empty or missing` with `A missing`.
The check should flag the missing empty value. It passed on `ca1ce3d` and failed on all three later revisions.

Run `python -B -m unittest docs.test_examples.Shop.test_agent` with a disposable `ng mcp` double.
Return the documented tools and parameter schemas, then a text result containing `shop.rs:3:5: charge(order)`.
All four revisions passed. Raise the lower limit for `search.k` from 0 to 1.
The earlier `ca1ce3d` check accepted it. Each later check rejected it. This tests the assertions alone.

For the uninstall link, copy the line linking to `indexes.md#what-stays-on-disk` from `affe840`
into a disposable `install.md`. Run `lychee --offline --include-fragments --no-progress install.md`.
With [the guide at d13e0c8](https://github.com/kvokka/neo-grep/commit/d13e0c864bedd5864ef7bb58f1c9b58d9613d386),
Lychee exited 2 with `Cannot find fragment`. With the restored heading at `affe840`, it exited 0.
The earlier uninstall page linked to the file without a fragment.

## After the record

The [reference and output mutations](index-and-installation-checks.md#new-negative-checks) identify
the missing collections, missing score and extra summary at `c1a5e64`.
The [installation and writer checks](index-and-installation-checks.md#installation-and-shared-writes)
compare invalid transfers, access errors, and overlapping builds.
The [later regressions](index-recovery-regressions.md) trace publication failures, protocol mutations,
process cleanup and incomplete records to their own revisions. None can establish an earlier run.

## Repairs through e1371ec

Start with the [shared revision changes](index-and-installation-checks.md#shared-revision-changes)
and [project review](index-and-installation-checks.md#project-review).
Run `git diff --stat dae55a2 e1371ec` to see what changed after the previous installation review.
The table maps the laws and standards to the later checks. The [recorded comparisons](#failure-cases-by-revision)
give the inputs and outcomes for the cases that ran on each side of a repair.

| Rules | Revision and evidence |
| --- | --- |
| Development, integrations, and the [project code rules](../laws/code.md) | At `6aded12`, [download tests](../../scripts/test_tasks.py) cover conflicts and failed replacements at every destination. `test_missing_after_last_transfer` moves a completed file before the final check. The task must fail and identify the missing path. |
| Commands, checks, and [experiments](../laws/experiments.md) | At `6aded12`, [batch](../../scripts/test_batches.py) and [stage](../../scripts/test_stages.py) tests require experiments 047 through 050 to report worker and stage errors. See [the later comparisons](#named-files-and-match-output) at `92092a8` for JSON output, named files, and seeds. |
| Irreversible actions and test isolation | In the [measurement tests](../../scripts/test_measurements.py) at `6aded12`, run `test_setup_failure`, `test_overlap_and_interruption`, and `test_fuzzer_scratch`. Check that setup errors stop sampling, concurrent copies use distinct directories, and interruption removes each private copy. The fuzzers must leave existing data alone. |
| Verification and tests | At `6aded12`, [exact search cases](../../tests/exact_review.rs) 12 and 19 require permission errors on a directory and a file. Case 21 requires a terminal, the headings, and a successful exit. The [prerequisite tests](../../tests/exact_review/prerequisites.rs) reject readable inputs and missing or faulty terminal helpers. |
| Shared and project experiments, test coverage | At `6aded12`, [export tests](../../src/search/parity/benchmark.rs) require stems, files, and complete query output in both modes. The [scoring tests](../../scripts/test_comparison.py) reject stale files, missing checksums, and changes to query order or count. |
| Documentation, verification, and site checks | `6aded12` and `466d66f` added [link exceptions](#reconcile-source-links) for machine inputs and corrected the package pattern. The [project documentation rules](../laws/documentation.md) keep published conclusions in Vale. The [verification standard](index-and-installation-checks.md#changes-after-the-record) requires a fresh run after the download changes. |

At `e1371ec`, run `mise run test:checks -- -k test_isolated_inputs -k test_stand_guide`.
The [tokenizer test](../../scripts/test_isolation.py) runs the printed block with local payloads.
It rejects an unrelated transfer error, an invalid retry, and a write through the link.
Compare the [separate live exercise](index-and-installation-checks.md#tools-and-release) with that test.
The [installation record](index-and-installation-checks.md#linux-installation-records) covers the fresh build.

## Required checks

Use the [test prerequisites](../../README.md#test-prerequisites) and the four pinned files.
Run from the project root. Keep the commit, counts, skipped tests, elapsed time, and errors with each result.

```sh
git rev-parse HEAD
mise run test:checks -- -k Measurements -k Stages -k Batches -k Comparison -k Accuracy -k Daemon -k Hooks \
  -k test_saved_installation_bytes -k test_replacement_failure -k test_missing_after_last_transfer
mise run test -- -E 'binary(exact_review) & (test(/^finding_(12|19|21)_/) | test(prerequisites::)) | test(search::parity::benchmark::) | test(closed_pipe) | test(=accuracy_requires_a_real_index_read)'
```

For the external runs, see [experiment 019](../../experiments/019-recipe-port/README.md#verify-a-revision).
The default checks use disposable trees. The [batch tests](../../scripts/test_batches.py) hold workers
at pipes until the entire batch arrives. Check the calls, completions, and diagnostics together.
The [measurement tests](../../scripts/test_measurements.py) supply a private home and replace the expensive tools.
Don’t run an earlier cleanup script in your own directories.

### Benchmark safeguards

On 2027-01-02 UTC, disposable inputs on Linux Arm64 exposed these failures at `cf3640f`.
The last column describes the checks at `0e6a928`. These observations cover the drivers and their
failure paths. They don’t update the archived measurements or verify the external corpora.

| Input | Before | After |
| --- | --- | --- |
| [Closed pipe](../../tests/grep_split.rs) with a readable last file | The test passed without running the search. | A read must fail with `PermissionDenied`. The full search exits 2 on the last file. Closing the reader after 100 bytes gives exit 0. |
| [Experiment 049](../../scripts/test_batches.py) with a caller’s export directory | Both Cargo calls inherited the destination. The substitute wrote `ng.kdl` and `tools.json`. | The launcher clears the export setting before invoking Cargo, and the directory contents match the original bytes after success or failure. |
| [Resident clients](../../scripts/test_daemon.py) with a neighbor on the shared address | The t3code client contacted the neighbor. The driver looked up memory by process name. | The run stops on a bind failure, a missing listener, or a different query address. The child that answers supplies the samples. Cleanup leaves the neighbor running. |
| [Accuracy](../../scripts/test_accuracy.py) after an empty build | The driver passed without an index. | Each indexed query needs a read from its own build. A walk or late error fails even with equal answers. The [Rust test](../../tests/search_index.rs) reads a real index and then damages it. |
| [Matching search errors](../../scripts/test_measurements.py) | Experiments 003 and 047 counted two empty answers with exit 2 as equal. Ordinary structural rejections passed. | The checks reject unexpected exits from either tool, including sorted searches and repetitions. They require exit 8 for `cpp-06` and reject it elsewhere. |
| [Fuzz workers](../../scripts/test_batches.py) with no answers or a signal after one answer | All four launchers passed after workers skipped some or all comparisons. | Each worker must report a positive count. The [worker tests](../../scripts/test_measurements.py) distinguish skips from unexpected errors, including failures on individual files. |
| [Paired scores](../../scripts/test_comparison.py) after removing the manifest | Experiment 019 printed intervals. | The scorers check the references, modes, stages and query order under each root’s checksums. A changed input blocks output. Complete exports pass on retry. |
| [One staged input](../../scripts/test_hooks.py) | The local hook missed the scorers, measurement driver, saved record recipe, and helper imports. | The hook selects the check for each file alone. Each broken input fails and each correction passes. |

The [server setup](../../experiments/bench/README.md#zvec-grep-server) links the pinned 0.3.1 source.
The process tests use a substitute with a shared default address across homes. They leave port 7999 alone.
Confirm the installed server and client behavior before using new timings.
See [paired exports](../../experiments/019-recipe-port/README.md#pair-two-verified-exports) for the bootstrap
and the separate checks for the older base.

### Failure cases by revision

The Linux Arm64 runs on 2027-01-01 UTC compared
`9385f8c8b528b0ab85e90dac27f6ac1ab02c2609`
with `6aded126996a6ab665de4481b0f9717205297b0d`.
Use disposable copies of the earlier sources with the later Python test modules.
Keep the original scripts, tools, and tasks. Use the transfer double
in [the download tests](../../scripts/test_tasks.py) with the pinned bytes.
Keep the copy and removal doubles in `test_rss_copy`.
Never run an old cleanup script on user data.

```sh
mise run test:checks -- -k Batches -k Stages -k Comparison -k test_replacement_failure -k test_missing_after_last_transfer \
  -k test_cold_builds -k test_failed_index -k test_accuracy -k test_rss_copy \
  -k test_measurements_reject_bad_samples -k test_stable_checks -k test_hyperfine \
  -k test_timing_children -k test_named_pipeline
```

Each refusal must fail the command. The test then checks what survived and whether retry works.

| Input | Earlier observation | Result after the change |
| --- | --- | --- |
| Put a directory or a link to one at each of four paths | All eight attempts exited 0 with missing build inputs. | Each stopped at the conflict and preserved the directory, link, and contents. |
| Refuse the final move after valid bytes arrive | All four errors lacked a path and retry instructions. | Each identified the path and kept the previous file. Every retry installed the verified files. |
| Move the first payload away during the fourth transfer | The task returned 0 with a missing file. | The task identified the missing input and failed. |
| Fail a test command, reproduction, or worker in a batch | The launcher returned 0 in nine failure cases. | The launcher returned failure in each case. Each successful run completed the original batches. |
| Fail each exact stage, or omit or misspell the part of experiment 049 | Earlier stages could fail before a successful last stage. Unknown parts passed. | Each failure stopped the run with the stage in the error. Invalid selections exited 2. |
| Populate the accuracy cache. Return exit 2 from an index build. | The old script cleared the accuracy cache. The launcher ran 14 builds. | The script preserved the cache. The first failed build stopped indexing. |
| Refuse the fresh binary copy | The old script continued and exited 0. | The failure stopped the run before sampling the copy. |
| Return different answers or an error from `ab` in experiment 048 | The tables printed differences and passed. The last pipeline command hid the error. | The comparisons returned failure. Equal no-match exits still passed. |
| Omit the checksum file or change hidden queries while scoring default results | Each default comparison passed. | Both failed. Scoring resumed after a complete export. |

In separate disposable copies of the Rust tests, replace the directory’s mode `000` with `0755`
and the file’s with `0644`. Point the terminal command at `./missing-script`.
Run the first selection below. All three passed on the earlier revision. All three failed on the later one
with the account or terminal prerequisite. With the original modes and helper, all three passed.

For the second selection, give `experiments/_cache/019` an empty `reference` directory and an empty
`stems.txt`. Both checks should fail. Both passed on the earlier revision. Both failed on the later one.

```sh
mise run test -- --test exact_review -E 'test(/^finding_(12|19|21)_/)'
mise run test -- --bin ng --run-ignored ignored-only -E 'test(/benchmark_(trees|queries)$/)'
```

For the build check, put the link to a directory at the fourth destination.
Use the retry outputs from `test_replacement_failure` in a disposable copy of the candidate sources.
On Linux Arm64, `mise x -- cargo build --locked --release` succeeded in 77 seconds with the pinned files.
The local transfer double supplied the data. This result leaves the [Linux installation record](index-and-installation-checks.md#linux-installation-records) unchanged.

### Named files and match output

On 2027-01-02 UTC, the Linux Arm64 checks compared `466d66faf7ebf28376ec8469171e67503b689be7`
with `92092a8042d94fedad63fa331183b0c25e060d8a`. Copy `scripts/test_measurements.py` from the later revision
into a disposable copy of the earlier tree. Run this command on both.

```sh
mise run test:checks -- -k test_named_measurements -k test_json_measurements -k test_fuzzer_mismatch
```

The tests run the Python scripts with small held-out files and doubles for Git, the search tools, and the timer.
The earlier stage checks recorded the schedule without running those scripts.
The earlier revision had five failures across three tests. All three passed on the later revision.

| Input | Earlier observation | Result after the change |
| --- | --- | --- |
| Run one round with an existing `big` directory | `flags.py` stopped with `NameError` after preparing its files. | All 17 named cases and 16 flag cases ran under `TMPDIR`. The tests left the existing `big` directory unchanged. |
| Vary the times for one match in JSON output. Include a summary in ripgrep output and omit it from `ng` output. | Both comparisons reported a difference. | Both passed. Changing a match, a count, or the order with `--sort path` failed the command. |
| Change the answer for seed 123 in `fuzz_big.py` and `fuzz_named.py` | Both failed and printed a path they had removed. | Both failed with the seed and left out the deleted path. |

## Reconcile source links

Use a clean checkout for each revision. Run `mise run docs` with web links.
Keep the source totals apart from those for the built site. Repeat the source selection with
the project’s version of `check-docs`. This command uses its list of text files and omits the same generated lockfiles.
It prints the commit, page count, verbose occurrences, and totals. Keep the output outside the checkout.

```sh
git rev-parse HEAD
mise x -- python -B - <<'PYTHON'
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(shutil.which("check-docs")).resolve().parent))
import docs

files = list(docs.project_files())
skipped = docs.lockfiles(files)
pages = [name for name in files if name not in skipped]
print(len(pages), "pages", len(skipped), "lockfiles omitted", flush=True)
subprocess.run(["lychee", "--cache", "--include-fragments", "--root-dir", ".",
                "--no-progress", "--mode", "plain", "-v", "--format", "json",
                "--", *pages], check=True, timeout=540)
PYTHON
```

Match each unsupported occurrence to a file and line on that commit, including repeated addresses.
Compare the sum with the full report. For a new occurrence, inspect its source and follow the reader’s link.
Fix broken reader links. Check [the exceptions](../../lychee.toml) for machine inputs.

Compare `git diff 9385f8c 6aded12 -- lychee.toml` with `git diff 6aded12 466d66f -- lychee.toml`.
The first change excludes prediction data and the Git package specifications.
The second writes the colon as `[:]` so Lychee stops reading part of its own pattern as a host.

On `942cb1a`, the source report counted 1,635 successes, 362 exclusions, five unsupported occurrences,
and zero errors. Repeat these searches on that revision and the review commit.

```sh
mise x -- rg -n -o -F -e '\nphp://stderr' -e '\nhttps://latest.nvm.sh' experiments/051-agent-names/names/names-opus-semble.jsonl
mise x -- rg -n -F 'git+https' docs/site.sh video/introduction/package.json
```

- In the [prediction data](../../experiments/051-agent-names/names/names-opus-semble.jsonl), lines 481 and 485
  contain the first string and 537 the second. The checker reads the last letter of the escaped newline
  as part of the scheme. The path exception leaves this machine input out of the scan.
- The [site script](../../docs/site.sh) on line 9 and the [video package](../../video/introduction/package.json)
  on line 6 pin a Git dependency. The second string ends with an escaped quote.
  Both package specifications count as exclusions. The checker still follows reader links in each file.

Check that the report no longer lists those five as unsupported.
A path exception removes a file before counting addresses. Don’t add three to the exclusion count.
Keep any remaining unsupported occurrences in the report.

## Final comparisons

The supervisor’s T3 journal entry at `2027-01-01T23:58:24Z` reports the results of `benchmark_trees` and `benchmark_queries`.
The sorted tree details and checksums of all 128 JSON files matched on `6aded12` and `c93e7fd`.
That comparison doesn’t cover [the changes at `92092a8`](#named-files-and-match-output) or the final head.
Repeat [experiment 019](../../experiments/019-recipe-port/README.md#verify-a-revision) on the base and final head.
Compare all 64 trees and 1,491 queries in each mode (default and hidden).
Report differences from the historical recipe apart from changes since the base.

On the reviewed commit, record `git rev-parse HEAD` and time each command below.
Keep the [project limits](../laws/code.md#checks) of 300 seconds per test and 600 seconds per check.

```sh
mise run check
mise run docs
mise exec -- hk check --all
```

Report each outcome, duration, skip, and blocker. Keep source links with web access separate from offline HTML and Markdown totals.
The supervisor repeats the comparisons and [link accounting](#reconcile-source-links) at handoff and checks hosted results on the published head.
