"""Scores the stages that `benchmark_queries` (src/search/parity.rs) wrote next to those of recipe.py, with the harness scorer.

From experiments/bench:  mise x -- uv run python ../019-recipe-port/compare.py [OURS_DIR]
"""
from contextlib import contextmanager, ExitStack, redirect_stdout
import fcntl
import hashlib
import io
import math
import os
import re
import stat
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "bench"))
import bench  # noqa: E402
import t3  # noqa: E402

CACHE = HERE.parent / "_cache" / "019"
SPLIT = json.loads((bench.HERE / "splits.json").read_text())
T3DEV = set(json.loads((bench.HERE / "t3-splits.json").read_text())["dev"])
as_hits = lambda rows: [{"path": p, "start_line": a, "end_line": b} for p, a, b, _ in rows]  # noqa: E731


MODES = ("ours", "ours-hidden")


def number(value):
    return type(value) in (int, float) and math.isfinite(value)


def stages(row, reference):
    def hit(item):
        return (isinstance(item, list) and len(item) == 4 and isinstance(item[0], str)
                and type(item[1]) is int and type(item[2]) is int and 0 <= item[1] <= item[2] and number(item[3]))

    return (isinstance(row.get("files"), dict)
            and all(isinstance(features, list) and all(map(number, features)) for features in row["files"].values())
            and isinstance(row.get("terms"), list)
            and all(isinstance(pair, list) and len(pair) == 2 and isinstance(pair[0], str) and number(pair[1])
                    for pair in row["terms"])
            and (reference or number(row.get("gate")))
            and all(isinstance(row.get(key), list) and all(map(hit, row[key])) for key in ("hits", "bm25f")))


def stamp(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode):
        sys.exit(f"Expected a regular export file: {path}")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def load(root, mode, expected, stamps):
    marker = root / "queries.sha256"
    if not marker.is_file() or not marker.stat().st_size:
        sys.exit(f"Missing or empty {marker}. Run benchmark_queries again with a checksummed exporter.")
    stamps.setdefault(marker, stamp(marker))
    digests = {}
    for line in marker.read_text().splitlines():
        digest, _, name = line.partition("  ")
        if name in digests or not re.fullmatch("[0-9a-f]{64}", digest):
            sys.exit(f"Invalid checksum manifest: {marker}")
        digests[name] = digest
    scopes = ("reference", *MODES)
    if set(digests) != {f"{scope}/{name}.json" for scope in scopes for name in expected}:
        sys.exit(f"Incomplete or unexpected repositories in {marker}. Run benchmark_queries again.")
    runs = {}
    for scope in scopes:
        if (root / scope).is_symlink():
            sys.exit(f"Expected a local export directory: {root / scope}")
        selected = {}
        for name, questions in expected.items():
            relative = f"{scope}/{name}.json"
            path = root / relative
            stamps.setdefault(path, stamp(path))
            data = path.read_bytes()
            if hashlib.sha256(data).hexdigest() != digests[relative]:
                sys.exit(f"Stale or incomplete export: {path}. Run benchmark_queries again.")
            value = json.loads(data)
            if scope == "reference" and not isinstance(value, dict):
                sys.exit(f"Missing reference queries in {path}")
            rows = value.get("queries") if scope == "reference" else value
            if (not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows)
                    or [row.get("query") for row in rows] != questions):
                sys.exit(f"Missing or reordered queries in {path}")
            if not all(stages(row, scope == "reference") for row in rows):
                sys.exit(f"Incomplete results in {path}")
            if scope in ("reference", mode):
                selected[name] = rows
        if scope in ("reference", mode):
            runs[scope] = selected
    return runs["reference"], runs[mode]


