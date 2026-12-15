"""Why semble and zvec-grep miss on the t3code set. Reads the result files of t3.py and asks each tool for deep ranks.

Usage (from experiments/bench, needs ~3 GB): flock ../_cache/heavy.lock uv run ../010-t3code-eval/failures.py
A miss = no relevant span (any grade) in the top 10. Each miss gets the first cause that applies:
  not-indexed   the tool has no chunk of any target file
  wrong-part    a target file is in the top 10, but with other lines
  outranked     the target is at rank 11-100 of the tool's own ranking
  vocabulary    deeper or absent, and the target shares at most 1/3 of the query's content words
  diluted       deeper or absent, although the target has more than 1/3 of the query's words
"""

import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "bench"))
os.environ.setdefault("SEMBLE_CACHE_LOCATION", str(HERE.parent / "_cache" / "semble-t3"))
import bench  # noqa: E402
import t3  # noqa: E402

TEST = re.compile(r"\.(test|spec)\.|/tests?/|/__tests__/|/testkit/|/fixtures/|^evals/")
GENERATED = re.compile(r"_generated|\.gen\.|/schema/|\.graphql|/translations/|snapshot|\.ndjson$|\.patch$|lock\.yaml$")


def words(text):
    # identifiers also split at case changes, so `sendTurn` counts as having `send` and `turn`
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text) + " " + text
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2 and w not in bench._STOP}


def overlap(query, text):
    q, t = words(query), words(text)
    return sum(any(a[:5] == b[:5] if min(len(a), len(b)) >= 5 else a == b for b in t) for a in q) / max(1, len(q))


def span_text(span):
    lines = (t3.FAIR / span["path"]).read_text(errors="replace").split("\n")
    return "\n".join(lines[span["start_line"] - 1 : span["end_line"]]) + " " + span["path"]


def kind(hit):
    if TEST.search(hit["path"]):
        return "test/eval"
    if GENERATED.search(hit["path"]):
        return "generated/data"
    if hit["path"].endswith(".md"):
        return "docs"
    return "one- or two-line chunk" if hit["end_line"] - hit["start_line"] < 2 else "other code"


def deep_semble(content):
    from semble import SembleIndex
    from semble.types import ContentType

    ix = SembleIndex.from_path(t3.FAIR, [ContentType(c) for c in content])
    by_file = ix._file_mapping
    return by_file, lambda q: [
        {"path": h.chunk.file_path, "start_line": h.chunk.start_line, "end_line": h.chunk.end_line} for h in ix.search(q, top_k=100)
    ]


def deep_zvec():
    search = t3._zvec("full")
    # zg lists no files: a file is indexed when a query limited to it returns something
    import subprocess

    env = {**os.environ, "ZVEC_GREP_HOME": str(t3.EXP / "_data/zg-home"), "ZVEC_GREP_MODE": "server"}
    exe = str(t3.EXP / "_data/zg-install/node_modules/.bin/zg")

    class Files(dict):
        def __contains__(self, path):
            if path not in self.keys():
                out = subprocess.run([exe, "--limit", "1", "-g", "/" + path, "--refresh", "off", "--color", "never", "--", "a the code"],
                                     cwd=t3.ZG_TREE, env=env, capture_output=True, text=True).stdout
                self[path] = out.startswith("#1 ")
            return self[path]

    return Files(), lambda q: search(None, q, 100)


def analyse(name, result, indexed, deep):
    data = json.loads((bench.RESULTS_DIR / result).read_text())
    spans = {q["id"]: q["relevant"] for q in t3.load_queries()}
    causes, examples, blockers, above = defaultdict(Counter), defaultdict(list), Counter(), Counter()
    partial = Counter()
    for r in data["queries"]:
        want = spans[r["id"]]
        if r["span"]["mrr10"] > 0:
            partial[r["class"]] += r["span"]["r10"] < 1
            for h in r["hits"][: round(1 / r["span"]["mrr10"]) - 1]:
                above[kind(h)] += 1
            continue
        ov = max(overlap(r["query"], span_text(s)) for s in want if s["grade"] == 2)
        rank = None
        if not any(s["path"] in indexed for s in want):
            cause = "not-indexed"
        elif r["file"]["mrr10"] > 0:
            cause = "wrong-part"
        else:
            hits = deep(r["query"])
            rank = next((i for i, h in enumerate(hits, 1) if any(h["path"] == s["path"] and t3._overlap(h, s) for s in want)), None)
            cause = "outranked" if rank else "vocabulary" if ov <= 1 / 3 else "diluted"
        causes[r["class"]][cause] += 1
        if cause != "not-indexed":
            blockers.update(kind(h) for h in r["hits"][:5])
        top = r["hits"][0] if r["hits"] else {"path": "(nothing)", "start_line": 0, "end_line": 0}
        examples[cause].append({"id": r["id"], "query": r["query"], "overlap": round(ov, 2), "rank": rank,
                                "want": f"{want[0]['path']}:{want[0]['start_line']}-{want[0]['end_line']}",
                                "got": f"{top['path']}:{top['start_line']}-{top['end_line']}"})
    cols = ["not-indexed", "wrong-part", "outranked", "vocabulary", "diluted"]
    print(f"\n### {name}\n\n| class | misses | " + " | ".join(cols) + " |\n| --- |" + " ---: |" * (len(cols) + 1))
    total = Counter()
    for c in sorted(causes):
        total.update(causes[c])
        print(f"| {c} | {sum(causes[c].values())} | " + " | ".join(str(causes[c][x]) for x in cols) + " |")
    print(f"| all | {sum(total.values())} | " + " | ".join(str(total[x]) for x in cols) + " |")
    share = lambda c: ", ".join(f"{k} {v / c.total():.0%}" for k, v in c.most_common())  # noqa: E731
    print(f"\ntop 5 of the missed queries (target indexed): {share(blockers)}")
    print(f"hits above the first relevant one in the found queries: {share(above)}")
    print(f"found, but some span missing in the top 10: {dict(partial)}")
    return {"causes": causes, "examples": examples}


if __name__ == "__main__":
    out = {"zvec-grep": analyse("zvec-grep", "t3-zvec-grep-fair.json", *deep_zvec())}
    for name, content in (("semble", ("code",)), ("semble-all", ("code", "docs", "config"))):
        out[name] = analyse(name, f"t3-{name}-fair.json", *deep_semble(content))
    (HERE / "failures.json").write_text(json.dumps(out, indent=1) + "\n")
