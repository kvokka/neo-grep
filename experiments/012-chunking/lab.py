"""Chunker laboratory: semble 0.9.1 with its chunker and file filter replaced, everything else unchanged.

Usage (from experiments/bench; needs up to ~4 GB, hence the lock):
    flock ../_cache/heavy.lock uv run ../012-chunking/lab.py t3 VARIANT...    # t3code set, span level
    flock ../_cache/heavy.lock uv run ../012-chunking/lab.py dev VARIANT...   # semble's benchmark, dev split, file level
    uv run ../012-chunking/lab.py table                                       # markdown tables of every result
Results: 012-chunking/results/{t3,dev}-VARIANT.json. A variant that has a result file is skipped (delete it to rerun).
"""

import argparse
import json
import os
import random
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
sys.path.insert(0, str(HERE.parent / "bench"))
os.environ.setdefault("SEMBLE_CACHE_LOCATION", str(HERE.parent / "_cache" / "semble-t3"))
import bench  # noqa: E402
import semble.chunking.chunking as chunking  # noqa: E402
import semble.index.create as create  # noqa: E402
import t3  # noqa: E402
from chunker import Params, chunk_file  # noqa: E402
from semble import SembleIndex  # noqa: E402
from semble.index.file_walker import walk_files  # noqa: E402
from semble.types import Chunk, ContentType  # noqa: E402

P = Params
# name -> (file filter, chunker). None = semble's own, a number = semble's own with that target size.
VARIANTS = {
    "semble": ("semble", None),
    "semble-wide": ("wide", None),
    "entity-pure": ("wide", P(max=3600, pack=0, header="sym")),  # zvec-grep's design: whole entities, 3600-byte fragments
    "base": ("wide", P()),
    # chunk size
    "max500": ("wide", P(max=500)),
    "max750": ("wide", P(max=750)),
    "max1500": ("wide", P(max=1500)),
    "max2500": ("wide", P(max=2500)),
    # joining of tiny definitions
    "pack0": ("wide", P(pack=0)),
    "pack400": ("wide", P(pack=400)),
    "pack-all": ("wide", P(pack=1000)),
    # header
    "header-none": ("wide", P(header="none")),
    "header-sym": ("wide", P(header="sym")),
    "header-doc": ("wide", P(header="sig", doc=True)),
    # comments, markdown, data files
    "comments150": ("wide", P(comments=150)),
    "comments400": ("wide", P(comments=400)),
    "md-tree": ("wide", P(markdown="tree")),
    "md500": ("wide", P(md_max=500)),
    "md2000": ("wide", P(md_max=2000)),
    "data-tree": ("wide", P(data="tree")),
    # round 2: the best size and header together
    "sym500": ("wide", P(max=500, header="sym")),
    "sym600": ("wide", P(max=600, header="sym")),
    "sym750": ("wide", P(max=750, header="sym")),
    "sym750-pack0": ("wide", P(max=750, pack=0, header="sym")),
    "sym750-pack400": ("wide", P(max=750, pack=400, header="sym")),
    "sym750-doc": ("wide", P(max=750, header="sym", doc=True)),
    "sym750-narrow": ("semble", P(max=750, header="sym")),  # semble's file filter
    # round 3: control (semble's chunker at a smaller size: is the gain only the size?) and the candidate
    "semble500": ("wide", 500),
    "final": ("wide", P(max=750, pack=0, header="sym", md_max=500)),
    "final-pack200": ("wide", P(max=750, pack=200, header="sym", md_max=500)),
}

# The wide filter: every text file of the tree except these.
NOISE = re.compile(r"(^|/)(pnpm-lock\.yaml|package-lock\.json|yarn\.lock|Cargo\.lock|[^/]*\.(svg|ndjson|snap|map|lock)|[^/]*\.min\.(js|css))$")


def wide_files(root, _extensions):
    for path in _walk_all(root):
        rel = str(path.relative_to(root))
        if NOISE.search(rel):
            continue
        try:
            with path.open("rb") as f:
                if b"\0" in f.read(8192):
                    continue
        except OSError:
            continue
        yield path


def _walk_all(root):
    import subprocess

    out = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True, check=True).stdout.decode()
    for rel in sorted(x for x in out.split("\0") if x):
        if (path := root / rel).is_file() and not path.is_symlink():
            yield path


def build(root, filt, params, content):
    def chunker(source, path, language):
        if not isinstance(params, Params):
            chunking._DESIRED_CHUNK_LENGTH_CHARS = params or 750
            return chunking.chunk_source(source, path, language)
        return [
            Chunk(f"{c.header}\n{c.body}" if c.header else c.body, path, c.start_line, c.end_line, language)
            for c in chunk_file(source, language, params)
        ]

    create.chunk_source = chunker
    create.walk_files = wide_files if filt == "wide" else walk_files
    started = time.perf_counter()
    index = SembleIndex.from_path(root, content)
    return index, time.perf_counter() - started


def adapter(index):
    def search(_root, query, k):
        return [{"path": h.chunk.file_path, "start_line": h.chunk.start_line, "end_line": h.chunk.end_line} for h in index.search(query, top_k=k)]

    return search


