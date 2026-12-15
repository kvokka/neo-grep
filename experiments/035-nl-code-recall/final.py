"""The inherited score in full: intervals, how many lists it changes, and what an index for the rejected methods would take. `final.py`"""
from cheap import *  # noqa: F403

if __name__ == "__main__":
    D, P = load("dump"), load("probe")
    for Q in (D, P):
        base, new = evaluate(Q), run_cheap(Q)
        sets = {**groups(Q), "all": np.ones(len(Q), bool)}
        if Q is P:
            sets["t3code and large, low"] = sets["t3 low"] | sets["whole low"]
        for g, m in sets.items():
            d = new[m] - base[m]
            by = [o["repo"] for o, x in zip(Q, m) if x]
            print(f"{g:22} {m.sum():5} file {base[m, 0].mean():.3f} -> {new[m, 0].mean():.3f} {interval(d[:, 0])} span {base[m, 1].mean():.3f} -> {new[m, 1].mean():.3f} {interval(d[:, 1])}"
                  f" | better {np.sum(d[:, 0] > 1e-9)} worse {np.sum(d[:, 0] < -1e-9)}" + (f" | repositories drawn first: {interval(d[:, 0], by)}" if len(set(by)) > 3 else ""), flush=True)
    r = Repo("t3code")
    print(f"t3code: {r.n} chunks, vectors of 256 bytes {r.n * 256 / 1e6:.0f} MB, as signs {r.n * 32 / 1e6:.1f} MB; postings of Shimmer {r.sparse.nnz / 1e6:.0f} million, {r.sparse.nnz / r.n:.0f} per chunk")
