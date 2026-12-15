"""The cost tables of README.md from results/cost-*.json; no tool runs.

    python3 tables.py
"""

import json
import statistics
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"
REPOS = ("t3code", "juju", "galaxy")
median = statistics.median


def p95(xs):
    """Nearest rank."""
    return sorted(xs)[max(0, -(-len(xs) * 95 // 100) - 1)]


def ms(v):
    return f"{v / 1e3:.1f} s" if v >= 9950 else f"{v / 1e3:.2f} s" if v >= 995 else f"{v:.0f} ms" if v >= 99.5 else f"{v:.1f} ms"


def mb(v):
    return f"{v:,.0f} MB" if v >= 1 else "0"


def spread(rows, key, show=ms, high=p95):
    xs = [r[key] for r in rows]
    return f"{show(median(xs))} ({show(high(xs))})"


def low_high(rows, key, show=ms):
    xs = [r[key] for r in rows]
    return f"{show(median(xs))} ({show(min(xs))} to {show(max(xs))})"


def rounds(rows, key="wall"):
    """The medians of the rounds: how far the number moves when the same work runs again."""
    by = [median(r[key] for r in rows if r["round"] == n) for n in sorted({r["round"] for r in rows})]
    return f"{ms(min(by))} to {ms(max(by))}"


def row(title, *cells):
    print(f"| {title} | " + " | ".join(cells) + " |")


def total_cpu(rows):
    """Client and daemon. The daemon's share comes in steps of 10 ms, so only its mean is right."""
    return statistics.mean(r["cpu"] + r.get("daemon_cpu", 0) for r in rows)


def repo_table(repo, ratios):
    build, query, resident, edit = (json.loads((RESULTS / f"cost-{repo}-{s}.json").read_text()) for s in ("build", "query", "resident", "edit"))
    tools = ["ng", "semble", "semble-all", "zvec"]
    b, q, r = build["samples"], query["samples"], resident["samples"]
    print(f"\n### {repo}\n\n| | `ng search` | semble, default | semble, all content | zvec-grep 0.3.1 |\n| --- |" + " ---: |" * 4)
    row("files indexed", *(f"{build['files'][t]:,}" for t in tools))
    row("**cold build**, wall", *(low_high(b[t], "wall") for t in tools))
    row("cold build, CPU", *(low_high(b[t], "cpu") for t in tools))
    row("cold build, peak RSS", *(low_high(b[t], "rss", mb) for t in tools))
    row("index on disk", *(mb(build["size"][t]["mb"]) for t in tools))
    row("**warm query, one process each**, wall", *(spread(q[t], "wall") for t in tools))
    row("the same, medians of the 5 rounds", *(rounds(q[t]) for t in tools))
    row("the same, CPU", *(spread(q[t], "cpu") for t in tools))
    row("the same, peak RSS", *(spread(q[t], "rss", mb) for t in tools))
    res = ["ng", "semble", "semble-all", "zvec-server"]
    row("**resident mode**, wall", f"none; one process each: {spread(r['ng'], 'wall')}", *(spread(r[t], "wall") for t in res[1:]))
    row("the same, CPU, mean", f"one process each: {ms(total_cpu(r['ng']))}", *(ms(total_cpu(r[t])) for t in res[1:]))
    idle = resident["idle"]
    row("memory between queries: RSS (of it anonymous)", "0", *(f"{mb(idle[t]['rss'])} ({mb(idle[t]['anon'])})" for t in res[1:]))

    e = lambda tool, kind: [x for x in edit["rows"] if x["tool"] == tool and x["edit"] == kind]  # noqa: E731
    seen = lambda rows: f"{sum(x['seen'] for x in rows)} of {len(rows)}"  # noqa: E731
    cold_tools = ["ng", "semble", "semble-all", "zvec --refresh wait"]
    both = {t: e(t, "comment") + e(t, "function") for t in cold_tools}
    row("**first query after an edit**, wall", *(low_high(both[t], "wall") for t in cold_tools[:3]), low_high(both[cold_tools[3]], "wall") + " with `--refresh wait`")
    row("the same, CPU", *(low_high(both[t], "cpu") for t in cold_tools))
    row("shows the edit: comment, function", *(f"{seen(e(t, 'comment'))}, {seen(e(t, 'function'))}" for t in cold_tools))

    plain, server, waited = e("zvec", "comment") + e("zvec", "function"), e("zvec-server", "function"), e("zvec-server --refresh wait", "function")
    late = [x["seen_after_s"] for x in server]
    print(f"\n- zvec-grep without a flag, one process: {low_high(plain, 'wall')}, shows the edit {seen(plain)}.")
    print(f"- zvec-grep's daemon without a flag: {low_high(server, 'wall')}, shows the edit {seen(server)}; it does after "
          f"{median(late):.1f} s ({min(late):.1f} to {max(late):.1f}) and {ms(median(x['refresh_cpu'] for x in server))} of CPU time. "
          f"With `--refresh wait`: {low_high(waited, 'wall')}, shows it {seen(waited)}"
          + (f" (exit code 1 and no results {failed} times)." if (failed := sum(x.get("code", 0) for x in waited)) else "."))
    before, after = idle["zvec-server"], edit["daemon_after_refreshes"]
    print(f"- zvec-grep's daemon: {mb(idle['zvec-server before the first query']['rss'])} before the first query, {mb(before['rss'])} after 150 queries, "
          f"{mb(after['rss'])} ({mb(after['anon'])} anonymous) after 10 refreshes; {before['cpu_per_s']:.1f} ms of CPU time per second when idle.")
    second = {t: low_high(e(f"{t}, second query", "comment") + e(f"{t}, second query", "function"), "wall") for t in tools[:3]}
    print(f"- Second query after the edit: `ng` {second['ng']}, semble {second['semble']}, all content {second['semble-all']}. `ng` rebuilt its index: {edit['ng_index_rebuilt']}.")
    parts = build["size"]["ng parts"]
    print(f"- `ng index --only semantic`: {low_high(b['ng-semantic'], 'wall')}, CPU {ms(median(x['cpu'] for x in b['ng-semantic']))}, "
          f"{mb(parts['.sem'])} of the index ({mb(parts['.idx'])} are the text index). `ng search` with no index at all: {low_high(b['ng-in-memory'], 'wall')}.")
    print(f"- Memory of all processes of a build together: " + ", ".join(f"{t} {mb(median(x['tree'] for x in b[t]))}" for t in tools) + f". Model of zvec-grep: `{build['files']['zvec model']}`.")
    load = "; ".join(f"{d['stage']} {d['load'][0][0]:.1f} to {d['load'][1][0]:.1f}" for d in (build, query, resident, edit))
    print(f"- Load average at the start and the end: {load}. Edited file: `{edit['edited']}`, {edit['edited_bytes']:,} bytes.")

    for t, warm, after_edit in zip(tools[1:], res[1:], cold_tools[1:]):
        x = lambda rows, key, base: median(v[key] for v in rows) / median(v[key] for v in base)  # noqa: E731
        ratios.setdefault(t, {})[repo] = {
            "cold build, wall": x(b[t], "wall", b["ng"]), "cold build, CPU": x(b[t], "cpu", b["ng"]), "cold build, peak RSS": x(b[t], "rss", b["ng"]),
            "index on disk": build["size"][t]["mb"] / build["size"]["ng"]["mb"],
            "warm query, one process each, wall": x(q[t], "wall", q["ng"]), "warm query, p95": p95([v["wall"] for v in q[t]]) / p95([v["wall"] for v in q["ng"]]),
            "warm query, CPU": x(q[t], "cpu", q["ng"]), "warm query, peak RSS": x(q[t], "rss", q["ng"]),
            "resident mode against one `ng` process, wall": x(r[warm], "wall", r["ng"]), "resident mode against one `ng` process, CPU": total_cpu(r[warm]) / total_cpu(r["ng"]),
            "first query that shows an edit, wall": x(both[after_edit], "wall", both["ng"]), "the same edit, CPU": x(both[after_edit], "cpu", both["ng"]),
        }


def main():
    assert p95(list(range(1, 101))) == 95 and p95([1, 2]) == 2
    ratios = {}
    for repo in REPOS:
        repo_table(repo, ratios)
    print("\n### Ratios: the tool divided by `ng`, t3code / juju / galaxy\n\n| | semble, default | semble, all content | zvec-grep 0.3.1 |\n| --- |" + " ---: |" * 3)
    for what in ratios["zvec"]["juju"]:
        row(what, *(" / ".join(f"{v:.0f}x" if v >= 9.95 else f"{v:.1f}x" for v in (ratios[t][r][what] for r in REPOS)) for t in ("semble", "semble-all", "zvec")))


if __name__ == "__main__":
    main()
