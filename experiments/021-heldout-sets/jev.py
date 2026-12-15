"""Second opinion on the labels: Jev (TypeSafe) judges every pooled tool result that overlaps no label.

    uv run python jev.py pool              # top 10 of semble (all content), zvec-grep and ripgrep -> _cache/021/pool.json
    uv run python jev.py judge             # needs TYPESAFE_API_KEY; resumable; stops at $5
    uv run python jev.py sample            # 60 random positives, with their text, for a check by hand
Pool hits come from bench/results/t3-<tool>-<repo>.json. The judge sees the query and the passage, never the existing labels.
"""

import json
import os
import random
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from build import load, words
from repos import REPOS, files, lines, units

HERE = Path(__file__).resolve().parent
CACHE = HERE.parent / "_cache" / "021"
URL, PRICE, BUDGET, THRESHOLD = "https://api.typesafe.ai/v1/systemone", 0.042e-6, 5.0, 0.7
MAX_LINES = 120  # shortcut: a longer passage is judged on its best window, raise it if whole classes must be judged
QUESTION = {"answers": {
    "type": "noul",
    "instructions": "A developer searches the repository `repository` with `query`. Does this passage itself answer the query?",
    "criteria": {"true": "The passage implements, defines, configures or documents exactly what the query asks for, so reading it gives the developer "
                         "the answer or a necessary part of it.",
                 "false": "The passage is on the same topic, only uses, calls, tests or mentions the thing, or answers a different question."}}}
lock, used, started = threading.Lock(), 0, time.time()


def window(repo, query, path, s, e):
    """The whole range if it is short, else the MAX_LINES lines with most different query words (also for hits without lines)."""
    ls, ask = lines(repo, path), words(query)
    s, e = s or 1, min(e or len(ls), len(ls))
    if e - s < MAX_LINES:
        return s, e
    best = max(range(s, e - MAX_LINES + 2, 20), key=lambda i: len(ask & words("\n".join(ls[i - 1:i - 1 + MAX_LINES]))))
    return best, best + MAX_LINES - 1


def definition(repo, path, s, e):
    """The smallest definition that holds most of the range, so a label does not depend on how a tool cuts a file."""
    fit = [u for u in units(repo, path) if min(e, u[4]) - max(s, u[2]) + 1 > 0.6 * (e - s + 1) and u[4] - u[2] < 200] if path.endswith(REPOS[repo]["ext"]) else []
    if not fit:
        return s, e
    u = min(fit, key=lambda u: u[4] - u[2])
    return u[2], u[4]


def pool():
    out = []
    for repo in ("juju", "otp"):  # the sets of 025 have the blind pool instead
        rows = {t: {q["id"]: q["hits"] for q in json.loads((HERE.parent / "bench" / "results" / f"t3-{t}-{repo}.json").read_text())["queries"]}
                for t in ("semble-all", "zvec-grep-short", "ripgrep")}
        known = set(files(repo))
        for q in load(repo):
            taken = [(r["path"], r["start_line"], r["end_line"]) for r in q["relevant"]]
            for tool, hits in rows.items():
                for rank, h in enumerate(hits[q["id"]], 1):
                    path = h["path"]
                    if path not in known:
                        continue
                    s, e = definition(repo, path, *window(repo, q["query"], path, h["start_line"], h["end_line"]))
                    if any(p == path and s <= b and a <= e for p, a, b in taken):
                        continue  # labeled already, or pooled from another tool
                    taken.append((path, s, e))
                    out.append({"repo": repo, "id": q["id"], "query": q["query"], "tool": tool, "rank": rank, "path": path, "start_line": s, "end_line": e})
    CACHE.mkdir(parents=True, exist_ok=True)
    (CACHE / "pool.json").write_text(json.dumps(out, indent=0))
    print(len(out), "unlabeled results")


def ask(c):
    global used
    if used * PRICE > BUDGET:
        raise SystemExit("budget reached")
    code = "\n".join(lines(c["repo"], c["path"])[c["start_line"] - 1:c["end_line"]])[:9000]
    body = json.dumps({"model": "jev-latest", "questions": QUESTION,
                       "state": {"repository": REPOS[c["repo"]]["url"].split("/")[-1], "query": c["query"], "file": c["path"], "passage": code}}).encode()
    for attempt in range(7):
        try:
            req = urllib.request.Request(URL, body, {"Authorization": "Bearer " + os.environ["TYPESAFE_API_KEY"], "Content-Type": "application/json",
                                                     "User-Agent": "label-check"})
            with urllib.request.urlopen(req, timeout=60) as r:
                a = json.load(r)
            with lock:
                used += a["usage"]["input_tokens"]
            return {**c, "noul": a["answers"]["answers"]["noul"], "model": a["model"]}
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 529) or attempt == 6:
                raise RuntimeError(f"HTTP {e.code}: {e.read()[:300]!r}") from None
        except OSError:
            if attempt == 6:
                raise
        time.sleep(2**attempt)


def judge():
    target = CACHE / "judged.jsonl"
    key = lambda c: (c["id"], c["path"], c["start_line"])  # noqa: E731
    done = {key(json.loads(line)) for line in target.read_text().splitlines()} if target.exists() else set()
    todo = [c for c in json.loads((CACHE / "pool.json").read_text()) if key(c) not in done]
    with ThreadPoolExecutor(12) as ex, open(target, "a") as f:
        for r in ex.map(ask, todo):
            f.write(json.dumps(r) + "\n")
    print(f"{len(todo)} calls, {used} input tokens = ${used * PRICE:.3f}, {time.time() - started:.0f} s")


def positives():
    return [r for r in map(json.loads, (CACHE / "judged.jsonl").read_text().splitlines()) if r["noul"] >= THRESHOLD]


def sample():
    for i, r in enumerate(random.Random(21).sample(positives(), 60), 1):
        print(f"\n[{i}] {r['noul']:.2f} {r['id']} {r['query']}\n    {r['tool']}#{r['rank']} {r['path']}:{r['start_line']}-{r['end_line']}")
        text = [t for t in lines(r["repo"], r["path"])[r["start_line"] - 1:r["end_line"]] if t.strip()]
        print("\n".join("      " + t[:125] for t in text[:13]))


if __name__ == "__main__":
    {"pool": pool, "judge": judge, "sample": sample}[sys.argv[1]]()
