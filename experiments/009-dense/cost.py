"""Index-time and query-encode cost of blink-int8. Run on an idle machine, once per thread count:

    RAYON_NUM_THREADS=1 uv run ../009-dense/cost.py ; RAYON_NUM_THREADS=9 uv run ../009-dense/cost.py
"""

import os
import time

import numpy as np

import lab
import models

best = lambda f, n: min((t := time.perf_counter(), f(), time.perf_counter() - t)[2] for _ in range(n))  # noqa: E731
texts = [c.content for r in ("zig", "redis", "laravel-framework") for c in lab.corpus(r)[0]]
queries = [t["query"] for ts in lab.tasks_by_repo().values() for t in ts]
mb = sum(map(len, texts)) / 1e6
for name in ("blink-int8", "potion-code-v2", "blink-8M"):
    m = models.load(name)
    m.encode(texts[:100])
    s = best(lambda: m.encode(texts, max_length=None), 5)
    q = best(lambda: [m.encode([x]) for x in queries[:200]], 3) / 200
    print(f"{name}: RAYON_NUM_THREADS={os.environ.get('RAYON_NUM_THREADS')}: encode {s * 1e6 / len(texts):.1f} ms / 1000 chunks "
          f"({mb / s:.0f} MB/s), one query {q * 1e6:.0f} us (Python call included)")
m = models.load("blink-int8")
tok = m.rust_tokenizer
print([a for a in dir(tok) if not a.startswith("__")])
