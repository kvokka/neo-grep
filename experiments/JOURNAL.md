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
