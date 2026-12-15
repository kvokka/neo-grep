"""Paired difference of saved runs to sparse-only and to the hybrid, dev / test / all.

    uv run ../009-dense/versus.py RUN 'variant name' [...]
"""

import json
import sys

import lab

load = lambda f: json.loads((lab.CACHE / "runs" / f"{f}.json").read_text())  # noqa: E731
ab, args = load("ablation"), sys.argv[1:]
print("| variant | dev | test | all | all vs sparse-only | all vs hybrid |")
for f, n in [("ablation", "sparse-only"), ("ablation", "hybrid"), *zip(args[::2], args[1::2])]:
    x = load(f)[n]
    m = {s: lab.split_mean(x, s) for s in ("dev", "test", "all")}
    d = [f"{m['all'] - lab.split_mean(ab[b], 'all'):+.4f} [{lo:+.4f},{hi:+.4f}]" for b in ("sparse-only", "hybrid")
         for lo, hi in [lab.boot(x, ab[b])]]
    print(f"| {n} | {m['dev']:.4f} | {m['test']:.4f} | {m['all']:.4f} | " + " | ".join(d) + " |")
