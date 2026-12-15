"""The parked idea of 035 on juju and otp: a definition inherits a share of the score of the best read chunk that uses its name. $P/inherit.py"""
from functools import lru_cache

from grid import *  # noqa: F403

PART = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+")
ROOTS = {}


@lru_cache(None)
def names_in(repo, path, a, b):
    if repo not in ROOTS:
        ROOTS[repo] = Path(json.loads((CACHE / "dump" / repo / "files.json").read_text())["root"])
    text = "\n".join((ROOTS[repo] / path).read_text(errors="replace").split("\n")[a - 1 : b])
    return frozenset(w for w in re.findall(r"\w{5,}", text) if len(PART.findall(w)) > 1)


def inherit(repo, o, m, pool, depth=64, share=0.85, a=2.5, once=True):
    where = defaultdict(set)
    for j, d in enumerate(m["defs"]):
        for name, line, _ in d:
            where[name].add((j, line))
    place = {f: j for j, f in enumerate(pool)}
    s = [x.copy() for x in m["s"]]
    for f, c in o["top"][:depth]:
        lines = o["chunks"][f][c]
        for w in names_in(repo, o["paths"][f], int(lines[0]), int(lines[1])):
            at = where.get(w)
            if not at or (once and len({j for j, _ in at}) != 1):
                continue
            j, line = min(at)
            if pool[j] == f:
                continue
            k = max(int(np.searchsorted(m["chunks"][j][:, 0], line, side="right")) - 1, 0)
            s[j][k] = max(s[j][k], share * o["s"][f][c])
    gain = np.array([max(x.max(initial=0) - y.max(initial=0), 0) / 10 for x, y in zip(s, m["s"])])
    m["s"] = s
    m["plus"] = m["plus"] + a * gain


def run3(W, tasks=TASKS, idea=None, **kw):
    rows = []
    for r, i, s, c, t, _ in tasks:
        o = W[r, i]
        if is_long(o):
            p = pick(o, fv=kw.get("fv", 0))
            m = build2(o, pool=p, **kw)
            if idea is not None:
                inherit(r, o, m, p, **idea)
            rows.append(measure(s, results(m, value=lambda o, x, g: x @ WEIGHTS + m["plus"], member=True, kind=True), t))  # noqa: B023
        else:
            rows.append(measure(s, results(build(o, pick(o)), member=True, kind=True), t))
    return np.array(rows)


if __name__ == "__main__":
    W = wide()
    ready(W)
    old = run_pool(W, {}, TASKS, dict(member=True, kind=True))
    now = dict(read=64, fv=0, per=0)
    for idea in (dict(), dict(share=0.7), dict(share=1.0), dict(a=1.24), dict(a=4), dict(depth=16), dict(a=0)):
        line(f"inherit {idea}", run3(W, idea=idea, **now), old)
    use(W, "pow.5")
    new = dict(read=64, fv=32, per=2, w_cv=2, unsaid=True)
    base = run3(W, **new)
    line("vector and pool", base, old)
    for idea in (dict(), dict(a=1.24), dict(share=0.7)):
        line(f"+ inherit {idea}, against that", run3(W, idea=idea, **new), base)
