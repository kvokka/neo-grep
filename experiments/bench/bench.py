"""Score any code-search tool on semble's benchmark (1251 queries, 63 repos, 19 languages).

Usage (from experiments/bench):
    uv run bench.py sync                      # clone the 63 pinned repos into experiments/_data/semble-bench
    uv run bench.py run semble                # score a tool; also: ripgrep, semble-cli, neo-grep, zvec-grep
    uv run bench.py run neo-grep --repo flask --language go
    uv run bench.py selftest                  # metric self-check

An adapter is a function (repo_path, query, top_k) -> ranked list of {"path", "start_line", "end_line"}.
Paths are relative to repo_path. start_line/end_line may be None: the hit then covers the whole file.
Metrics follow semble's benchmarks/metrics.py, so semble's numbers are reproducible here.
"""

import argparse
import json
import math
import os
import re
import shlex
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
REPOS_DIR = Path(os.environ.get("BENCH_REPOS", HERE.parent / "_data" / "semble-bench"))
RESULTS_DIR = HERE / "results"
K = 10


# ---------------------------------------------------------------- adapters


def _semble_api(content=("code",)):
    from semble import SembleIndex  # imported lazily: only this adapter needs semble
    from semble.types import ContentType

    indexes: dict[Path, SembleIndex] = {}

    def search(repo_path, query, top_k):
        if repo_path not in indexes:
            indexes.clear()  # one repo at a time keeps memory flat
            indexes[repo_path] = SembleIndex.from_path(repo_path, [ContentType(c) for c in content])
        hits = indexes[repo_path].search(query, top_k=top_k)
        return [{"path": h.chunk.file_path, "start_line": h.chunk.start_line, "end_line": h.chunk.end_line} for h in hits]

    return search


def _semble_cli():
    exe = os.environ.get("SEMBLE_BIN", "semble")

    def search(repo_path, query, top_k):
        out = _run([exe, "search", query, str(repo_path), "-k", str(top_k), "--max-snippet-lines", "0"], repo_path)
        res = json.loads(out).get("results", []) if out.strip() else []
        return [{"path": r["file_path"], "start_line": r["start_line"], "end_line": r["end_line"]} for r in res]

    return search


_STOP = frozenset(
    "a an and are as at be by do does for from has have how if in is it not of on or the to was what when where which"
    " who why with this that into".split()
)


def _ripgrep(flags=()):
    exe = os.environ.get("RG_BIN", "rg")

    def search(repo_path, query, top_k):
        words = {w for w in re.findall(r"[A-Za-z0-9_]+", query) if len(w) > 2 and w.lower() not in _STOP}
        if not words:
            return []
        cmd = [exe, "--count-matches", "--ignore-case", "--fixed-strings", "--no-messages", *flags]
        for w in sorted(words):
            cmd += ["-e", w]
        counts = []
        for line in _run([*cmd, "."], repo_path, ok=(0, 1)).splitlines():
            path, _, n = line.rpartition(":")
            counts.append((-int(n), path.removeprefix("./")))
        counts.sort()
        return [{"path": p, "start_line": None, "end_line": None} for _, p in counts[:top_k]]

    return search


def _neo_grep():
    """Stub for neo-grep: `ng search --json -k K -- QUERY` run in the repo dir, one JSON object per line.

    Each line: {"path": "src/a.rs", "start_line": 10, "end_line": 42, "score": 1.5}. Override the binary with NG_BIN
    (may include arguments, e.g. NG_BIN="cargo run -q --release --").
    """
    exe = shlex.split(os.environ.get("NG_BIN", "ng"))

    def search(repo_path, query, top_k):
        out = _run([*exe, "search", "--json", "-k", str(top_k), "--", query], repo_path)
        return [json.loads(line) for line in out.splitlines() if line.strip()]

    return search


