"""The candidates of every query after the features (`prepared`), and the last step of `ng search` on them (`results`) with the variants of 037."""
import json
import pickle
import re

from collections import defaultdict

from lab import *  # noqa: F403

KINDS = {"class", "interface", "struct", "enum", "record", "trait", "type", "function", "method", "func", "def", "fn", "object", "module"}


def prepare(r, i, extra=()):
    """The inputs of rank.rs's `rank`: files with gated features, chunks, definitions and BM25F scores."""
    q, s = r.queries[i], r.scores[i]
    pool = l35.top(s, l35.POOL)
    files = np.unique(np.concatenate([r.file_of[pool], l35.top(r.best(s), l35.FILE_POOL), np.asarray(extra, int)])).astype(int)
    x = r.features[i][files].astype(float)
    texts = pool[: l35.TEXT_POOL]
    by_text = np.zeros(len(files))
    if len(texts):
        shim = r.shimmer_of(i)[texts]
        np.maximum.at(by_text, np.searchsorted(files, r.file_of[texts]), shim / max(shim.max(), 1e-9))
    x[:, F["shimmer"]] = by_text
    raw = x[:, [F["file_vec"], F["path_vec"]]].copy()
    for f in ("file_vec", "path_vec"):
        x[:, F[f]] = l35.scaled(x[:, F[f]])
    return {"query": q["query"].strip(), "wanted": q["wanted"], "gate": q["gate"], "said": q["said"], "x": x, "raw": raw, "ids": files,
            "paths": [r.paths[f] for f in files], "defs": [r.files[f][4] for f in files],
            "chunks": [r.places[r.first[f] : r.first[f + 1], 2:] for f in files], "s": [s[r.first[f] : r.first[f + 1]] for f in files],
            "texts": texts, "terms": q["terms"]}


def prepared(dump="dump"):
    out = CACHE / f"{dump}.pkl"
    if not out.exists():
        made = {}
        for d in sorted((CACHE / dump).iterdir()):
            r = Repo(d.name, dump)
            for i in range(len(r.queries)):
                made[d.name, i] = prepare(r, i)
        pickle.dump(made, out.open("wb"))
    return pickle.load(out.open("rb"))


def bare(query):
    """The query without words for a kind of definition, if one symbol is left."""
    left = [w for w in query.split() if w.lower() not in KINDS]
    return left[0] if len(left) == 1 and len(left) < len(query.split()) and l31.is_symbol(left[0]) else query


