"""A name inside a sentence: which chunk of its file comes first. And the wider pool on the new vector. $P/names.py"""
from ablation import *  # noqa: F403
from maxsim import run7  # noqa: F401


def shares_of(o, how):
    """Chunk scores that replace BM25F and the rule of definitions for a name in a sentence. how: step of a function, step of a type."""
    step_fn, step_type, rest = how
    asked = set(o["wanted"])

    def share(m, f):
        s = m["s"][f].astype(float)
        top = s.max() if len(s) else 0
        base = s / top if top > 0 else np.zeros(len(s))
        out, seen = base.copy(), set()
        for n, line, fn in m["defs"][f]:
            if n in asked:
                step = (step_fn if fn else step_type) * (rest if n in seen else 1)
                seen.add(n)
                hit = (m["chunks"][f][:, 0] <= line) & (line <= m["chunks"][f][:, 1])
                out[hit] = np.maximum(out[hit], step + base[hit])
        return out
    return share


def run8(W, how, tasks=TASKS, pool=None):
    rows = []
    for r, i, s, c, t, _ in tasks:
        o = W[r, i]
        pool_ = dict(pool) if pool and o["gate"] == 0 and not l31.is_symbol(bare(o["query"])) else {}
        m = files_of(r, o, **pool_) if pool_ else build(o, pick(o))
        sentence = o["wanted"] and not l31.is_symbol(bare(o["query"]))
        if sentence:  # `results` must not apply its own rule: the definitions go, the order of the chunks stays
            share = shares_of(o, how)
            m = {**m, "s": [share(m, f) * 1.0 for f in range(len(m["s"]))], "said": 1.0, "x": m["x"] * np.concatenate([np.ones(8), np.full(5, gate_of(o, m))])}
            m["wanted"] = []
        rows.append(measure(s, results(m, value=lambda o, x, g: x @ WEIGHTS + m.get("plus", 0), member=True, kind=True), t))  # noqa: B023
    return np.array(rows)


def gate_of(o, m):
    return 0.0 if o["said"] >= l35.SAID else o["gate"]


if __name__ == "__main__":
    W = wide()
    ready(W)
    attach(W)
    use(W, "pow.5")
    base = run7(W)
    now = run8(W, (2, 2, 0.5))
    print("the same as before:", np.abs(now - base).max(0))
    for how in ((2, 0, 0.5), (2, 0.3, 0.5), (2, 1, 0.5), (1, 0, 1), (1, 0.5, 1), (0.5, 0.5, 1), (0.5, 0, 1), (0.3, 0.3, 1), (0, 0, 1), (2, 2, 0), (1, 1, 1)):
        diff(f"step fn {how[0]}, type {how[1]}, later {how[2]}", run8(W, how), now)
    for kw in (dict(fv=64, per=1), dict(fv=64, per=2), dict(fv=64, per=4), dict(fv=32, per=2), dict(fv=32, per=1), dict(read=48, fv=32, per=1), dict(read=48, fv=64, per=1)):
        diff(f"pool {kw}", run8(W, (2, 2, 0.5), pool=kw), now)
