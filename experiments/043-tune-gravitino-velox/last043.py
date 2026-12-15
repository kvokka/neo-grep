"""The last step with the methods of 043 that act on the candidates of 040, one switch each."""
from lab043 import *  # noqa: F403

PROSE = re.compile(r"(?i)\.(md|mdx|markdown|rst|adoc)$")  # with txt, half of the documentation of velox were files CMakeLists.txt
WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def attach_said(P):
    """said: (file among the candidates, chunk, share of the query that it says word for word), best chunk first."""
    for name in {k[0] for k in P}:
        d = OWN / "dump" / name
        paths = [f[0] for f in json.loads((d / "files.json").read_text())["files"]]
        for i, rows in enumerate(json.loads((d / "said.json").read_text())):
            if (name, i) in P:
                at = {p: n for n, p in enumerate(P[name, i]["paths"])}
                P[name, i]["says"] = [(at[paths[f]], c, v) for f, c, v, _ in rows[:64] if paths[f] in at]
                P[name, i]["quotes"] = [(at[paths[f]], c, v) for f, c, _, v in rows[:64] if paths[f] in at]


def pairs(query, wanted):
    """`Type member` inside a sentence: the names that the query wants with the word right behind each."""
    found = list(WORD.finditer(query))
    for a, b in zip(found, found[1:]):
        if a[0] in wanted and len(b[0]) > 1 and query[a.end() : b.start()] in (" ", ".", "::", "#", "->", "`"):
            yield a[0], b[0]


def step(o, pair=0, pair_any=False, says=0.0, says_from=0.7, says_in=0, by="quotes", linear=True, least=1, prose=True, body=False, weights=WEIGHTS, gap=3.0, context=40, k=10, value=None, **_):
    """`results` of 037 for recipe 040, plus:
    pair      the member of `Type member` comes first in a file that defines both
    says      weight of the word for word share of the query above says_from, for a file
    body      for `Type::member`, only files that define the member gain what a definition gains
    says_in   the chunk that says it comes first in its file"""
    query, wanted = o["query"], list(o["wanted"])
    if bare(query) != query:
        query = bare(query)
        wanted += [re.split(r"[.:>\\]", query)[-1]]
    symbol = l31.is_symbol(query)
    asked, last = set(wanted), re.split(r"[.:>\\]", query)[-1]
    has = [[(n, line) for n, line, _ in d if n in asked] if asked else [] for d in o["defs"]]
    gate = 0.0 if o["said"] >= l35.SAID or (symbol and sum(map(bool, has)) == 1) else o["gate"]
    x = o["x"].copy()
    x[:, 8:] *= gate
    v = x @ weights if value is None else value(o, x, gate)
    said_at = {}
    if not symbol and (says or says_in) and len(query.split()) >= least:
        most = np.zeros(len(v))
        for f, c, share in o[by]:
            if share >= says_from and share > most[f] and (prose or not PROSE.search(o["paths"][f])):
                most[f], said_at[f] = share, c
        v = v + says * (np.maximum(most - says_from, 0) / (1 - says_from) if linear else most)
    if body and symbol and query != last and any(n == last for h in has for n, _ in h):
        # A file that defines only the type of `Type::member` is not where the member is
        has = [h if any(n == last for n, _ in h) else [] for h in has]
    names = {w.lower() for w in asked}
    v = v + np.array([symbol * bool(h) * (l31.stem_of(p).lower() in names) for h, p in zip(has, o["paths"])])
    best_more = np.array([symbol * bool(h) * 3.0 for h in has])
    members = list(pairs(query, asked)) if pair and not symbol else []
    order = sorted(range(len(v)), key=lambda f: -(v[f] + best_more[f]))[:k]
    ranked = []
    for f in order:
        s = o.get("pick", o["s"])[f]
        top = s.max() if len(s) else 0
        base = s / top if top > 0 else np.zeros(len(s))
        shares, seen, chunks = base.copy(), set(), o["chunks"][f]
        at = has[f]
        if symbol and query != last and any(n == last for n, _ in at):
            outer = min((line for n, line in at if n != last), default=0)
            at = sorted(((n, line) for n, line in at if n == last), key=lambda a: (a[1] < outer, a[1]))
        if pair == "only":
            # As for the symbol `Type.member`: the first member of a pair that the file defines takes the place of all other names
            for owner, member in members:
                lines = [line for n, line, _ in o["defs"][f] if n == member]
                if lines and (pair_any or any(n == owner for n, *_ in o["defs"][f])):
                    outer = min((line for n, line, _ in o["defs"][f] if n == owner), default=0)
                    at = [(member, line) for line in sorted(lines, key=lambda a: (a < outer, a))]  # noqa: B023
                    break
        for n, line in at:
            step_ = 1 if n in seen else 2
            seen.add(n)
            hit = (chunks[:, 0] <= line) & (line <= chunks[:, 1])
            shares[hit] = np.maximum(shares[hit], step_ + base[hit])
        for owner, member in members if pair != "only" else ():
            outer = min((line for n, line, _ in o["defs"][f] if n == owner), default=None)
            if outer is None and not pair_any:
                continue
            lines = sorted((line for n, line, _ in o["defs"][f] if n == member), key=lambda a: (a < (outer or 0), a))
            for nth, line in enumerate(lines):
                hit = (chunks[:, 0] <= line) & (line <= chunks[:, 1])
                shares[hit] = np.maximum(shares[hit], (pair + 1 if nth == 0 else pair) + base[hit])
        if says_in and f in said_at:
            shares[said_at[f]] = max(shares[said_at[f]], says_in + base[said_at[f]])
        cs = [c for c in range(len(shares)) if shares[c] > 0] or [0]
        cs.sort(key=lambda c: -shares[c])
        for n, c in enumerate(cs):
            ranked.append((v[f] + best_more[f] if n == 0 else v[f] - gap * n, f, c))
    ranked.sort(key=lambda r: -r[0])
    shown, hits = [], []
    for _, f, c in ranked:
        taken = {i for g, a, b in shown if g == f for i in range(a, b + 1)}
        if len(shown) == k or c in taken:
            continue
        a, b = grow(o["chunks"][f], c, context // (len(shown) + 1), taken)
        shown.append((f, a, b))
        hits.append({"path": o["paths"][f], "start_line": int(o["chunks"][f][a][0]), "end_line": int(o["chunks"][f][b][1])})
    return hits


if __name__ == "__main__":
    P = candidates()
    attach_said(P)
    old = run(P)
    assert np.array_equal(old, run(P, step=step))
    for kw in (dict(pair=2), dict(pair="only"), dict(pair="only", pair_any=True), dict(body=True)):
        line(f"member {kw}", run(P, step=step, **kw), old)
    for by in ("quotes", "says"):  # in string literals; in the whole text, as 037 tried it
        for kw in (*(dict(says=w, says_from=f) for f in (0.3, 0.5, 0.7) for w in (2, 3, 4, 6)), dict(says=3, says_from=0.3, least=3), dict(says_in=3, says_from=0.5), dict(says_in=3, says_from=0.7)):
            line(f"{by} {kw}", run(P, step=step, by=by, **kw), old)