def _zvec(preview, tree_of, mode):
    """zg v0.3.1. `full`: the hit is the whole entity. `short` (CLI default): the printed lines.

    zvec-grep writes its index into the tree, so `tree_of(repo_path)` gives the indexed copy to search. `mode`: "direct"
    (one process opens the index and answers) or "server" (through the daemon, which is started and left running).
    """
    home = HERE.parent / "_data"
    env = {**os.environ, "ZVEC_GREP_HOME": str(home / "zg-home"), "ZVEC_GREP_MODEL_CACHE": str(home / "zg-models"),
           "ZVEC_GREP_MODE": mode}
    exe = str(home / "zg-install/node_modules/.bin/zg")
    if mode == "server":
        _run([exe, "--server", "on"], home, env=env)
    head = re.compile(r"#\d+ (.+?):(\d+)(?:-(\d+))?$")

    def search(repo_path, query, top_k):
        cmd = [exe, "--limit", str(top_k), "--preview", "short", "--color", "never", "--refresh", "off", "--", query]
        hits = []
        for line in _run(cmd, tree_of(repo_path), env=env).splitlines():
            if m := head.match(line):
                hits.append({"path": m[1], "start_line": int(m[2]), "end_line": int(m[3] or m[2]), "shown": []})
            elif hits and (m := re.match(r"\s*(\d+)(?:: |:$|\t)", line)):
                hits[-1]["shown"].append(int(m[1]))
        for h in hits:
            shown = h.pop("shown")
            if preview == "short" and shown:
                h["start_line"], h["end_line"] = min(shown), max(shown)
        return hits

    search.index = lambda tree: _run([exe, "--index", ".", "--color", "never"], tree, env=env)
    return search


def _zvec_bench(preview):
    @cache
    def tree_of(repo_path):
        name = repo_path.relative_to(REPOS_DIR)
        copy = REPOS_DIR.with_name(REPOS_DIR.name + "-zg")
        if not (copy / name.parts[0]).exists():  # the whole repository: ignore files above the benchmark root count
            copy.mkdir(exist_ok=True)
            subprocess.run(["cp", "-a", "--reflink=auto", REPOS_DIR / name.parts[0], copy], check=True)
        search.index(copy / name)  # does nothing when the index is complete
        return copy / name

    search = _zvec(preview, tree_of, "direct")
    return search


ADAPTERS = {
    "semble": _semble_api, "semble-cli": _semble_cli, "ripgrep": _ripgrep, "neo-grep": _neo_grep,
    "zvec-grep": lambda: _zvec_bench("full"), "zvec-grep-short": lambda: _zvec_bench("short"),
}


def _run(cmd, cwd, ok=(0,), env=None):
    proc = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=600)
    if proc.returncode not in ok:
        raise RuntimeError(f"{cmd[0]} exited {proc.returncode}: {proc.stderr.strip()[:500]}")
    return proc.stdout


# ---------------------------------------------------------------- metrics (semble's definitions)


def _path_matches(hit, target):
    # semble's rule: equal, or either path is a /-suffix of the other.
    return hit == target or hit.endswith("/" + target) or target.endswith("/" + hit)


def _covers(hit, target):
    if not _path_matches(hit["path"].replace("\\", "/"), target["path"]):
        return False
    if target.get("start_line") is None or hit.get("start_line") is None:
        return True
    return not (hit["end_line"] < target["start_line"] or hit["start_line"] > target["end_line"])


def score_query(hits, targets, k=K):
    """Return (ndcg@k, recall@k, mrr@k). Each target counts at the rank of the first hit that covers it."""
    ranks = []
    for t in targets:
        rank = next((i for i, h in enumerate(hits[:k], 1) if _covers(h, t)), None)
        if rank is not None:
            ranks.append(rank)
    if not targets:
        return 0.0, 0.0, 0.0
    gains = [0] * k
    for r in ranks:
        gains[r - 1] = 1  # two targets hit by one chunk count once, as in semble
    dcg = sum(g / math.log2(i + 2) for i, g in enumerate(gains))
    ideal = sum(1 / math.log2(i + 2) for i in range(min(k, len(targets))))
    return dcg / ideal, len(ranks) / len(targets), (1 / min(ranks)) if ranks else 0.0


def _target(raw):
    return {"path": raw} if isinstance(raw, str) else {**raw, "path": str(raw["path"])}


# ---------------------------------------------------------------- data


def load_specs():
    return {r["name"]: r for r in json.loads((DATA / "repos.json").read_text())}


