"""What the models cost on t3code, next to `ng`: results/cost.txt. Run under the shared lock: `cost.py all`. Every model has its own process, so its peak RSS is its own."""
import os
import resource
import subprocess
import sys
import time
from contextlib import nullcontext

import numpy as np
from lab import CACHE, Tree, t3

HOME = CACHE / "models"
CHUNKS = {"edge": 4000, "denserepr": 600, "lateon": 400, "qwen": 100}
FILES = {"edge": "edge/model_int8.onnx", "denserepr": "denserepr/onnx/model.onnx", "lateon": "lateon/model_int8.onnx", "qwen": "qwen/Qwen3-Embedding-0.6B-Q8_0.gguf", "reranker": "qwenrr/code.gguf"}


def cpu():
    return sum(sum(resource.getrusage(w)[:2]) for w in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN))


def of_process(pid):
    """(CPU seconds, peak RSS in MB) of a running server."""
    fields = open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()
    peak = next(line for line in open(f"/proc/{pid}/status") if line.startswith("VmHWM"))
    return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK"), int(peak.split()[1]) / 1024


def model(name):
    from models import Onnx, Qwen
    t = Tree("fair")
    docs = [t.document(c) for c in np.random.default_rng(1).choice(len(t.file), CHUNKS[name], replace=False)]
    count = len(t.file)
    questions = [q["query"] for q in t.queries if q["class"] == "nl-code"]
    del t
    with Qwen() if name == "qwen" else nullcontext(Onnx(name)) as m:
        used = (lambda: of_process(m.process.pid)[0]) if name == "qwen" else cpu
        m.encode(docs[:16])
        start, before = time.time(), used()
        vectors = [v for at in range(0, len(docs), 64) for v in m.encode(docs[at : at + 64])] if name == "qwen" else m.encode(docs)
        wall, spent = time.time() - start, used() - before
        m.encode(questions[:1], query=True)
        laps = []
        for q in questions * 3:
            start, c = time.perf_counter(), used()
            m.encode([q], query=True)
            laps.append((time.perf_counter() - start, used() - c))
        bytes_ = np.mean([v.size for v in vectors])  # one byte per dimension
        peak = of_process(m.process.pid)[1] if name == "qwen" else resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    print(f"| {name} | {(HOME / FILES[name]).stat().st_size / 1e6:.0f} MB | {len(docs) / wall:.0f} | {count / len(docs) * wall / 60:.0f} min / {count / len(docs) * spent / 3600:.1f} h | {count * bytes_ / 1e6:.0f} MB | {np.median(laps, 0)[0] * 1000:.1f} / {np.median(laps, 0)[1] * 1000:.0f} ms | {peak:.0f} MB |", flush=True)


def scan():
    """Of all vectors of t3code for one question, with numpy."""
    from encode import load
    queries, chunks, ends, v = load("edge", "fair")
    starts, laps = ends - np.diff(ends, prepend=0), []
    for q in queries[:5]:
        start = time.time()
        for at in range(0, len(chunks), 8192):
            to = min(at + 8192, len(chunks))
            near = (q / 127) @ v[starts[at] : ends[to - 1]].astype(np.float32).T
            np.maximum.reduceat(near, starts[at:to] - starts[at], axis=1).sum(0)
        laps.append(time.time() - start)
    one = np.random.default_rng(0).standard_normal((len(chunks), 384), np.float32)
    start = time.time()
    for _ in range(20):
        one @ one[0]
    print(f"scan of all chunks with numpy: `edge`, {len(v) / 1e6:.0f} million vectors, {np.median(laps):.2f} s; one vector of 384 numbers per chunk {(time.time() - start) / 20 * 1000:.0f} ms", flush=True)


def reranker():
    from models import Llama
    t = Tree("fair")
    docs, laps = [t.document(c)[:4000] for c in np.random.default_rng(1).choice(len(t.file), 96, replace=False)], []
    with Llama(FILES["reranker"], 8154, "--reranking") as server:
        pid = server.process.pid
        for n in range(4):
            start, before = time.time(), of_process(pid)[0]
            server.ask("POST", "/v1/rerank", {"query": t.queries[n]["query"], "documents": docs[n * 24 : n * 24 + 24]})
            laps.append((time.time() - start, of_process(pid)[0] - before))
        wall, spent = np.median(laps[1:], 0) / 24
        print(f"reranker: {(HOME / FILES['reranker']).stat().st_size / 1e6:.0f} MB, {wall * 1000:.0f} ms wall and {spent * 1000:.0f} ms CPU per chunk, {of_process(pid)[1]:.0f} MB; a pool of 60 takes {wall * 60:.1f} s", flush=True)


TIMED = """import os, subprocess, sys, time
start = time.perf_counter()
process = subprocess.Popen(sys.argv[1:], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
_, status, use = os.wait4(process.pid, 0)
print(time.perf_counter() - start, use.ru_utime + use.ru_stime, use.ru_maxrss / 1024)
sys.exit(status != 0)"""


def timed(cmd, cwd=None, env=None):
    """(wall, CPU, peak RSS in MB) of a process. It is started by a small one: Linux counts the memory of the parent at the start, and this process is large."""
    out = subprocess.run([sys.executable, "-I", "-S", "-c", TIMED, *map(str, cmd)], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout
    return tuple(map(float, out.split()))


def ng():
    exe, root, index = os.environ["NG_BIN"], t3.FAIR, CACHE / "cost-index"
    env, builds = {**os.environ, "NG_INDEX_DIR": str(index)}, []
    for _ in range(3):
        subprocess.run(["rm", "-rf", index], check=True)
        builds.append(timed([exe, "index", root, "--only", "semantic"], env=env))
    size = sum(p.stat().st_size for p in index.rglob("*") if p.is_file())
    subprocess.run([exe, "index", root], env=env, check=True, capture_output=True)  # the list of files is in the index for `ng grep`: a search without it walks the tree
    tree = [q["query"] for q in Tree("fair").queries if q["class"] == "nl-code"]
    laps = [timed([exe, "search", "--json", "-k", "10", "--", q], root, env) for q in tree[:1] * 5 + tree * 10][5:]
    b, q = np.median(builds, 0), np.median(laps, 0)
    print(f"ng: binary {os.path.getsize(exe) / 1e6:.0f} MB; build {b[0]:.2f} s wall, {b[1]:.1f} s CPU, {b[2]:.0f} MB; index {size / 1e6:.0f} MB; query {q[0] * 1000:.1f} ms wall, {q[1] * 1000:.1f} ms CPU, {q[2]:.0f} MB ({len(laps)} runs, a process each)", flush=True)


def every():
    print("| model | size | chunks per second | t3code, wall / CPU | its vectors, a byte per number | a question, wall / CPU | peak RSS |\n|" + " --- |" * 7, flush=True)
    for n in ("ng", *CHUNKS, "reranker", "scan"):
        subprocess.run([sys.executable, __file__, n], check=True)
        if n == "ng":
            print(flush=True)


if __name__ == "__main__":
    what = sys.argv[1]
    {"ng": ng, "all": every, "scan": scan, "reranker": reranker}.get(what, lambda: model(what))()
