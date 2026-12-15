"""Recipe 020 = recipe 017 (../017-consolidation/recipe.py) + a wider candidate set + 6 features, 5 of them gated by how much the query says.

    cd experiments/bench; HF_HUB_OFFLINE=1 mise x -- uv run --with snowballstemmer python ../020-semble-gap/recipe.py DIR "query"

Only what differs from 017 is here: `FILES`, `extend` (per file data), `candidates` and the weights in model.json.
"""
import json
import math
import re
import sys
from collections import defaultdict
from functools import cache
from pathlib import Path

import numpy as np

from common import HERE, r17
from r17 import ASKS_TEST, K1, POOL, STOP, SYMBOL, TEST_FILE, TEST_PATH, TEXT_POOL, UNPACK, WORD, embed, stems, unit

FILES = 64  # candidates: files of the POOL best chunks, and the FILES best files by their best chunk
GATE = (15.0, 30.0)  # sum of the idf of the query's words: a gated feature counts in full up to the first, not at all from the second
GATED = ("extra_frac", "depth_frac", "n_lines", "path_vec", "doc75")
FEATURES = (*r17.FEATURES, "ex_func", *GATED)
GENERIC = {"index", "mod", "main", "lib", "init", "__init__", "package", "default"}


def base_name(path):
    """File name without its last extension; the directory if the name says nothing."""
    p = path.split("/")
    base = p[-1].rsplit(".", 1)[0] if "." in p[-1][1:] else p[-1]
    return p[-2] if base.lower() in GENERIC and len(p) > 1 else base


def name_stems(path):
    return tuple(s for w in WORD.findall(base_name(path)) for s in stems(w))


def path_words(path):
    p = Path(path)
    return " ".join(x.lower() for w in WORD.findall(" ".join([*p.parent.parts[-1:], p.stem])) for x in r17.PART.findall(w))


def unexplained(name, query_stems, content):
    """Words of a file name that the query does not have; `websocket.py` is explained by "web socket"."""
    runs = {"".join(query_stems[i:i + n]) for n in (2, 3) for i in range(len(query_stems) - n + 1)} | set(content)
    return set() if "".join(name) in runs else {t for t in name if t not in runs}


