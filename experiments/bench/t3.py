"""Score a code-search tool on the t3code query set (experiments/005-t3code-evalset) or on one of the held-out sets
(experiments/021-heldout-sets) at file and at span level.

Usage (from experiments/bench):
    uv run t3.py sync                          # once: clone of t3code without .repos/ -> experiments/_data/t3code-fair
    uv run t3.py run neo-grep                  # fair scope (no vendored .repos/); see ADAPTERS for the other tools
    uv run t3.py run semble --scope default    # the checkout as it is, with .repos/
    uv run t3.py sync --scope juju             # held-out repository -> experiments/_data/heldout; also: otp
    uv run t3.py run neo-grep --scope juju     # score on a held-out set; also: otp
    uv run t3.py table results/t3-*.json       # markdown tables from result files
    uv run t3.py selftest

An adapter has the same shape as in bench.py: (repo_path, query, top_k) -> ranked [{"path", "start_line", "end_line"}].
"""

import argparse
import json
import math
import os
import re
import resource
import statistics
import subprocess
import sys
import time
from pathlib import Path

import bench

sys.path.insert(0, str(bench.HERE.parent / "021-heldout-sets"))
from repos import HELDOUT, REPOS, set_dir  # noqa: E402

EXP = bench.HERE.parent
QUERIES = EXP / "005-t3code-evalset" / "queries.jsonl"
COMMIT = "1b86da638c65818b59a5c166a7cd374294b442cd"
SOURCE = Path(os.environ.get("T3CODE", Path.home() / "proj/work/t3code"))
FAIR = EXP / "_data" / "t3code-fair"
ZG_TREE = EXP / "_data" / "t3code-zg"  # zvec-grep writes its index into the tree, so it has its own clone


def scope_of(name):
    """(checkout, pinned commit, query file) of a scope."""
    if name in REPOS:
        fair = set_dir(name) / "queries-fair.jsonl"  # the first labels and those of 025's blind pool
        return HELDOUT / REPOS[name]["dir"], REPOS[name]["commit"], fair if fair.exists() else set_dir(name) / "queries.jsonl"
    return (FAIR if name == "fair" else SOURCE), COMMIT, QUERIES


K = 10
LINE_BUDGET = 100
METRICS = ("ndcg10", "r5", "r10", "mrr10", "s1")
SPAN_METRICS = (*METRICS, "r100L", "cov5")


# ---------------------------------------------------------------- adapters


def _zvec(preview):
    """zg v0.3.1 through its daemon. `full`: the hit is the whole entity. `short` (CLI default): the printed lines."""
    home = EXP / "_data"
    env = {**os.environ, "ZVEC_GREP_HOME": str(home / "zg-home"), "ZVEC_GREP_MODEL_CACHE": str(home / "zg-models"),
           "ZVEC_GREP_MODE": "server"}
    exe = str(home / "zg-install/node_modules/.bin/zg")
    subprocess.run([exe, "--server", "on"], env=env, check=True, capture_output=True)
    head = re.compile(r"#\d+ (.+?):(\d+)(?:-(\d+))?$")

    def search(repo, query, top_k):
        tree = repo.with_name(repo.name + "-zg") if repo.parent == HELDOUT else ZG_TREE
        cmd = [exe, "--limit", str(top_k), "--preview", "short", "--color", "never", "--refresh", "off", "--", query]
        p = subprocess.run(cmd, cwd=tree, env=env, capture_output=True, text=True, timeout=120)
        if p.returncode:
            raise RuntimeError(p.stderr[:300])
        hits = []
        for line in p.stdout.splitlines():
            if m := head.match(line):
                hits.append({"path": m[1], "start_line": int(m[2]), "end_line": int(m[3] or m[2]), "shown": []})
            elif hits and (m := re.match(r"\s*(\d+)(?:: |:$|\t)", line)):
                hits[-1]["shown"].append(int(m[1]))
        for h in hits:
            shown = h.pop("shown")
            if preview == "short" and shown:
                h["start_line"], h["end_line"] = min(shown), max(shown)
        return hits

    def daemon_rss_mb():
        pid = subprocess.run(["pgrep", "-f", "zg.*--server run"], capture_output=True, text=True).stdout.split()[0]
        return int(re.search(r"VmHWM:\s+(\d+)", Path(f"/proc/{pid}/status").read_text())[1]) / 1024

    search.rss_mb = daemon_rss_mb
    return search