@contextmanager
def verified(*selections):
    expected = defaultdict(list)
    specs = bench.load_specs()
    inputs = [bench.DATA / "repos.json", t3.QUERIES, bench.HERE / "splits.json", bench.HERE / "t3-splits.json"]
    inputs.extend(bench.DATA / f"annotations/{name}.json" for name in specs)
    stamps = {path: stamp(path) for path in inputs}
    for task in bench.load_tasks(specs):
        expected[task["repo"]].append(task["query"])
    if set(expected) != set(specs) or set(expected) != {*SPLIT["dev"], *SPLIT["test"]}:
        sys.exit("Incomplete benchmark repositories")
    expected["t3code"] = [row["query"] for row in t3.load_queries()]
    if not all(expected.values()):
        sys.exit("Incomplete benchmark query inputs")

    with ExitStack() as stack:
        runs = []
        try:
            for selection in selections:
                path = Path(selection)
                if path.name not in MODES:
                    sys.exit("Select a directory named ours or ours-hidden")
                root = CACHE if selection in MODES else path.parent.resolve(strict=True)
                # benchmark_queries holds the exclusive lock through publication.
                fd = os.open(root, os.O_DIRECTORY)
                stack.callback(os.close, fd)
                fcntl.flock(fd, fcntl.LOCK_SH | fcntl.LOCK_NB)
                runs.append(load(root, path.name, expected, stamps))
            if any(stamp(path) != before for path, before in stamps.items()):
                sys.exit("Export changed during validation. Retry after benchmark_queries finishes.")
            yield runs
            if any(stamp(path) != before for path, before in stamps.items()):
                sys.exit("Export changed during comparison. Retry after benchmark_queries finishes.")
        except (OSError, ValueError) as error:
            sys.exit(f"Cannot verify export: {error}. Retry after benchmark_queries finishes.")


def scores(runs, stage):
    """{(split, metric): value} of both benchmarks."""
    by_repo, rows = defaultdict(list), []
    for t in bench.load_tasks(bench.load_specs()):
        q = runs[t["repo"]][len(by_repo[t["repo"]])]
        assert q["query"] == t["query"]
        by_repo[t["repo"]].append(bench.score_query(as_hits(q[stage]), t["targets"])[0])
    for q, ours in zip(t3.load_queries(), runs["t3code"], strict=True):
        assert q["query"] == ours["query"]
        rows.append({"id": q["id"], "class": q["class"], **t3.score(as_hits(ours[stage]), q["relevant"])})
    out = {}
    for split, repos in (("dev", SPLIT["dev"]), ("test", SPLIT["test"]), ("all", list(by_repo))):
        out[split, "semble"] = sum(sum(by_repo[r]) / len(by_repo[r]) for r in repos) / len(repos)
        some = [r for r in rows if split == "all" or (r["id"] in T3DEV) == (split == "dev")]
        s = t3.summarize(some)["overall"]
        out |= {(split, "t3 file"): s["file"]["ndcg10"], (split, "t3 span"): s["span"]["ndcg10"], (split, "lines top 5"): s["lines5"], (split, "r100L"): s["span"]["r100L"]}
    return out


def agreement(ours, ref):
    """Share of queries with the same first result, and why the others differ."""
    for name, repos in (("semble", [r for r in ref if r != "t3code"]), ("t3code", ["t3code"])):
        n, same, same_file, why = 0, 0, 0, Counter()
        for r in repos:
            for a, b in zip(ours[r], ref[r], strict=True):
                n += 1
                x, y = (a["hits"] or [[None] * 4])[0], (b["hits"] or [[None] * 4])[0]
                same += x[:3] == y[:3]
                same_file += x[0] == y[0]
                if x[:3] != y[:3]:
                    why["other lines of the same file" if x[0] == y[0] else "file not searched" if y[0] not in a["files"] else "other order of the files"] += 1
        print(f"| {name} | {n} | {same / n:.1%} | {same_file / n:.1%} | {dict(why)} |")


def report(ref, ours):
    for stage in ("bm25f", "hits"):
        a, b = scores(ours, stage), scores(ref, stage)
        print(f"\n| {stage} | ours | reference | difference |\n| --- | ---: | ---: | ---: |")
        for k in a:
            print(f"| {' '.join(k)} | {a[k]:.4f} | {b[k]:.4f} | {a[k] - b[k]:+.4f} |")
    print("\n| benchmark | queries | same first chunk | same first file | the others |\n| --- | ---: | ---: | ---: | --- |")
    agreement(ours, ref)


if __name__ == "__main__":
    output = io.StringIO()
    with verified(sys.argv[1] if len(sys.argv) > 1 else "ours") as runs, redirect_stdout(output):
        report(*runs[0])
    print(output.getvalue(), end="")
