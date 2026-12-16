"""The tables of README.md from results/; no tool runs. `tables.py exact`, or `semantic` after semantic.py."""
import json, os, random, statistics, sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
R = Path(os.environ.get("RESULTS", HERE / "results"))
sys.path.insert(0, str(HERE.parent / "029-search-cost"))
from tables import REPOS, low_high, mb, ms, p95, total_cpu  # noqa: E402

median = statistics.median
KINDS = ("wall", "cpu", "rss", "rss plain")


def verdict(r):
    return "won" if r[2] < 1 else "lost" if r[1] > 1 else "tie"


def cell(r):
    v = verdict(r)
    text = f"{r[0]:.2f} [{r[1]:.2f}, {r[2]:.2f}]"
    return text if v == "won" else f"**{text} {v}**"


def counts(rows, kind):
    c = Counter(verdict(r["ratios"][kind]) for r in rows)
    return f"{c['won']} / {c['tie']} / {c['lost']}"


def total(rows, name, column):
    return sum(median(s[column] for s in r["samples"][name]) for r in rows)


def ratio(base, ng):
    rng = random.Random(47)
    pick = lambda xs: median(rng.choices(xs, k=len(xs)))  # noqa: E731
    draws = sorted(pick(ng) / pick(base) for _ in range(2000))
    return median(ng) / median(base), draws[49], draws[1950]


def hyperfine(folder):
    """The rows of run.sh of 003, with the same interval. hyperfine runs one command after the other, not in turns."""
    rows = []
    for file in sorted((R / folder).glob("*.json")):
        base, ng = json.loads(file.read_text())["results"]
        of = lambda x: ([m["time_wall_clock"]["value"] * 1e3 for m in x["measurements"]],  # noqa: E731
                        [(m["time_user"]["value"] + m["time_system"]["value"]) * 1e3 for m in x["measurements"]],
                        [m["memory_peak_resident"]["value"] / 2**20 for m in x["measurements"]])
        rows.append({"id": file.stem, "ratios": {k: ratio(b, n) for k, b, n in zip(KINDS, of(base), of(ng))}})
    return rows


def exact():
    suite = {f: hyperfine(f) for f in ("suite-huge", "suite-plain")}
    # trees.json of measure.py is kept as one file per tree, because the commit hook refuses more than 500 KB
    trees = ("juju", "otp", "iggy", "galaxy", "gravitino", "velox", "orchard", "flow")
    files = {"suite": ["suite"], "trees": [f"trees-{t}" for t in trees], "cpp": ["cpp"], "moved": ["moved"]}
    files = {f: parts for f, parts in files.items() if (R / f"{parts[0]}.json").exists()}
    data = {f: [row for part in parts for row in json.loads((R / f"{part}.json").read_text())["rows"]] for f, parts in files.items()}
    print("| won / tie / lost | rows | wall | CPU | peak RSS |\n| --- | ---: | --- | --- | --- |")
    for f, rows in suite.items():
        for tool in ("rg", "sg"):
            part = [r for r in rows if r["id"].startswith(tool)]
            print(f"| {f}, {tool} | {len(part)} | " + " | ".join(counts(part, k) for k in KINDS[:3]) + " |")
            for r in part:
                for k in KINDS[:3]:
                    if verdict(r["ratios"][k]) != "won":
                        print("    not won:", f, r["id"], k, cell(r["ratios"][k]))
    print("\n| group | checks | same output | wall | CPU | RSS | RSS, competitor without huge pages | total wall ms | total CPU ms |\n| --- | ---: | ---: | --- | --- | --- | --- | --- | --- |")
    groups = {}
    for rows in data.values():
        for r in rows:
            groups.setdefault((r["group"], r["tool"]), []).append(r)
    for tool in ("rg", "sg"):
        groups["eight trees", tool] = [r for r in data["trees"] if r["tool"] == tool]
    for (group, tool), rows in groups.items():
        t = [f"{total(rows, 'base', c):,.0f} to {total(rows, 'ng', c):,.0f}" for c in (0, 1)]
        print(f"| {group}, {tool} | {len(rows)} | {sum(r['same'] for r in rows)} | " + " | ".join(counts(rows, k) for k in KINDS) + f" | {t[0]} | {t[1]} |")
    for f, rows in data.items():
        print(f"\n### {f}: not won\n\n| check | arguments | wall | CPU | RSS | RSS, no huge pages | MiB: competitor, without huge pages, `ng` |\n| --- | --- | --- | --- | --- | --- | --- |")
        for r in rows:
            if any(verdict(r["ratios"][k]) != "won" for k in KINDS) or f == "moved":
                args = " ".join(a for a in r["args"] if a != "-e").replace("|", "\\|")
                rss = ", ".join(f"{median(s[2] for s in r['samples'][n]):.1f}" for n in ("base", "plain", "ng"))
                print(f"| {r['id'] if f != 'moved' else r['group']} | `{args}` | " + " | ".join(cell(r["ratios"][k]) for k in KINDS) + f" | {rss} |")


def load(name):
    return json.loads((R / f"{name}.json").read_text())


