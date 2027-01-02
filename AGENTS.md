# Working on neo-grep

`ng` gives AI coding agents exact, structural, and semantic code search in one Rust binary.
Aim to beat ripgrep, ast-grep, semble, and zvec-grep on their own tasks in accuracy, speed, and memory use.

## Rules

Run tools through mise, as in `mise x -- cargo build --release`. Use stable Rust from [mise.toml](mise.toml).
Read the rules for your task, including when your client lacks Engineering Principles.

- [Rust and models](engineering/laws/code.md)
- [Experiments and measurements](engineering/laws/experiments.md)
- [Documentation and Vale](engineering/laws/documentation.md)

## Entry points

| Task | Start here |
| --- | --- |
| Exact search | [Grep](src/grep.rs) handles ripgrep flags. [Patterns](src/grep/pattern.rs) and [literal queries](src/litquery.rs) narrow the search. [Workers](src/grep/worker.rs) search [file pieces](src/grep/piece.rs) under the [scheduler](src/grep/schedule.rs). [Printers](src/grep/printer.rs) format matches. |
| Structural search | [Ast](src/ast.rs) runs ast-grep patterns and scans. [Astquery](src/astquery.rs) finds literals that a match must contain. |
| File selection | [Scope](src/scope.rs) chooses between [indexed candidates](src/scope/candidates.rs) and a walk. |
| Disk index | [Index](src/index.rs) opens the file. See [construction](src/index/build.rs), [tables](src/index/table.rs), [freshness](src/index/freshness.rs), and [postings](src/index/postings.rs). |
| Semantic search | Start at [search](src/search/mod.rs). See [scope](src/search/walk.rs), [weights](src/search/recipe.rs), [ranking](src/search/rank.rs), [segments](src/search/segment.rs), and [storage](src/search/store.rs). |
| Model Context Protocol | [Server](src/mcp.rs) tries [`search::resident`](src/search/mod.rs) with `Resident`. On `None`, `search` joins `grep` and `ast` in the [child queue](ARCHITECTURE.md#ng-mcp). |

See [the architecture](ARCHITECTURE.md) for the query paths. For semantic search, trace the file and chunk rules to
experiments 017 and 031, ranking to 024, file vectors to 037, names to 040, and guessed names to 051.
The [benchmark harness](experiments/bench/README.md) covers the semble and t3code query sets.
Update [the baseline](BENCHMARKS.md) when a measurement replaces 049, the results for explicit file paths from 050,
or the guessed names from 051.

## Checks

Run `mise install` and `mise run fetch-models` in a new checkout.
The download tests serve the four pinned files from `models/`.
[Retry failed downloads](docs/install.md#retry-a-download) before testing.
Run `mise run check` for formatting, pedantic Clippy, dependencies, and tests.
Use `mise run test:checks` for tool pins and the documentation checks on disposable inputs.
Select one Rust test with `mise run test -- -E 'test(=reference::examples_parse)'`
or one example with `mise run test:examples -- -k test_first_search`.
To repeat the order of a Rust or example test run, set `TEST_SEED` to the value that run printed.
[The Rust test runner](scripts/test.py) shuffles the queue. Parallel tests can finish in any order.
Run `mise run docs` for the site, examples, prose and links, or `mise run docs --offline` to leave out links to the web.
Run `mise run docs:prose` for prose and source links alone.
Run `mise run docs:check` to build the site and check links in HTML and Markdown.
It also checks the build commands on the home page.
Use `mise run docs:preview` to build and view the site. `mise run video` renders the films alone.
The examples use the same Cargo test build as the Rust tests and the command reference.
The commit hooks run the examples when the binary or guides change. Run `mise run test:examples` to repeat them.
To test an installed `ng`, put it on your path and run `mise x -- python -B -m unittest docs/test_examples.py`.
Run `mise x -- report-laws` to see what the branch changes in laws, owner decisions, and documents.

Use Conventional Commits. Git runs the [hooks of this repository](hk.pkl) through hk,
and CI adds the [shared hooks](https://github.com/kvokka/dotfiles#git-hooks), such as Gitleaks.
If Git has no `core.hooksPath`, run `mise exec -- hk install` once.
Run `mise exec -- hk check --all` to check every file and `mise exec -- hk fix --all` to repair what the hooks can.

## Linux installation checks

Set `STAND_ID` to a unique name. Limit it to `A-Z`, `a-z`, `0-9`, `.`, `_`, and `-`.
Set `STAND_STATE` to a private directory outside the worktrees on a filesystem that supports user extended attributes.
Set `STAND_REPO_PLATFORM` to the candidate worktree.
If you omit the latter, the task reads `STAND_REPO_NEO_GREP`.

Run `mise run stand:up` to prepare a fresh profile and print the commands to clone and test the candidate.
A second start reuses the profile. Open the printed shell again to resume.
Compare `git rev-parse HEAD` with the candidate and repeat the input checks before using the release.
Installation verification requires a fresh stand.

Exit 75 means you need to supply the missing prerequisite named in the error.
After an interruption, restore read, write and search access to the same private `STAND_STATE`.
Check that its filesystem supports user extended attributes and retry the failed task with the same ID.
Leave other stands and their reservations alone.

Record the candidate, the configuration source, every requested, locked and active version from
[the tool check](scripts/verify_tools.py), the locked build command, and both release path comparisons.
Run the [index checks](docs/install.md#verify-a-disposable-installation) in `INDEXES`,
then both [recovery checks](docs/install.md#check-index-recovery) in `RECOVERY`.
Follow the [offline check](docs/install.md#check-offline-use). If the host denies a network namespace,
run the printed `nono run` command from the host shell. Leave offline use unverified if you can’t confirm isolation.

Exit the test shells and [save the results](docs/install.md#save-the-results).
In [managed QA](docs/install.md#workflow-cleanup), stop after `SAVE`. Keep the original checksum and path
for the supervisor to verify the surviving record after the workflow removes the profile.
For [manual cleanup](docs/install.md#manual-cleanup), run the printed `CLEANUP` block on the host.
It deletes the disposable checkout, profile, and search files. Repeat it after an interruption.
Run the checksum block from `SAVE` through `VERIFY` and check for `OK` on `run.txt`.
To discard a partial start, run `mise run stand:down` with the same ID and state directory.
