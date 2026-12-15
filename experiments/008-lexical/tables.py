"""Build the static tables once (lab.codes caches them); prints build time, size and the check against shimmer."""
import sys
import time
from lab import *  # noqa: F403
for m in sys.argv[1:] or ["blink-8M", "blink-code-16M", "potion-code-16M-v2"]:
    if wp(m).get_vocab_size() != len(vectors(m)):
        print(m, "needs a token mapping, skipped", wp(m).get_vocab_size(), vectors(m).shape)
        continue
    t = time.time()
    c = codes(m)
    d = np.sort(c.diagonal())
    print(m, c.shape, "nnz/row", round(c.nnz / len(d), 2), f"{time.time() - t:.0f}s", "diag p1/p50/p99", d[[len(d) // 100, len(d) // 2, -len(d) // 100]])
    vectors.cache_clear()
    if m == "blink-8M":
        s = codes("shimmer")
        print("max abs difference from the released shimmer", abs(c - s).max() if c.shape == s.shape else "shape", s.nnz)
    inv = {i: w for w, i in wp(m).get_vocab().items()}
    for w in ("config", "auth", "websocket", "delete", "async", "how", "the", "parse", "middleware", "mutex"):
        i = wp(m).token_to_id(w)
        if i is not None:
            r = c[i].tocoo()
            print("  ", w, {inv[j]: round(float(v), 2) for j, v in sorted(zip(r.col, r.data), key=lambda x: -x[1])[:8]})