def load_tasks(specs):
    tasks = []
    for f in sorted((DATA / "annotations").glob("*.json")):
        spec = specs.get(f.stem)
        if spec is None:
            continue
        for item in json.loads(f.read_text()):
            q = item["query"]
            category = item.get("category") or (
                "symbol" if " " not in q.strip() else "architecture" if q.lower().startswith("how ") else "semantic"
            )
            targets = [_target(t) for t in item.get("relevant", []) + item.get("secondary", [])]
            tasks.append({"repo": f.stem, "language": spec["language"], "query": q, "category": category, "targets": targets})
    return tasks


def repo_dir(spec):
    root = REPOS_DIR / spec["name"]
    return root / spec["benchmark_root"] if spec.get("benchmark_root") else root


# ---------------------------------------------------------------- commands


def cmd_sync(args):
    specs = [s for n, s in load_specs().items() if not args.repo or n in args.repo]
    REPOS_DIR.mkdir(parents=True, exist_ok=True)

    def sync(spec):
        d = REPOS_DIR / spec["name"]
        git = ["git", "-C", str(d)]
        if (d / ".git").exists() and subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip() == spec["revision"]:
            return f"ok      {spec['name']}"
        d.mkdir(exist_ok=True)
        for cmd in (
            [*git, "init", "-q"],
            [*git, "remote", "add", "origin", spec["url"]],
            [*git, "fetch", "-q", "--depth", "1", "origin", spec["revision"]],
            [*git, "checkout", "-q", "--detach", "FETCH_HEAD"],
        ):
            p = subprocess.run(cmd, capture_output=True, text=True)
            if p.returncode and "remote origin already exists" not in p.stderr:
                return f"FAILED  {spec['name']}: {p.stderr.strip()[:200]}"
        return f"synced  {spec['name']}"

    with ThreadPoolExecutor(args.jobs) as pool:
        failed = 0
        for line in pool.map(sync, specs):
            print(line, file=sys.stderr)
            failed += line.startswith("FAILED")
    sys.exit(1 if failed else 0)