class Index(r17.Index):
    def extend(self):
        """The per file data that 017 does not have. All of it is derived from the path, the text length and 017's postings."""
        self.names = [name_stems(p) for p in self.paths]
        self.name_df = defaultdict(int)
        for n in self.names:
            for t in set(n):
                self.name_df[t] += 1
        self.lines = [t.count("\n") + 1 for t in self.texts]
        self.depth = [p.count("/") for p in self.paths]
        self.mean_depth, self.mean_len = sum(self.depth) / len(self.depth), sum(self.file_len) / len(self.file_len) or 1.0
        return self

    def candidates(self, q):
        if not hasattr(self, "names"):
            self.extend()
        weights = self.query(q)
        score, per_file = self.bm25f(weights)
        hit = np.flatnonzero(score > 0)
        order = hit[np.lexsort((hit, -score[hit]))]
        near, of = order[:TEXT_POOL], self.chunk_file[order]
        files = sorted({*map(int, of[:POOL]), *map(int, list(dict.fromkeys(of.tolist()))[:FILES])})
        if not files:
            return None
        words = WORD.findall(q)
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
            f = int(self.chunk_file[c])
            sh[f] = max(sh[f], float(v) / (float(s.max()) or 1.0))
        scaled = lambda x: (x - x.min()) / max(float(x.max() - x.min()), 1e-6)  # noqa: E731
        qv = embed([q])[0]
        cos = scaled(unit(self.vec[files].astype(np.float32)) @ qv)
        path_cos = scaled(embed([path_words(self.paths[f]) for f in files]) @ qv)  # no index data: 2 to 10 table rows per file

        F, ideal = len(self.paths), (K1 + 1) * sum(g for _, g in weights) or 1.0
        known = {t for t in content if t in self.post or t in self.path_post}
        didf = lambda t: math.log(1 + (F - self.ddf[t] + 0.5) / (self.ddf[t] + 0.5)) if t in self.ddf else math.log(2 * F + 2) if t in known else 0.0  # noqa: E731
        nidf = lambda t: math.log(1 + (F - self.name_df[t] + 0.5) / (self.name_df[t] + 0.5))  # noqa: E731
        dtotal = sum(map(didf, content)) or 1.0
        tsum = {t: np.bincount(self.chunk_file[np.frombuffer(self.post[t][0], np.int32)], UNPACK[np.frombuffer(self.post[t][1], np.uint8)], F) for t, _ in weights if t in self.post}
        asks, named = bool(ASKS_TEST.search(q)), {w.lower() for w in words}
        said = [s for w in words for s in stems(w)]
        gate = min(max((GATE[1] - sum(map(self.idf, content))) / (GATE[1] - GATE[0]), 0.0), 1.0)
        rows = []
        for f, v, pv in zip(files, cos, path_cos):
            best = 0.0
            for s_, *_ in self.defs[f]:
                g = sum(didf(t) for t in s_ if t in known)
                if g:
                    best = max(best, g / dtotal * g / sum(didf(t) or 0.1 for t in s_))
            dens, doc, length = float(per_file[f]), 0.0, 0.25 + 0.75 * self.file_len[f] / self.mean_len
            for t, g in weights:
                if t in tsum:
                    u = tsum[t][f] * 1000 / max(self.file_len[f], 1)
                    dens += g * u / (u + 2)
                    u = tsum[t][f] / length
                    doc += g * u / (u + 4)
            path, name = self.paths[f], set(self.names[f])
            rows.append({
                "bm": float(score[self.first[f]:self.first[f + 1]].max()) / 10, "dens": dens / ideal, "shimmer": sh[f], "file_vec": float(v), "def_name": best,
                "lang": float(bool({self.langs[f], Path(path).suffix[1:].lower()} & named)),
                "is_test": float(not asks and bool(TEST_PATH.search(path.lower()) or TEST_FILE.search(path))),
                "ex_func": float(any(kind == "func" and n in wanted for _, kind, _, n in self.defs[f])),
                "extra_frac": gate * sum(map(nidf, unexplained(self.names[f], said, content))) / (sum(map(nidf, name)) or 1.0),
                "depth_frac": gate * self.depth[f] / (self.mean_depth + 1), "n_lines": gate * math.log1p(self.lines[f]) / 8, "path_vec": gate * float(pv), "doc75": gate * doc / ideal})
        return {"weights": weights, "score": score, "order": order, "files": files, "rows": rows, "exact": exact, "gate": gate}

    def rank(self, c, w, k=10):
        val = np.array([[r[f] for f in FEATURES] for r in c["rows"]]) @ np.array([w[f] for f in FEATURES])
        one = {**c, "rows": [dict.fromkeys(r17.FEATURES, 0.0) | {"bm": v} for v in val]}  # 017's order of chunks on our file scores
        return super().rank(one, dict.fromkeys(r17.FEATURES, 0.0) | {"bm": 1.0}, k)

    def search(self, q, k=10, w=None):
        return super().search(q, k, w or model())


@cache
def model():
    return json.loads((HERE / "model.json").read_text())["weights"]


def selfcheck():
    assert name_stems("src/axum/extract/mod.rs") == ("extract",) and name_stems("a/.pnpmfile") == ("pnpmfile",)
    assert unexplained(("retri", "delay"), ["how", "retri"], ["retri"]) == {"delay"}
    assert unexplained(("websocket",), ["web", "socket"], ["web", "socket"]) == set() == unexplained(("web", "socket"), ["websocket"], ["websocket"])
    assert path_words("a/httpClient/retry_delay.ts") == "http client retry delay"


if __name__ == "__main__":
    selfcheck()
    for h in Index.from_dir(sys.argv[1]).search(sys.argv[2]):
        print(f"{h['score']:8.3f}  {h['path']}:{h['start_line']}-{h['end_line']}")