def run_t3(name):
    filt, params = VARIANTS[name]
    index, seconds = build(t3.FAIR, filt, params, [ContentType.CODE, ContentType.DOCS, ContentType.CONFIG])
    rows, summary = t3.evaluate(adapter(index), t3.FAIR)
    lines = sorted(c.end_line - c.start_line + 1 for c in index.chunks)
    stats = {"files": index.stats.indexed_files, "chunks": len(lines), "chunks_per_file": round(len(lines) / index.stats.indexed_files, 1),
             "lines_p50": lines[len(lines) // 2], "lines_p90": lines[int(len(lines) * 0.9)], "build_s": round(seconds),
             "indexed_mb": round(sum(len(c.content) for c in index.chunks) / 1e6, 1)}
    return {"tool": name, "scope": filt, "params": vars(params) if isinstance(params, Params) else params, "stats": stats, "summary": summary, "queries": rows}


def run_dev(name):
    _, params = VARIANTS[name]
    specs = bench.load_specs()
    dev = json.loads((bench.HERE / "splits.json").read_text())["dev"]
    tasks = [t for t in bench.load_tasks(specs) if t["repo"] in dev]
    per_repo, rows, chunks = {}, [], 0
    for repo in dev:
        root = bench.repo_dir(specs[repo])
        search, scores = None, []
        for t in (t for t in tasks if t["repo"] == repo):
            if search is None:
                index, _ = build(root, "semble", params, [ContentType.CODE])  # the public set uses semble's own file filter
                search, chunks = adapter(index), chunks + len(index.chunks)
            scores.append(bench.score_query(search(root, t["query"], 10), t["targets"]))
            rows.append({"repo": repo, "category": t["category"], "ndcg10": scores[-1][0]})
        per_repo[repo] = bench._mean([s[0] for s in scores])
    cat = {c: round(bench._mean([r["ndcg10"] for r in rows if r["category"] == c]), 4) for c in ("architecture", "semantic", "symbol")}
    return {"tool": name, "ndcg10": round(bench._mean(list(per_repo.values())), 4), **cat, "chunks": chunks, "repos": per_repo}


def paired(a, b, metric, level="span", rounds=4000):
    """Mean difference b - a over the queries, with a 95% paired bootstrap interval."""
    d = [y[level][metric] - x[level][metric] for x, y in zip(a["queries"], b["queries"], strict=True)]
    rng = random.Random(0)
    means = sorted(sum(rng.choices(d, k=len(d))) / len(d) for _ in range(rounds))
    return sum(d) / len(d), means[int(rounds * 0.025)], means[int(rounds * 0.975)]


def table(reference):
    load = lambda kind: {n: json.loads(f.read_text()) for n in VARIANTS if (f := RESULTS / f"{kind}-{n}.json").exists()}  # noqa: E731
    runs, dev = load("t3"), load("dev")
    f = lambda v: f"{v:.3f}".removeprefix("0")  # noqa: E731
    print(f"| variant | file NDCG | span NDCG | span R@5 | span R@10 | S@1 | r100L | cov5 | lines top 5 | chunks/file | lines p50/p90 | Δ span NDCG vs {reference} (95% CI) | Δ r100L (95% CI) | dev NDCG |")
    print("| --- |" + " ---: |" * 13)
    for n, r in runs.items():
        o, s = r["summary"]["overall"], r["stats"]
        ci = lambda m: "{:+.3f} ({:+.3f}, {:+.3f})".format(*paired(runs[reference], r, m)) if n != reference else "-"  # noqa: E731
        print(f"| {n} | {f(o['file']['ndcg10'])} | " + " | ".join(f(o["span"][m]) for m in ("ndcg10", "r5", "r10", "s1", "r100L", "cov5"))
              + f" | {o['lines5']:.0f} | {s['chunks_per_file']} | {s['lines_p50']}/{s['lines_p90']} | {ci('ndcg10')} | {ci('r100L')} | {f(dev[n]['ndcg10']) if n in dev else ''} |")
    classes = [c for c in runs[reference]["summary"] if c != "overall"]
    print("\nPer class, `file NDCG@10 / span NDCG@10 / span r100L / cov5`:\n\n| variant | " + " | ".join(classes) + " |\n| --- |" + " --- |" * len(classes))
    for n, r in runs.items():
        print(f"| {n} | " + " | ".join(f"{f(c['file']['ndcg10'])} / {f(c['span']['ndcg10'])} / {f(c['span']['r100L'])} / {f(c['span']['cov5'])}" for c in (r["summary"][x] for x in classes)) + " |")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cmd", choices=("t3", "dev", "table"))
    p.add_argument("variants", nargs="*")
    p.add_argument("--reference", default="semble-wide")
    args = p.parse_args()
    if args.cmd == "table":
        return table(args.reference)
    RESULTS.mkdir(exist_ok=True)
    for name in args.variants or VARIANTS:
        out = RESULTS / f"{args.cmd}-{name}.json"
        if out.exists():
            continue
        result = (run_t3 if args.cmd == "t3" else run_dev)(name)
        out.write_text(json.dumps(result) + "\n")
        o = result["summary"]["overall"] if args.cmd == "t3" else result
        print(name, {**o["span"], "lines5": o["lines5"], **result["stats"]} if args.cmd == "t3" else o["ndcg10"], flush=True)


if __name__ == "__main__":
    main()