def _mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def cmd_run(args):
    specs = load_specs()
    tasks = [
        t for t in load_tasks(specs)
        if (not args.repo or t["repo"] in args.repo) and (not args.language or t["language"] in args.language)
    ]
    missing = sorted({t["repo"] for t in tasks if not repo_dir(specs[t["repo"]]).is_dir()})
    if missing:
        sys.exit(f"missing checkouts (run `uv run bench.py sync`): {' '.join(missing)}")
    search = ADAPTERS[args.tool]()

    per_query, per_repo = [], []
    by_repo = defaultdict(list)
    for t in tasks:
        by_repo[t["repo"]].append(t)
    for repo, repo_tasks in sorted(by_repo.items()):
        path = repo_dir(specs[repo])
        lat, rows = [], []
        for t in repo_tasks:
            started = time.perf_counter()
            try:
                hits, error = search(path, t["query"], args.k), None
            except Exception as e:  # a crashing tool scores 0 on that query, the run goes on
                hits, error = [], str(e)[:300]
            lat.append((time.perf_counter() - started) * 1000)
            ndcg, recall, mrr = score_query(hits, t["targets"], K)
            row = {**{k: t[k] for k in ("repo", "language", "category", "query")}, "ndcg10": ndcg, "recall10": recall,
                   "mrr10": mrr, "ms": round(lat[-1], 2), "top": [h["path"] for h in hits[:3]]}
            if error:
                row["error"] = error
            rows.append(row)
        per_query += rows
        r = {"repo": repo, "language": specs[repo]["language"], "queries": len(rows),
             **{m: _mean([q[m] for q in rows]) for m in ("ndcg10", "recall10", "mrr10")},
             "first_ms": round(lat[0], 1), "p50_ms": round(statistics.median(lat[1:] or lat), 2),
             "errors": sum("error" in q for q in rows)}
        per_repo.append(r)
        print(f"{repo:<20} {r['language']:<11} ndcg@10={r['ndcg10']:.3f} recall@10={r['recall10']:.3f} "
              f"mrr={r['mrr10']:.3f} first={r['first_ms']:.0f}ms p50={r['p50_ms']:.1f}ms"
              + (f" errors={r['errors']}" if r["errors"] else ""), file=sys.stderr)

    metrics = ("ndcg10", "recall10", "mrr10")
    group = lambda rows, key: {  # noqa: E731
        g: {m: round(_mean([r[m] for r in rows if r[key] == g]), 4) for m in metrics} | {"n": sum(r[key] == g for r in rows)}
        for g in sorted({r[key] for r in rows})
    }
    summary = {
        "tool": args.tool,
        "queries": len(per_query),
        "repos": len(per_repo),
        # semble's headline number is the mean over repos; the mean over queries is given next to it.
        "overall_repo_mean": {m: round(_mean([r[m] for r in per_repo]), 4) for m in metrics},
        "overall_query_mean": {m: round(_mean([q[m] for q in per_query]), 4) for m in metrics},
        "by_language": group(per_repo, "language"),  # mean of repo means, as semble does
        "by_category": group(per_query, "category"),  # mean over queries
        "p50_query_ms": round(statistics.median(q["ms"] for q in per_query), 2),
        "errors": sum("error" in q for q in per_query),
    }
    print("\nlanguage      ndcg@10  recall@10  mrr@10", file=sys.stderr)
    for lang, v in summary["by_language"].items():
        print(f"{lang:<12} {v['ndcg10']:>8.3f} {v['recall10']:>10.3f} {v['mrr10']:>7.3f}", file=sys.stderr)
    for cat, v in summary["by_category"].items():
        print(f"{'[' + cat + ']':<12} {v['ndcg10']:>8.3f} {v['recall10']:>10.3f} {v['mrr10']:>7.3f}", file=sys.stderr)
    o, q = summary["overall_repo_mean"], summary["overall_query_mean"]
    print(f"OVERALL (repo mean)  ndcg@10={o['ndcg10']:.4f} recall@10={o['recall10']:.4f} mrr@10={o['mrr10']:.4f}", file=sys.stderr)
    print(f"OVERALL (query mean) ndcg@10={q['ndcg10']:.4f} recall@10={q['recall10']:.4f} mrr@10={q['mrr10']:.4f}", file=sys.stderr)

    out = Path(args.out) if args.out else RESULTS_DIR / f"{args.tool}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"summary": summary, "repos": per_repo, "queries": per_query}, indent=1) + "\n")
    print(f"wrote {out}", file=sys.stderr)


def cmd_selftest(_args):
    t = [{"path": "pkg/a.py"}, {"path": "pkg/b.py", "start_line": 10, "end_line": 20}]
    hit = lambda p, s=None, e=None: {"path": p, "start_line": s, "end_line": e}  # noqa: E731
    assert score_query([hit("a.py"), hit("b.py", 15, 30)], t) == (1.0, 1.0, 1.0)
    assert score_query([hit("x.py"), hit("pkg/b.py", 1, 9)], t) == (0.0, 0.0, 0.0)  # span does not overlap
    nd, rec, mrr = score_query([hit("x.py"), hit("pkg/a.py")], t)
    assert abs(nd - (1 / math.log2(3)) / (1 + 1 / math.log2(3))) < 1e-9 and rec == 0.5 and mrr == 0.5
    assert score_query([hit("x.py")] * 10 + [hit("a.py")], t)[0] == 0.0  # rank 11 is outside @10
    assert len(load_tasks(load_specs())) == 1251
    print("selftest ok")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sync", help="clone the pinned benchmark repos")
    s.add_argument("--repo", action="append")
    s.add_argument("--jobs", type=int, default=6)
    r = sub.add_parser("run", help="score a tool")
    r.add_argument("tool", choices=sorted(ADAPTERS))
    r.add_argument("--repo", action="append")
    r.add_argument("--language", action="append")
    r.add_argument("-k", type=int, default=K, help="results requested from the tool (metrics always use @10)")
    r.add_argument("--out")
    sub.add_parser("selftest")
    args = p.parse_args()
    {"sync": cmd_sync, "run": cmd_run, "selftest": cmd_selftest}[args.cmd](args)


if __name__ == "__main__":
    main()
