# Experiment journal

One entry per tried method. Read this file before you start an experiment. Do not repeat an entry that is here: build on
it, or state in your entry why you ran it again.

Rules:

- Details, scripts and raw numbers go in `experiments/NNN-topic/README.md`. Only the conclusion goes here.
- Add your entry with one shell append (`cat >> experiments/JOURNAL.md <<'EOF'`), never with a file rewrite: other
  agents append at the same time.
- Entry format:

  ```
  ## NNN-topic — <verdict: ADOPTED | REJECTED | PARKED | BASELINE | RESEARCH>
  - Question: one line.
  - Result: the numbers that decide it (accuracy, speed, memory), with the machine-independent comparison.
  - Decision: what neo-grep does because of it.
  - Details: experiments/NNN-topic/README.md
  ```

- Large downloads (models, datasets, cloned repos) go in `experiments/_data/` or `experiments/_cache/`. Both are
  ignored by git.
- Machine for all numbers unless stated: aarch64 Linux (OrbStack VM), 9 cores, 11 GB RAM, no GPU.
## 006-freshness-cost — ADOPTED
- Question: can an index be checked for freshness on every query without a daemon and read without mmap, and still beat a ripgrep scan?
- Result: t3code (10,415 searchable files, 238 MB): rg full scan 25-30 ms, of which the gitignore walk is 10-13 ms. `stat` of every known file and directory in 9 threads: 1.1 ms. `fs::read` of 64 MB: 8.6 ms; 100 scattered 4 KB `pread`s: 0.03 ms. `ng grep` on ripgrep's crates with no index already equals rg in time, RSS (30 MB) and match counts.
- Decision: freshness = parallel stat of a stored file+directory table (no walk, no daemon). Index files are read with `read_at` on demand behind a dictionary under 1 MB; never load an index whole. Indexed exact query budget: under 5 ms.
- Details: experiments/006-freshness-cost/README.md
