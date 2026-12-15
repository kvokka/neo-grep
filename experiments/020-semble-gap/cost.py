"""Counts behind the cost section, and three readings of the final tables: how often the gate is open, and 020 without the 16 MB table."""
import time

import numpy as np
from common import DEV, TEST
from final import FIT, GAP, TAB, fit, load
from fitlab import Table, baseline, boot
from recipe import FEATURES, embed, model, path_words, r17

ix = load("t3code")
d = Table((*DEV, *TEST, "t3code", "t3short"), tab=TAB)
n = [len(t["files"]) for t in d.r["t3code"][0]]
print("t3code: files", len(ix.paths), "name stems per file %.1f" % np.mean([len(x) for x in ix.names]), "distinct", len(ix.name_df), "candidate files median, p95", np.percentile(n, [50, 95]))
tok = r17.blink().tokenizer
print("blink tokens per path %.1f" % np.mean([len(tok.encode(path_words(p), add_special_tokens=False).ids) for p in ix.paths[::10]]))
words = [path_words(ix.paths[f]) for f in d.r["t3code"][0][0]["files"]]
t = time.perf_counter()
for _ in range(20):
    embed(words)
print("path vectors of", len(words), "files, through Python: %.0f us" % ((time.perf_counter() - t) / 20 * 1e6))
for name, rs in (("semble", [*DEV, *TEST]), ("t3code", ["t3code"]), ("shortened t3-dev", ["t3short"])):
    g = np.array([t["gate"]["gate"] for r in rs for t in d.r[r][0]])
    print(f"gate, {name}: 0 on {(g == 0).mean():.0%}, 1 on {(g == 1).mean():.0%}, mean {g.mean():.2f}")
F = [f for f in FEATURES if f not in ("file_vec", "path_vec")]
b = fit.train(d, [(r, q, w * (FIT["t3w"] if r == "t3code" else 1)) for r, q, w in d.queries("dev")], F, FIT["l2"])
print("without the 16 MB table:", dict(zip(F, b.round(2).tolist())))
S, A = baseline("default"), baseline("all")
for part in ("test", "all"):
    r = fit.evaluate(d, d.queries(part), lambda t: fit.design(t, F) @ b, gap=GAP)
    print(part, "- semble default, semble set {:+.3f} [{:+.3f}, {:+.3f}];".format(*boot(r, S, "se", 0)), "- semble all, t3 file {:+.3f} [{:+.3f}, {:+.3f}], span {:+.3f} [{:+.3f}, {:+.3f}]".format(*boot(r, A, "t3", 0), *boot(r, A, "t3", 1)))


w = np.array([model()[f] for f in FEATURES])
for part in ("test", "all"):
    qs = d.queries(part)
    r, me = fit.evaluate(d, qs, lambda t: fit.design(t, F) @ b, gap=GAP), fit.evaluate(d, qs, lambda t: fit.design(t, FEATURES) @ w, gap=GAP)
    print(part, "020 with the table - without it: semble {:+.3f} [{:+.3f}, {:+.3f}], t3 file {:+.3f} [{:+.3f}, {:+.3f}], span {:+.3f} [{:+.3f}, {:+.3f}]".format(*boot(me, r, "se", 0), *boot(me, r, "t3", 0), *boot(me, r, "t3", 1)))
print("queries of flask, gin, axios, cobra:", sum(len(d.r[r][0]) for r in ("flask", "gin", "axios", "cobra")))
