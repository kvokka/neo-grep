"""Recipe 037 against 031 on the tuning data, every set and class, and each part alone. $P/tuning.py"""
from final import *  # noqa: F403


def made(way):
    out = {}
    for name in dict.fromkeys(t[0] for t in TASKS):
        r = Repo(name)
        V = stored(r)
        for i in range(len(r.queries)):
            out[name, i] = prepare037(r, i, V) if way == "037" else prepare(r, i)
    return out


def others():
    """File and span NDCG of the other tools on juju and otp, from the runs of 034."""
    got = {}
    for s in NEW:
        want = {q["id"]: q["relevant"] for q in t3.load_queries(t3.scope_of(s)[2])}
        for tool in ("semble", "semble-all", "zvec-grep", "zvec-grep-short"):
            for q in json.loads((EXP / f"034-blind-judging/results/{tool}-{s}.json").read_text())["queries"]:
                x = t3.score(q["hits"], want[q["id"]])
                got.setdefault(q["id"], {})[tool] = (x["file"]["ndcg10"], x["span"]["ndcg10"])
    return got


if __name__ == "__main__":
    old, new = made("031"), made("037")
    a, b = run(old), run(new, **RECIPE)
    sets, cls, ids = (np.array([t[n] for t in TASKS]) for n in (2, 3, 5))
    repo = np.array([t[0] for t in TASKS])
    print("| set | class | n | file 031 | 037 | change | span 031 | 037 | change | better / worse | r100L | lines top 5 |\n" + "| --- " * 12 + "|")
    for s in ("semble", "t3code", *NEW):
        for c in ("all", *sorted(set(cls[sets == s]))):
            m = (sets == s) & ((cls == c) | (c == "all"))
            d = b[m] - a[m]
            group = list(repo[m]) if s == "semble" and c == "all" else None
            print(f"| {s} | {c} | {m.sum()} | {a[m][:, 0].mean():.3f} | {b[m][:, 0].mean():.3f} | {interval(d[:, 0], group)} | {a[m][:, 1].mean():.3f} | {b[m][:, 1].mean():.3f} | {interval(d[:, 1], group)} "
                  f"| {(d[:, 1] > 1e-9).sum()} / {(d[:, 1] < -1e-9).sum()} | {a[m][:, 2].mean():.3f} -> {b[m][:, 2].mean():.3f} | {a[m][:, 3].mean():.0f} -> {b[m][:, 3].mean():.0f} |")
    print("\n| tuning set | level | 037 | best other | 037 minus it |\n| --- | --- | --- | --- | --- |")
    o = others()
    for s in (*NEW, "otp symbol", "both docs", "both nl-code"):
        m = np.isin(sets, NEW) if "both" in s else sets == s.split()[0]
        if " " in s:
            m = m & (cls == s.split()[1])
        for j, level in enumerate(("file", "span")):
            x = {t: np.array([o[i][t][j] for i in ids[m]]) for t in ("semble", "semble-all", "zvec-grep", "zvec-grep-short")}
            t = max(x, key=lambda t: x[t].mean())  # noqa: B023
            print(f"| {s} | {level} | {b[m][:, j].mean():.3f} | {t} {x[t].mean():.3f} | {interval(b[m][:, j] - x[t])} |")
    print("\nparts alone, on juju, otp and t3code")
    big = sets != "semble"
    for n, v in {"vector": run(new), "member": run(old, member=True), "kind": run(old, kind=True)}.items():
        d = v - a
        print(f"{n}: {interval(d[big][:, 0])} / {interval(d[big][:, 1])}, better {(d[big][:, 1] > 1e-9).sum()}, worse {(d[big][:, 1] < -1e-9).sum()}, r100L {interval(d[big][:, 2])}, lines in the top 5 {a[big][:, 3].mean():.1f} -> {v[big][:, 3].mean():.1f}; semble {interval(d[~big][:, 0], list(repo[~big]))}")
