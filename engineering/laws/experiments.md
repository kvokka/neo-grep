---
type: Laws
title: Search experiments
description: Plan an experiment, change a benchmark, or publish measurements.
files: ["experiments/**", "BENCHMARKS.md"]
---

Read the [journal](../../experiments/JOURNAL.md) before each experiment. Build on previous results.
Put details in `experiments/NNN-topic/README.md`. Append the conclusion to the journal in one shell operation.

Tune on the dev repositories in [the split](../../experiments/bench/splits.json). Report dev, test, and all.
Support each speed, memory, or accuracy claim with a comparison with the competitor in the same run.
Compare timings back to back. Report CPU time alongside wall time.

Use `experiments/_data/` or `experiments/_cache/` for downloads.
On the shared machine, wrap runs that need more than 2 GB in `flock experiments/_cache/heavy.lock <cmd>`.
Read the corpus at `~/proj/work/t3code` without changing it.
