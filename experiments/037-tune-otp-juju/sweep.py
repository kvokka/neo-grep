"""Pools and weights around the vector of 037. $P/sweep.py"""
from pools import *  # noqa: F403

if __name__ == "__main__":
    W = wide()
    ready(W)
    S = dict(member=True, kind=True)
    old = run_pool(W, {}, TASKS, S)
    w = WEIGHTS.copy()
    use(W, "pow.5")

    def weigh(sym=None, all_=None):
        def value(o, x, gate):
            v = w.copy()
            if all_ is not None:
                v[F["file_vec"]] = all_
            if sym is not None and l31.is_symbol(bare(o["query"])):
                v[F["file_vec"]] = sym
            return x @ v
        return value

    for name, pool, kw in [
        ("pow.5", dict(), {}), ("fv16", dict(fv=16, read_more=1), {}), ("fv32", dict(fv=32, read_more=1), {}), ("fv64", dict(fv=64, read_more=1), {}), ("fv128", dict(fv=128, read_more=1), {}),
        ("fv32 read 32", dict(fv=32, read=32, read_more=1), {}), ("fv32 read 48", dict(fv=32, read=48, read_more=1), {}), ("fv64 read_more 2", dict(fv=64, read_more=2), {}), ("fv64 read_more 8", dict(fv=64, read_more=8), {}),
        ("fv64, no file pool of BM25F", dict(files=0, fv=64, read_more=1), {}),
        *[(f"fv64 weight {v}", dict(fv=64, read_more=1), dict(value=weigh(all_=v))) for v in (1.5, 2.0, 3.0, 3.5, 4.5)],
        *[(f"fv64 symbol weight {v}", dict(fv=64, read_more=1), dict(value=weigh(sym=v))) for v in (0.0, 1.0)],
    ]:
        line(name, run_pool(W, pool, TASKS, S, **kw), old)