def results(o, member=False, kind=False, weights=WEIGHTS, gap=3.0, defines=3.0, named=1.0, context=40, k=10, value=None, share=None, shape=None):
    query, wanted = o["query"], list(o["wanted"])
    if kind and bare(query) != query:
        query = bare(query)
        wanted += [re.split(r"[.:>\\]", query)[-1]]
    symbol = l31.is_symbol(query)
    asked, last = set(wanted), re.split(r"[.:>\\]", query)[-1]
    has = [[(n, line) for n, line, _ in d if n in asked] if asked else [] for d in o["defs"]]
    gate = 0.0 if o["said"] >= l35.SAID or (symbol and sum(map(bool, has)) == 1) else o["gate"]
    x = o["x"].copy()
    x[:, 8:] *= gate
    v = x @ weights if value is None else value(o, x, gate)
    names = {w.lower() for w in asked}
    plus = np.array([symbol * bool(h) * (named * (l31.stem_of(p).lower() in names)) for h, p in zip(has, o["paths"])])
    best_more = np.array([symbol * bool(h) * defines for h in has])
    v = v + plus
    order = sorted(range(len(v)), key=lambda f: -(v[f] + best_more[f]))[:k]
    ranked = []
    for place, f in enumerate(order):
        s = o["s"][f] if share is None else share(o, f)
        top = s.max() if len(s) else 0
        base = s / top if top > 0 else np.zeros(len(s))
        shares, seen, chunks = base.copy(), set(), o["chunks"][f]
        at = has[f]
        if member and symbol and query != last and any(n == last for n, _ in at):
            outer = min((line for n, line in at if n != last), default=0)
            at = sorted(((n, line) for n, line in at if n == last), key=lambda a: (a[1] < outer, a[1]))
        for n, line in at:
            step = 1 if n in seen else 2
            seen.add(n)
            hit = (chunks[:, 0] <= line) & (line <= chunks[:, 1])
            shares[hit] = np.maximum(shares[hit], step + base[hit])
        cs = [c for c in range(len(shares)) if shares[c] > 0] or [0]
        cs.sort(key=lambda c: -shares[c])
        for n, c in enumerate(cs):
            ranked.append((v[f] + best_more[f] if n == 0 else v[f] - gap * n, f, c))
    ranked.sort(key=lambda r: -r[0])
    if shape is not None:
        return shape(o, ranked, k)
    shown, hits = [], []
    for _, f, c in ranked:
        taken = {i for g, a, b in shown if g == f for i in range(a, b + 1)}
        if len(shown) == k or c in taken:
            continue
        a, b = grow(o["chunks"][f], c, context // (len(shown) + 1), taken)
        shown.append((f, a, b))
        hits.append({"path": o["paths"][f], "start_line": int(o["chunks"][f][a][0]), "end_line": int(o["chunks"][f][b][1])})
    return hits


def grow(chunks, c, lines, taken=()):
    a = b = c
    while True:
        near = [(x, y) for i, x, y in ((a - 1, a - 1, b), (b + 1, a, b + 1)) if 0 <= i < len(chunks) and i not in taken]
        size = lambda r: chunks[r[1]][1] - chunks[r[0]][0] + 1  # noqa: E731
        if not near or size(min(near, key=size)) > lines:
            return a, b
        a, b = min(near, key=size)


TASKS = list(asked())


def run(P, tasks=TASKS, **kw):
    return np.array([measure(s, results(P[r, i], **kw), t) for r, i, s, c, t, _ in tasks])


def probe_tasks():
    for d in sorted((CACHE / "probeask").glob("*.json")):
        for i, t in enumerate(json.loads(d.read_text())["tasks"]):
            yield d.stem, i, d.stem if d.stem in ("t3code", *NEW) else "semble", t["category"], t["targets"], ""


def compare(name, new, old, tasks=TASKS, classes=False):
    """file / span by set; the classes where something moves."""
    sets = np.array([t[2] for t in tasks])
    cls = np.array([t[3] for t in tasks])
    repo = [t[0] for t in tasks]
    d = new - old
    cells = []
    for s in ("semble", "t3code", *NEW):
        m = sets == s
        if not m.any():
            continue
        if s == "semble":
            cells.append(f"semble {interval(d[m][:, 0], [r for r, x in zip(repo, m) if x])}")
        else:
            cells.append(f"{s} {interval(d[m][:, 0])} / {interval(d[m][:, 1])} r100L {d[m][:, 2].mean():+.3f} lines {old[m][:, 3].mean():.0f}->{new[m][:, 3].mean():.0f} cov {d[m][:, 4].mean():+.3f}")
    both = np.isin(sets, NEW)
    cells.append(f"BOTH {interval(d[both][:, 0])} / {interval(d[both][:, 1])}")
    print(f"{name}: " + "\n      ".join(cells))
    if classes:
        for s in ("semble", "t3code", *NEW):
            for c in sorted(set(cls[sets == s])):
                m = (sets == s) & (cls == c)
                if np.abs(d[m][:, :2]).max() > 1e-9:
                    print(f"        {s:7} {c:16} {old[m][:, 0].mean():.3f}/{old[m][:, 1].mean():.3f} file {interval(d[m][:, 0])} span {interval(d[m][:, 1])} better {(d[m][:, 1] > 1e-9).sum()} worse {(d[m][:, 1] < -1e-9).sum()}")
    sys.stdout.flush()


def line(name, new, old, tasks=TASKS):
    """One row per variant: file / span change by set, * where the interval leaves zero."""
    sets, cls = np.array([t[2] for t in tasks]), np.array([t[3] for t in tasks])
    repo, d = [t[0] for t in tasks], new - old
    star = lambda s: "*" if not "[-" in s and "[+0.000" not in s or ", -" in s else " "  # noqa: E731, E713
    cell = lambda m, j: (lambda s: s.split()[0][:6] + star(s))(interval(d[m][:, j]))  # noqa: E731
    sem = sets == "semble"
    by = interval(d[sem][:, 0], [r for r, x in zip(repo, sem) if x])
    new_ = np.isin(sets, NEW)
    nl = np.isin(cls, ("nl-code",)) & new_
    print(f"{name:52} semble {by} " + " ".join(f"{c[:4]} {cell(sem & (cls == c), 0)}" for c in ("symbol", "semantic", "architecture"))
          + " | t3 " + cell(sets == "t3code", 0) + cell(sets == "t3code", 1) + " | " + " | ".join(f"{s} {cell(sets == s, 0)}{cell(sets == s, 1)}" for s in NEW)
          + f" | BOTH {interval(d[new_][:, 0])} / {interval(d[new_][:, 1])} r100L {d[new_][:, 2].mean():+.3f} lines {new[new_][:, 3].mean() - old[new_][:, 3].mean():+.0f}"
          + " | " + " ".join(f"{c} {cell(new_ & (cls == c), 0)}{cell(new_ & (cls == c), 1)}" for c in ("nl-code", "docs", "cross-lang-misc", "config-error", "nl-ident", "symbol")), flush=True)
