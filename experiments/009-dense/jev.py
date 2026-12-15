"""Q4c, offline only: Jev as relevance judge on semble's top 20 for the first 150 pool queries (public repo text only).

    TYPESAFE_API_KEY=... uv run ../009-dense/jev.py [--limit N]
Stops at 10M input tokens ($0.42 at $0.042 per million) or 40 minutes.
"""

import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import lab

URL, MAX_TOKENS, MAX_S = "https://api.typesafe.ai/v1/systemone", 10_000_000, 2400
QUESTION = {"is_target": {
    "type": "noul",
    "instructions": "A developer searches a repository with `query`. Is the file this code chunk comes from the one they "
                    "should open first?",
    "criteria": {"true": "The chunk or its file implements or defines what the query asks for.",
                 "false": "The chunk only uses, tests, mentions or is loosely related to what the query asks for."}}}
lock, used, started, lat, model = threading.Lock(), 0, time.time(), [], set()


def ask(query, passage):
    global used
    if used > MAX_TOKENS or time.time() - started > MAX_S:
        raise RuntimeError("budget exhausted")
    path, _, code = passage.partition("\n")
    body = json.dumps({"model": "jev-latest", "state": {"query": query, "file": path, "code_chunk": code[:6000]},
                       "questions": QUESTION}).encode()
    for attempt in range(6):
        t0 = time.perf_counter()
        try:
            req = urllib.request.Request(URL, body, {"Authorization": "Bearer " + os.environ["TYPESAFE_API_KEY"],
                                                     "Content-Type": "application/json", "User-Agent": "rerank-ceiling"})
            with urllib.request.urlopen(req, timeout=60) as r:
                a = json.load(r)
            with lock:
                used += a["usage"]["input_tokens"]
                lat.append((time.perf_counter() - t0) * 1000)
                model.add(a["model"])
            return a["answers"]["is_target"]["noul"]
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 529) or attempt == 5:
                raise RuntimeError(f"HTTP {e.code}: {e.read()[:300]!r}") from None
        except OSError:
            if attempt == 5:
                raise
        time.sleep(2**attempt)


if __name__ == "__main__":
    pools = json.loads((lab.CACHE / "pools.json").read_text())[:int(sys.argv[2]) if sys.argv[1:2] == ["--limit"] else 150]
    with ThreadPoolExecutor(12) as ex:
        jobs = [(p, p["stack"][:20], [ex.submit(ask, p["query"], p["texts"][p["cands"].index(c)]) for c in p["stack"][:20]])
                for p in pools]
        out = [{"repo": p["repo"], "i": p["i"], "cands": cs, "scores": [f.result() for f in fs]} for p, cs, fs in jobs]
    (lab.CACHE / "rerank").mkdir(exist_ok=True)
    (lab.CACHE / "rerank" / "jev.json").write_text(json.dumps(out))
    lat.sort()
    print(f"{model}: {len(lat)} calls, {used} input tokens = ${used * 0.042e-6:.3f}, {time.time() - started:.0f} s wall, "
          f"latency p50 {lat[len(lat) // 2]:.0f} ms p95 {lat[len(lat) * 95 // 100]:.0f} ms")
