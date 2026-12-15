"""Why every recipe loses to semble when semble's repositories are indexed from their root: which files come before the target.
`whole.py run` (in the lock) makes semble's lists with all content; `whole.py` prints the table."""
import json
import pickle
import sys

import numpy as np

import final as F
from common import r17
from features import kind
from final import CACHE, DEV, SPECS, Judge, Table, bench, fit, mean_ci, t3dev

files = sorted((CACHE / "changed").glob("whole repository--*.pkl"))
out = CACHE / "whole-semble-all.json"

if sys.argv[1:] == ["run"]:
    got = {}
    for f in files:
        _, name, ts, s, _ = pickle.loads(f.read_bytes())
        if s.nf > 5000:
            continue
        got[name] = F.semble(bench.REPOS_DIR / name, s.c.tasks, True)
        print(name, end=" ", flush=True)
    out.write_text(json.dumps(got))
    sys.exit()

d0, d = Table((*DEV, "t3code"), tab="tab-0-0"), F.Final()
ids = [q for q, t in enumerate(d0.r["t3code"][1].c.tasks) if t3dev(t["id"])]
d0.r["t3code"] = ([d0.r["t3code"][0][q] for q in ids], d0.r["t3code"][1])
d0.r["t3code"][1].c.tasks = d.r["t3code"][1].c.tasks
d0.j["t3code"] = Judge(d0.r["t3code"][1])
ws = F.by_fold(d0, d, d.queries("dev"))
every = json.loads(out.read_text()) if out.exists() else {}
is_test = lambda p: bool(r17.TEST_PATH.search(p.lower()) or r17.TEST_FILE.search(p))  # noqa: E731
keeps = {"all files": lambda p, root: True, "code files only": lambda p, root: kind(p) == "code", "code, no tests": lambda p, root: kind(p) == "code" and not is_test(p),
         "files under the benchmark's root only": lambda p, root: p.startswith(root + "/")}
rows, sem, sema, first = {(n, k): [] for n in ("017", "020", "024") for k in keeps}, [], [], {"017": {}, "024": {}}
for f in files:
    _, name, ts, s, lists = pickle.loads(f.read_bytes())
    j, root = Judge(s), SPECS[name]["benchmark_root"]
    for q, (t, h) in enumerate(zip(ts, lists)):
        T = s.c.tasks[q]
        sem.append(bench.score_query(h, T["targets"])[0])
        sema.append(bench.score_query(every[name][q], T["targets"])[0] if name in every else np.nan)
        for k, keep in keeps.items():
            i = [x for x, g in enumerate(t["files"]) if keep(s.paths[g], root)]
            u = t | {"files": [t["files"][x] for x in i], "X": t["X"][i], "chunks": [t["chunks"][x] for x in i]}
            for n in ("017", "020", "024"):
                feats, b = ws[tuple(T["src"])][n]
                v = fit.design(u, feats) @ b
                rows[n, k].append(j.score(q, fit.order(u, v, gap=3.0))[0] if i else 0.0)
                if k == "all files" and n in first and i:
                    p = s.paths[u["files"][int(np.argmax(v))]]
                    good = j.gain(q, u["files"][int(np.argmax(v))])
                    c = "right" if good else "test" if is_test(p) else kind(p) if kind(p) != "code" else "code in the benchmark's root" if p.startswith(root + "/") else "code elsewhere"
                    first[n][c] = first[n].get(c, 0) + 1
sem, sema = np.array(sem), np.array(sema)
print(f"{len(sem)} queries; semble default {sem.mean():.3f}, semble all content {np.nanmean(sema):.3f} ({np.isfinite(sema).sum()} queries)")
for k in keeps:
    print(f"{k:<40}" + " ".join(f"{n} {np.mean(rows[n, k]):.3f}" for n in ("017", "020", "024")) + "  024 - semble default " + F.cell(mean_ci(np.array(rows["024", k]) - sem)) + "  024 - 017 " + F.cell(mean_ci(np.array(rows["024", k]) - np.array(rows["017", k]))))
ok = np.isfinite(sema)
print("024 - semble all content", F.cell(mean_ci((np.array(rows["024", "all files"]) - sema)[ok])), " 017 - semble all content", F.cell(mean_ci((np.array(rows["017", "all files"]) - sema)[ok])))
print("first file:", first)
