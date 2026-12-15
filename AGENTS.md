# neo-grep

`ng`: one Rust binary for exact, structural and semantic code search. Its users are AI coding agents. The goal is to
beat ripgrep, ast-grep, semble and zvec-grep on accuracy, speed and memory, each on its own ground.

## Rules

- Stable Rust from `mise.toml`. Run every tool through mise: `mise x -- cargo build --release`.
- No `unsafe`: `unsafe_code = "forbid"`. A dependency may contain unsafe code; our code does not call unsafe
  functions. That rules out mmap in our code: read with `read_at`, or bundle read-only data with `include_bytes!`.
- `mise run check` must pass: `cargo fmt --check`, `cargo clippy --all-targets -- -D warnings` (pedantic), tests.
- The least code that fully does the job. No option, wrapper or abstraction that nothing uses yet. A comment says
  why, never what. A known limit gets a comment `shortcut: <the limit>, <when to upgrade>`.
- Only tiny models. A result of the form "a bigger model, slower but more accurate" is rejected.
- A claim about speed, memory or accuracy needs a number measured against the competitor in the same run.
- Commit messages follow Conventional Commits.

## Layout

| Path | What |
| --- | --- |
| `src/grep.rs` | `ng grep`: ripgrep's flags and results, on ripgrep's library crates |
| `src/ast.rs` | `ng ast`: ast-grep's `run` and `scan` with its results, on ast-grep's library crates |
| `src/astquery.rs` | ast-grep pattern or rule to a literal condition that every matching file meets |
| `src/index.rs` | On-disk index: file table for a stat-only freshness check (also for `ng search`), trigram postings |
| `src/litquery.rs` | Regex to a literal condition that every matching file meets |
| `src/scope.rs` | Which files a query covers: the index when it can answer, a walk otherwise |
| `src/search/` | `ng search`, the recipe of experiments/017, with that of 020 next to it. `recipe.rs` has every weight and constant, `walk.rs` the scope, `segment.rs` the format of terms and files, `store.rs` the index on disk |
| `experiments/JOURNAL.md` | One entry per tried method. Read it before any experiment |
| `experiments/NNN-topic/` | Details, scripts and numbers of one experiment |
| `experiments/bench/` | Retrieval-quality harness: semble's public benchmark and the t3code query set |

## Experiments

- Read `experiments/JOURNAL.md` first. Do not repeat an entry; build on it.
- Details go to `experiments/NNN-topic/README.md`. The journal gets the conclusion only, added with one shell append.
- Tune on the dev repositories of `experiments/bench/splits.json` only. Report dev, test and all.
- Downloads go to `experiments/_data/` or `experiments/_cache/` (ignored by git).
- The benchmark machine is shared. Wrap a run that needs more than 2 GB in
  `flock experiments/_cache/heavy.lock <cmd>`. Compare timings only back to back in one run, and give CPU time next
  to wall time.
- `~/proj/work/t3code` is a read-only corpus.

## Environment variables of `ng`

| Variable | Effect |
| --- | --- |
| `NG_INDEX_DIR` | Directory for index files. Default: `$XDG_CACHE_HOME/neo-grep` |
| `NG_NO_INDEX` | Ignore the indexes: `ng grep` walks and scans as ripgrep does, `ng search` works in memory |
| `NG_AUTO_INDEX=0` | Do not start a background index build |
| `NG_NO_PREFILTER` | `ng ast` parses every file of the language, as ast-grep does |
| `NG_NO_SPLIT` | Search every file whole, on one thread per file |
| `NG_RECIPE=020` | `ng search` ranks with recipe 020: better on semble's benchmark, worse on large repositories (experiments/022) |
| `NG_TRACE` | Print stage timings to stderr |