def _neo_grep_020():
    os.environ["NG_RECIPE"] = "020"
    return bench._neo_grep()


ADAPTERS = {
    **bench.ADAPTERS,
    "neo-grep-020": _neo_grep_020,
    "semble-all": lambda: bench._semble_api(("code", "docs", "config")),
    "ripgrep-hidden": lambda: bench._ripgrep(("--hidden", "-g", "!.git")),
    "zvec-grep": lambda: _zvec("full"),
    "zvec-grep-short": lambda: _zvec("short"),
}


# ---------------------------------------------------------------- metrics


def _overlap(hit, span):
    if hit.get("start_line") is None:
        return None  # no lines: counts at file level only
    a, b = max(hit["start_line"], span["start_line"]), min(hit["end_line"], span["end_line"])
    return range(a, b + 1) if a <= b else None


def _rank_metrics(ranks_grades, n_grades):
    """ranks_grades: (rank or None, grade) per target. A target earns grade/log2(rank+1) at the first hit covering it."""
    found = [(r, g) for r, g in ranks_grades if r]
    ideal = sum(g / math.log2(i + 1) for i, g in enumerate(sorted(n_grades, reverse=True)[:K], 1))
    best = min((r for r, _ in found), default=None)
    return {
        # capped: one hit may cover two nested spans at the same rank
        "ndcg10": min(1.0, sum(g / math.log2(r + 1) for r, g in found) / ideal),
        "r5": sum(r <= 5 for r, _ in found) / len(ranks_grades),
        "r10": len(found) / len(ranks_grades),
        "mrr10": 1 / best if best else 0.0,
        "s1": float(best == 1),
    }


def score(hits, spans):
    """{"file": ..., "span": ..., "lines5", "lines10"} for one query. Hits beyond rank 10 are ignored."""
    hits = hits[:K]
    files = {}
    for s in spans:
        files[s["path"]] = max(files.get(s["path"], 0), s["grade"])
    first = lambda test: next((i for i, h in enumerate(hits, 1) if test(h)), None)  # noqa: E731
    out = {
        "file": _rank_metrics([(first(lambda h: h["path"] == p), g) for p, g in files.items()], files.values()),
        "span": _rank_metrics(
            [(first(lambda h: h["path"] == s["path"] and _overlap(h, s)), s["grade"]) for s in spans],
            [s["grade"] for s in spans],
        ),
    }
    size = lambda h: h["end_line"] - h["start_line"] + 1 if h.get("start_line") is not None else 0  # noqa: E731
    out["lines5"], out["lines10"] = sum(map(size, hits[:5])), sum(map(size, hits))
    # r100L: spans reached within the first 100 returned lines (the hit that crosses the budget is cut).
    budget, cut = LINE_BUDGET, []
    for h in hits:
        if budget <= 0 or h.get("start_line") is None:
            break
        cut.append({**h, "end_line": min(h["end_line"], h["start_line"] + budget - 1)})
        budget -= size(h)
    out["span"]["r100L"] = sum(any(h["path"] == s["path"] and _overlap(h, s) for h in cut) for s in spans) / len(spans)
    # cov5: share of the grade-2 lines that the top 5 returns (an overlap of one line is not the answer).
    want = {(s["path"], n) for s in spans if s["grade"] == 2 for n in range(s["start_line"], s["end_line"] + 1)}
    got = {(h["path"], n) for h in hits[:5] for s in spans if h["path"] == s["path"] for n in _overlap(h, s) or ()}
    out["span"]["cov5"] = len(want & got) / len(want)
    return out


