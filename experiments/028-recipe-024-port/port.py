"""The port of recipe 024 against its reference. From experiments/bench of a checkout with the benchmark. `NG_RECIPE` is for commit 00ed293,
later 024 is the only recipe. Before `memory`: `ng index .` in every searched directory.

    mise x -- uv run python ../028-recipe-024-port/port.py ask OUT       # OUT/reference/*.json: the queries, for the test below
    ln -s OUT experiments/_cache/019; NG_RECIPE=024 cargo test --release -- --ignored benchmark_queries
    mise x -- uv run python ../028-recipe-024-port/port.py golden OUT    # golden.json against the stages of `ng`
    NG_BIN=... NG_RECIPE=024 mise x -- uv run python ../028-recipe-024-port/port.py lists LISTS   # the tuning halves: LISTS are 024's recipe-top10.json
    NG_BIN=... NG_RECIPE=024 mise x -- uv run python ../028-recipe-024-port/port.py memory        # the index against no index, all queries of the two benchmarks
"""
import json
import os
import subprocess
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(Path.cwd())]
import bench  # noqa: E402
import t3  # noqa: E402

SPECS = bench.load_specs()


def golden(out):
    data = json.loads((HERE.parent / "024-one-recipe" / "golden.json").read_text())
    names = data["feature order"][:-1]
    for repo, theirs in data["repos"].items():
        ours = {q["query"]: q for q in json.loads((out / "ours" / f"{repo}.json").read_text())}
        for query, want in theirs.items():
            mine, worst = ours[query], {}
            for path, values in want["files in order"].items():
                for name, a, b in zip(names, mine["files"].get(path) or [9] * len(names), values):
                    worst[name] = max(worst.get(name, 0), abs(a - b))
            off = {n: round(v, 4) for n, v in worst.items() if v > 1e-4}
            same = [f"{p}:{a}-{b}" for p, a, b, _ in mine["hits"]] == [place for place, _ in want["top 10"]]
            why = {k: v for k, v in want["why"].items() if k != "gate"}
            print(f"{repo}: {query!r}: {why}: gate {mine['gate']:.4f} of {want['why']['gate']}, files {len(mine['files'])} of {want['candidate files']}, same top 10: {same}, off by more than 1e-4: {off}")


def ask(out):
    (out / "reference").mkdir(parents=True, exist_ok=True)
    for repo, theirs in json.loads((HERE.parent / "024-one-recipe" / "golden.json").read_text())["repos"].items():
        (out / "reference" / f"{repo}.json").write_text(json.dumps({"root": str(bench.repo_dir(SPECS[repo])), "queries": [{"query": q} for q in theirs]}))


def lists(path):
    reference, search, n, rows = json.loads(Path(path).read_text()), bench._neo_grep(), defaultdict(int), defaultdict(list)
    for t in bench.load_tasks(SPECS):
        key = f"{t['repo']}/{n[t['repo']]}"
        n[t["repo"]] += 1
        if key in reference:
            assert reference[key]["query"] == t["query"]
            hits = search(bench.repo_dir(SPECS[t["repo"]]), t["query"], 10)
            rows[t["repo"]].append((bench.score_query(reference[key]["hits"], t["targets"])[0], bench.score_query(hits, t["targets"])[0], same(reference[key]["hits"], hits)))
    flat = [r for rs in rows.values() for r in rs]
    mean = lambda i: sum(sum(r[i] for r in rs) / len(rs) for rs in rows.values()) / len(rows)  # noqa: E731
    print(f"semble set, {len(rows)} repositories, {len(flat)} queries: reference {mean(0):.4f}, ng {mean(1):.4f}; same top 10: {sum(r[2] for r in flat)}")
    for flags in ([], ["--hidden"]):
        got, want, equal = [], [], 0
        for q in t3.load_queries():
            if hits := (reference.get(f"t3code/{q['id']}") or {}).get("hits"):
                out = subprocess.run([os.environ["NG_BIN"], "search", "--json", "-k", "10", *flags, "--", q["query"]], cwd=t3.FAIR, capture_output=True, text=True, check=True).stdout
                mine = [json.loads(line) for line in out.splitlines()]
                equal += same(hits, mine)
                want.append({"class": q["class"], **t3.score(hits, q["relevant"])})
                got.append({"class": q["class"], **t3.score(mine, q["relevant"])})
        a, b = (t3.summarize(x)["overall"] for x in (want, got))
        print(f"t3code {flags}, {len(got)} queries: reference {a['file']['ndcg10']} / {a['span']['ndcg10']}, ng {b['file']['ndcg10']} / {b['span']['ndcg10']}; same top 10: {equal}")


def same(a, b):
    place = lambda hits: [(h["path"], h["start_line"], h["end_line"]) for h in hits]  # noqa: E731
    return place(a) == place(b)


def memory():
    """Byte for byte: what a query prints from the index, and what it prints without one."""
    asked = [(bench.repo_dir(SPECS[t["repo"]]), t["query"]) for t in bench.load_tasks(SPECS)]
    asked += [(t3.FAIR, q["query"]) for q in t3.load_queries()]

    def one(a):
        root, query = a
        run = lambda **env: subprocess.run([os.environ["NG_BIN"], "search", "--json", "-k", "10", "--", query], cwd=root, capture_output=True, check=True, env={**os.environ, **env})  # noqa: E731
        stored, plain = run(NG_TRACE="1"), run(NG_NO_INDEX="1")
        assert b"read the semantic index" in stored.stderr, (root, query)
        return stored.stdout == plain.stdout

    with ThreadPoolExecutor(3) as pool:
        equal = list(pool.map(one, asked))
    print(f"{sum(equal)} of {len(equal)} queries print the same from the index and without it")


if __name__ == "__main__":
    {"ask": ask, "golden": golden, "lists": lists, "memory": memory}[sys.argv[1]](*map(Path, sys.argv[2:]))
