# 041: blind judgment of what recipe 040 returns and nobody had seen

**Held out. Do not open the pool, the verdicts or the queries behind them to design, tune or debug a feature, and do not look up single failures.** This page names no query, only classes and ids.

Rules, committed before any verdict exists:

1. The pool is `pooled.jsonl` (no sources in it yet), 250 new results of neo-grep among 651 that 025, 034 or 036 judged. `pool.sha256` has the hashes of the files of the judges and of the hidden sources.
2. The brief is [036's](../036-heldout-sets-2/judge.md), unchanged.
3. How a verdict becomes a label: `new_label` in `pool.py`. A label is doubtful if its judge names the candidate as unsure, or the second judge grades the passage 0.
4. The second judge reads every query with a new label, mixed with at least six others per set. It marks a label as doubtful and changes nothing.
5. `scores.py` compares before and after, with and without the doubtful labels, 200,000 draws.