def summarize(rows):
    def agg(rs):
        return {
            "n": len(rs),
            "file": {m: round(bench._mean([r["file"][m] for r in rs]), 4) for m in METRICS},
            "span": {m: round(bench._mean([r["span"][m] for r in rs]), 4) for m in SPAN_METRICS},
            "lines5": round(bench._mean([r["lines5"] for r in rs]), 1),
            "lines10": round(bench._mean([r["lines10"] for r in rs]), 1),
        }

    classes = sorted({r["class"] for r in rows})
    return {"overall": agg(rows), **{c: agg([r for r in rows if r["class"] == c]) for c in classes}}


def load_queries(path=QUERIES):
    return [json.loads(line) for line in path.read_text().splitlines()]


def evaluate(search, root, queries=None):
    """Run every query; returns (per-query rows, summary). Used by `run` and by experiments/012-chunking."""
    rows = []
    for q in queries or load_queries():
        started = time.perf_counter()
        try:
            hits, error = search(root, q["query"], K), None
        except Exception as e:  # a crashing tool scores 0 on that query, the run goes on
            hits, error = [], str(e)[:300]
        ms = (time.perf_counter() - started) * 1000
        rows.append({"id": q["id"], "class": q["class"], "query": q["query"], "ms": round(ms, 2),
                     **score(hits, q["relevant"]), "hits": [{k: h.get(k) for k in ("path", "start_line", "end_line")} for h in hits[:K]],
                     **({"error": error} if error else {})})
    return rows, summarize(rows)


# ---------------------------------------------------------------- commands


def cmd_sync(args):
    if args.scope in REPOS:
        root, commit, _ = scope_of(args.scope)
        if not root.exists():
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            subprocess.run(["git", "-C", str(root), "fetch", "-q", "--depth", "1", REPOS[args.scope]["url"], commit], check=True)
        subprocess.run(["git", "-C", str(root), "checkout", "-q", "--detach", commit], check=True)
        print(root)
        return
    if not FAIR.exists():
        subprocess.run(["git", "clone", "-q", "--shared", "--no-checkout", str(SOURCE), str(FAIR)], check=True)
        subprocess.run(["git", "-C", str(FAIR), "sparse-checkout", "set", "--no-cone", "/*", "!/.repos/"], check=True)
    subprocess.run(["git", "-C", str(FAIR), "checkout", "-q", "--detach", COMMIT], check=True)
    print(FAIR)


def cmd_run(args):
    # A fresh cache dir: semble neither reuses a stale index (build time is measured) nor writes to ~/.cache/semble.
    os.environ.setdefault("SEMBLE_CACHE_LOCATION", str(EXP / "_cache" / "semble-t3"))
    root, commit, queries = scope_of(args.scope)
    head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    if head != commit:
        sys.exit(f"{root} is not at {commit[:10]} (run `uv run t3.py sync`)")
    search = ADAPTERS[args.tool]()
    started = time.perf_counter()
    search(root, "warm up the index", K)  # the first call builds the index or loads it
    first_s = time.perf_counter() - started
    rows, summary = evaluate(search, root, load_queries(queries))
    rss = getattr(search, "rss_mb", None)
    usage = {w: resource.getrusage(w).ru_maxrss / 1024 for w in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)}
    lat = sorted(r["ms"] for r in rows)
    cost = {
        "first_call_s": round(first_s, 2),
        "p50_ms": round(statistics.median(lat), 1),
        "p95_ms": round(lat[int(len(lat) * 0.95)], 1),
        # in-process tools: this process; CLI tools: the largest child; daemon: the daemon
        "peak_rss_mb": round(rss() if rss else usage[resource.RUSAGE_SELF if args.tool in ("semble", "semble-all") else resource.RUSAGE_CHILDREN]),
        "errors": sum("error" in r for r in rows),
    }
    out = Path(args.out) if args.out else bench.RESULTS_DIR / f"t3-{args.tool}-{args.scope}.json"
    out.write_text(json.dumps({"tool": args.tool, "scope": args.scope, "cost": cost, "summary": summary, "queries": rows}, indent=1) + "\n")
    print_tables([out])
    print(f"wrote {out}", file=sys.stderr)