def versus(samples, ours, theirs, key="wall"):
    """The difference of the medians of all calls with a 95% interval from 10,000 draws of the queries (032), and the queries where ours is faster."""
    by = [[[r[key] for r in samples[t] if r["query"] == q] for q in range(30)] for t in (ours, theirs)]
    rng = random.Random(32)

    def difference(queries):
        a, b = (median(w for q in queries for w in side[q]) for side in by)
        return a - b

    drawn = sorted(difference([rng.randrange(30) for _ in range(30)]) for _ in range(10000))
    won = "won" if drawn[9749] < 0 else "lost" if drawn[249] > 0 else "tie"
    faster = sum(median(a) < median(b) for a, b in zip(*by, strict=True))
    return f"{difference(range(30)):+,.1f} [{drawn[249]:+,.1f}, {drawn[9749]:+,.1f}], {faster} of 30, {won}"


def table(title, rows):
    print(f"\n| {title} | " + " | ".join(REPOS) + " |\n| --- |" + " ---: |" * 3)
    for name, cells in rows:
        print(f"| {name} | " + " | ".join(cells) + " |")


def semantic():
    b, q, lat, pause, edit, emcp, mem = ({r: load(p.format(r)) for r in REPOS} for p in (
        "cost-{}-build", "cost-{}-query", "{}-latency", "{}-pause", "cost-{}-edit", "{}-editmcp", "{}-memory"))
    tools = {"ng": "`ng search`", "semble": "semble", "semble-all": "semble, all content", "zvec": "zvec-grep"}
    for key, show in (("wall", ms), ("cpu", ms), ("rss", mb)):
        table(f"cold build, {key}: median (min to max) of 3", [(n, [low_high(b[r]["samples"][t], key, show) for r in REPOS]) for t, n in tools.items()])
    table("index on disk", [(n, [mb(b[r]["size"][t]["mb"]) for r in REPOS]) for t, n in tools.items()])
    for key, show in (("wall", ms), ("cpu", ms), ("rss", mb)):
        table(f"warm query, one process: {key}, median (p95) of 150", [(n, [f"{show(median(x[key] for x in q[r]['samples'][t]))} ({show(p95([x[key] for x in q[r]['samples'][t]]))})" for r in REPOS]) for t, n in tools.items()])
        table(f"`ng` minus the other, {key}", [(tools[t], [versus(q[r]["samples"], "ng", t, key) for r in REPOS]) for t in list(tools)[1:]])
    res = {"ng-mcp": "`ng mcp`", "ng": "`ng search`, one process each", "semble": "resident semble", "semble-all": "resident semble, all content", "zvec-server": "zvec-grep daemon"}
    for name, d in (("no pause, 150 calls", lat), ("one second of pause before every call, 60 calls", pause)):
        table(f"{name}: wall, median (p95)", [(n, [f"{ms(median(x['wall'] for x in d[r]['samples'][t]))} ({ms(p95([x['wall'] for x in d[r]['samples'][t]]))})" for r in REPOS]) for t, n in res.items()])
        table("CPU per call, mean", [(n, [ms(total_cpu(d[r]["samples"][t])) for r in REPOS]) for t, n in res.items()])
        table("difference of the medians, ms", [(f"{res[a]} minus {res[o]}", [versus(d[r]["samples"], a, o) for r in REPOS]) for a in ("ng-mcp", "ng") for o in ("semble", "semble-all", "zvec-server")])
    table("RSS between calls (anonymous), peak", [(res[t], [f"{mb(i['rss'])} ({mb(i['anon'])}), {mb(i['peak'])}" for i in (lat[r]["idle"][t] for r in REPOS)]) for t in ("ng-mcp", "semble", "semble-all", "zvec-server")])
    table("`ng mcp` after 1,100 calls: RSS, peak", [("`ng mcp`", [f"{mb(mem[r]['rows'][-1]['rss'])}, {mb(mem[r]['rows'][-1]['peak'])}" for r in REPOS])])
    rows = lambda r, t, c: [x for x in emcp[r]["rows"] if (x["tool"], x["call"]) == (t, c)]  # noqa: E731
    seen = lambda xs: f"{low_high(xs, 'wall')}, {sum(x['seen'] for x in xs)} of {len(xs)}"  # noqa: E731
    table("after an edit: median (min to max), shows it", [(n, [seen(rows(r, t, c)) for r in REPOS]) for t, c, n in (
        ("ng-mcp", 1, "`ng mcp`, first call"), ("ng", 1, "`ng search`, first process"), ("semble", 1, "resident semble, as it is"), ("semble, loaded again", 1, "resident semble, index loaded again"),
        ("semble-all, loaded again", 1, "the same, all content"))])
    e = lambda r, t: [x for x in edit[r]["rows"] if x["tool"] == t and x["edit"]]  # noqa: E731
    table("after an edit, commands and the daemon of zvec-grep", [(t, [seen(e(r, t)) for r in REPOS]) for t in ("ng", "semble", "semble-all", "zvec", "zvec --refresh wait", "zvec-server", "zvec-server --refresh wait")])
    table("the daemon shows it after, s", [("zvec-grep daemon", [", ".join("never" if x["seen_after_s"] is None else f"{x['seen_after_s']:.1f}" for x in e(r, "zvec-server")) for r in REPOS])])


{"exact": exact, "semantic": semantic}[sys.argv[1]]()
