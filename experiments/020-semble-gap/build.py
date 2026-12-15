"""Stage 1: pickle the 017 index of all 64 trees, with every definition (not only functions and types), to _cache/020/index."""
import pickle
import sys
import time
from multiprocessing import get_context

import math
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from common import CACHE, DEV, TEST, bench, r17, t3
from r17 import ASKS_TEST, K1, POOL, STOP, SYMBOL, TEST_FILE, TEST_PATH, TEXT_POOL, UNPACK, WORD, embed, stems, unit


class Lab(r17.Index):
    """017's index; `alldefs` keeps (name, kind, line) of every definition per file."""

    def __init__(self, files):
        import syntax as S
        seen, real = [], S.syntax

        def record(text, lang):
            out = real(text, lang)
            seen.append(out[1])
            return out
        S.syntax = record
        super().__init__(files)
        S.syntax = real
        self.alldefs = seen


    def candidates(self, q, files_min=0, spread=0):
        """Everything the ranker sees: files, features, chunk scores."""
        weights = self.query(q)
        score, per_file = self.bm25f(weights)
        hit = np.flatnonzero(score > 0)
        order = hit[np.lexsort((hit, -score[hit]))]
        pool, near = order[:POOL], order[:TEXT_POOL]
        first = {}  # file -> place of its best chunk
        for i, f in enumerate(self.chunk_file[order]):
            first.setdefault(int(f), i)
        best = list(first)  # files by their best chunk
        files = sorted(set(map(int, self.chunk_file[pool])) | set(best[:files_min]))
        if spread:  # at most spread chunks of a file among the 64 texts, then the rest in order
            n, some, rest = Counter(), [], []
            for j in order:
                f = int(self.chunk_file[j])
                (some if n[f] < spread else rest).append(j)
                n[f] += 1
                if len(some) == TEXT_POOL:
                    break
            near = np.array((some + rest)[:TEXT_POOL], int)
        if not files:
            return None
        words = [w for w in WORD.findall(q)]
        content = list(dict.fromkeys(s for w in words if w.lower() not in STOP for s in stems(w) if len(s) > 1))
        if self.typos:
            content = list(dict.fromkeys(c[0] if (c := self.correct(t)) else t for t in content))
        wanted = {w for w in words if re.search(r"[a-z0-9][A-Z]|_|^[A-Z][a-z]+[A-Z]", w.strip("_")) or w.startswith("_")}
        if SYMBOL.match(q.strip()):
            wanted |= {q.strip(), re.split(r"::|\\|->|\.", q.strip())[-1]}
        wanted = {w for w in wanted if len(w) > 1}
        exact = defaultdict(list)  # file -> lines where a wanted name is defined
        for w in wanted:
            for f, line, n in self.by_name.get(w.lower().replace("_", ""), ()):
                if n == w:
                    exact[f].append(line)

        sh, s = defaultdict(float), self.shimmer(q, near)
        for c, v in zip(near, s):
            sh[int(self.chunk_file[c])] = max(sh[int(self.chunk_file[c])], float(v) / (float(s.max()) or 1.0))

        ideal = (K1 + 1) * sum(g for _, g in weights) or 1.0
        cos = unit(self.vec[files].astype(np.float32)) @ embed([q])[0]
        cos = (cos - cos.min()) / max(float(cos.max() - cos.min()), 1e-6)
        F = len(self.paths)
        known = {t for t in content if t in self.post or t in self.path_post}
        didf = lambda t: math.log(1 + (F - self.ddf[t] + 0.5) / (self.ddf[t] + 0.5)) if t in self.ddf else math.log(2 * F + 2) if t in known else 0.0  # noqa: E731
        dtotal = sum(map(didf, content)) or 1.0
        tsum = {t: np.bincount(self.chunk_file[np.frombuffer(self.post[t][0], np.int32)], UNPACK[np.frombuffer(self.post[t][1], np.uint8)], F) for t, _ in weights if t in self.post}
        asks, named = bool(ASKS_TEST.search(q)), {w.lower() for w in words}
        rows = []
        for f, v in zip(files, cos):
            best = 0.0
            for s_, *_ in self.defs[f]:
                g = sum(didf(t) for t in s_ if t in known)
                if g:
                    best = max(best, g / dtotal * g / sum(didf(t) or 0.1 for t in s_))
            dens = float(per_file[f])
            for t, g in weights:
                if t in tsum:
                    u = tsum[t][f] * 1000 / max(self.file_len[f], 1)
                    dens += g * u / (u + 2)
            path = self.paths[f]
            rows.append({
                "bm": float(score[self.first[f]:self.first[f + 1]].max()) / 10, "dens": dens / ideal, "shimmer": sh[f], "file_vec": float(v), "def_name": best,
                "lang": float(bool({self.langs[f], Path(path).suffix[1:].lower()} & named)),
                "is_test": float(not asks and bool(TEST_PATH.search(path.lower()) or TEST_FILE.search(path)))})
        return {"near": near, "weights": weights, "score": score, "order": order, "files": files, "rows": rows, "exact": exact}


def one(a):
    name, root = a
    out = CACHE / "index" / f"{name}.pkl"
    if out.exists():
        return f"cached {name}"
    t0 = time.time()
    pickle.dump(Lab.from_dir(root), out.open("wb"), protocol=5)
    return f"{name} {time.time() - t0:.0f}s"


if __name__ == "__main__":
    sys.modules["build"] = sys.modules["__main__"]  # pickles name the class build.Lab
    Lab.__module__ = "build"
    specs = bench.load_specs()
    jobs = [("t3code", t3.FAIR)] + [(r, bench.repo_dir(specs[r])) for r in DEV + TEST]
    with get_context("fork").Pool(4, maxtasksperchild=1) as p:
        for line in p.imap_unordered(one, jobs):
            print(line, flush=True)