def print_tables(paths):
    runs = [json.loads(Path(p).read_text()) for p in paths]
    name = lambda r: f"{r['tool']} ({r['scope']})"  # noqa: E731
    cell = lambda v: f"{v:.3f}".removeprefix("0") if v < 1 else f"{v:.2f}"  # noqa: E731
    print("| tool | " + " | ".join(f"file {m}" for m in METRICS) + " | " + " | ".join(f"span {m}" for m in SPAN_METRICS)
          + " | lines top 5 | lines top 10 |\n|" + " --- |" + " ---: |" * (len(METRICS) + len(SPAN_METRICS) + 2))
    for r in runs:
        o = r["summary"]["overall"]
        print(f"| {name(r)} | " + " | ".join([*(cell(o["file"][m]) for m in METRICS), *(cell(o["span"][m]) for m in SPAN_METRICS),
                                             f"{o['lines5']:.0f}", f"{o['lines10']:.0f}"]) + " |")
    classes = [c for c in runs[0]["summary"] if c != "overall"]
    print("\nPer class, `file NDCG@10 / span NDCG@10 / span recall@5 / lines in top 5`:\n\n| tool | " + " | ".join(classes)
          + " |\n| --- |" + " --- |" * len(classes))
    for r in runs:
        cells = [r["summary"][c] for c in classes]
        print(f"| {name(r)} | " + " | ".join(
            f"{cell(c['file']['ndcg10'])} / {cell(c['span']['ndcg10'])} / {cell(c['span']['r5'])} / {c['lines5']:.0f}" for c in cells) + " |")
    if all("cost" in r for r in runs):
        print("\n| tool | first call, s | p50, ms | p95, ms | peak RSS, MB | errors |\n| --- |" + " ---: |" * 5)
        for r in runs:
            print(f"| {name(r)} | " + " | ".join(str(v) for v in r["cost"].values()) + " |")


def cmd_selftest(_args):
    span = lambda p, s, e, g: {"path": p, "start_line": s, "end_line": e, "grade": g}  # noqa: E731
    hit = lambda p, s=None, e=None: {"path": p, "start_line": s, "end_line": e}  # noqa: E731
    two = [span("a", 10, 19, 2), span("b", 1, 5, 1)]
    r = score([hit("a", 15, 30), hit("b", 5, 5)], two)
    assert r["span"] == {"ndcg10": 1, "r5": 1, "r10": 1, "mrr10": 1, "s1": 1, "r100L": 1, "cov5": 0.5} and r["lines5"] == 17
    r = score([hit("a", 1, 9), hit("a", 19, 19)], two)  # right file, wrong lines first
    assert r["file"]["s1"] == 1 and r["span"]["s1"] == 0 and r["span"]["mrr10"] == 0.5 and r["span"]["r10"] == 0.5
    assert abs(r["span"]["ndcg10"] - (2 / math.log2(3)) / (2 + 1 / math.log2(3))) < 1e-9
    r = score([hit("a"), hit("b")], two)  # no lines: file level only
    assert r["file"]["ndcg10"] == 1 and r["span"]["ndcg10"] == 0 and r["lines10"] == 0
    r = score([hit("x", 1, 95), hit("a", 1, 50)], two)  # 5 lines of budget left: a:1-5 misses the span
    assert r["span"]["r5"] == 0.5 and r["span"]["r100L"] == 0
    assert score([hit("a", 1, 30)], [span("a", 5, 5, 2), span("a", 1, 30, 1)])["span"]["ndcg10"] == 1  # nested spans
    assert score([hit("a", 10, 19)] * 20, two)["span"]["r10"] == 0.5 and len(load_queries()) == 240
    print("selftest ok")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sync")
    s.add_argument("--scope", choices=("fair", *REPOS), default="fair")
    r = sub.add_parser("run")
    r.add_argument("tool", choices=sorted(ADAPTERS))
    r.add_argument("--scope", choices=("fair", "default", *REPOS), default="fair")
    r.add_argument("--out")
    t = sub.add_parser("table")
    t.add_argument("files", nargs="+")
    sub.add_parser("selftest")
    args = p.parse_args()
    {"sync": cmd_sync, "run": cmd_run, "table": lambda a: print_tables(a.files), "selftest": cmd_selftest}[args.cmd](args)


if __name__ == "__main__":
    main()
