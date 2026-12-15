"""The recipe of 017, end to end: files -> index -> ranked chunks. The README is the specification, this file is its reference.

    from recipe import Index; Index.from_dir(path).search("how are retries delayed")
    cd experiments/bench; HF_HUB_OFFLINE=1 mise x -- uv run --with snowballstemmer python ../017-consolidation/recipe.py DIR "query"
"""
import json
import math
import re
import subprocess
import sys
from array import array
from collections import Counter, defaultdict
from functools import cache
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path += [str(HERE.parent / p) for p in ("bench", "012-chunking", "008-lexical")]
from chunker import Params, _lines, _split_long, chunk_file  # noqa: E402  012's chunker, its README is the specification

CHUNKER = Params(max=750, pack=200, header="sym", md_max=500)
WORD = re.compile(r"\w+")
PART = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+|[^\W\d_a-zA-Z]+")
STOP = frozenset("a an and are as at be been by can could do does for from had has have how if in into is it its of on or over should so that the their then there "
                 "these this those to under use used uses using via was were what when where which who why will with within without would".split())
# field: weight, b, average length in parts. The first four are per chunk, the last two per file.
FIELDS = {"name": (6.0, 0.75, 3), "comment": (1.5, 0.5, 23), "code": (1.0, 0.5, 54), "head": (1.0, 0.5, 8), "stem": (2.0, 1.0, 1.6), "dirs": (1.0, 0.0, 1)}
K1, PATH_WEIGHT, PATH_K1, WEAK = 0.45, 0.4, 8.0, 0.0625
POOL, TEXT_POOL, GAP = 128, 64, 3.0
FEATURES = ("bm", "dens", "shimmer", "file_vec", "def_name", "lang", "is_test")
TEST_PATH = re.compile(r"(^|[/_.-])(tests?|testing|specs?)([/_.-]|$)")
TEST_FILE = re.compile(r"[a-z0-9](Tests?|Specs?|TestCase)\.\w+$")
ASKS_TEST = re.compile(r"\b(tests?|testing|specs?|test suite|fixtures?|mocks?)\b", re.I)
SYMBOL = re.compile(r"^(?:[A-Za-z_][A-Za-z0-9_]*(?:(?:::|\\|->|\.)[A-Za-z_][A-Za-z0-9_]*)+|_[A-Za-z0-9_]*|[A-Za-z][A-Za-z0-9]*[A-Z_][A-Za-z0-9_]*|[A-Z][A-Za-z0-9]*)$")
NOISE = re.compile(r"(^|/)(pnpm-lock\.yaml|package-lock\.json|yarn\.lock|Cargo\.lock|[^/]*\.(svg|ndjson|snap|map|lock)|[^/]*\.min\.(js|css))$")

# ------------------------------------------------------------------ words


@cache
def stem(part):
    import snowballstemmer
    stem.snow = getattr(stem, "snow", None) or snowballstemmer.stemmer("english")
    return stem.snow.stemWord(part) if part.isascii() and len(part) >= 4 else part


@cache
def stems(word):
    return tuple(stem(p.lower()) for p in PART.findall(word))


@cache
def terms(word):
    """(terms of any field, the exact term for name and stem fields)"""
    s = stems(word)
    joined = [a + b for a, b in zip(s, s[1:])] + (["".join(s)] if len(s) > 2 else [])
    return s + tuple(joined), ("=" + "".join(s),) if s else ()


def field_terms(text, exact):
    out, n = Counter(), 0
    for w in WORD.findall(text) if isinstance(text, str) else text:
        t, x = terms(w)
        out.update(t)
        n += len(stems(w))
        if exact:
            out.update(x)
    return out, n


def weigh(fields):
    """{term: sum over fields of w * tf / (1 - b + b * len / avg)}"""
    out = defaultdict(float)
    for f, text in fields.items():
        w, b, avg = FIELDS[f]
        tf, n = field_terms(text, f in ("name", "stem"))
        for t, c in tf.items():
            out[t] += c * w / (1 - b + b * n / avg)
    return out


pack = lambda t: min(max(round((math.log2(t) + 4) * 8), 0), 255)  # noqa: E731  one byte per posting
UNPACK = 2.0 ** (np.arange(256) / 8 - 4)

# ------------------------------------------------------------------ models: two static tables, tokenizers in the files


@cache
def blink():
    from semble.index.dense import load_model
    return load_model()[0]


@cache
def shimmer():
    from semble.index.sparse_index import load_sparse_model
    return load_sparse_model()


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-9)


def embed(texts):
    return unit(np.array(blink().encode(texts, max_length=None), np.float32))


def to_int8(v):
    return np.round(v * 127 / np.maximum(np.abs(v).max(-1, keepdims=True), 1e-9)).astype(np.int8)


# ------------------------------------------------------------------ index


def read_dir(root):
    """[(path, language, text)]: files of the git index or of semble's walk; text, at most 1 MB, no lock files."""
    from semble.index.file_walker import walk_files
    from semble.index.files import detect_language, get_extensions
    from semble.types import ContentType
    root = Path(root)
    ls = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True).stdout.decode()
    paths = {str(p.relative_to(root)) for p in walk_files(root, get_extensions(tuple(ContentType)))}
    walked = set(paths)
    paths |= {p for p in ls.split("\0") if p and not NOISE.search(p)}
    out = []
    for p in sorted(paths):
        f = root / p
        if f.is_symlink() or not f.is_file() or f.stat().st_size > 1_000_000:
            continue
        data = f.read_bytes()
        if p not in walked and b"\0" in data[:8192]:
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        if text.strip():
            out.append((p, detect_language(f), text))
    return out


class Index:
    def __init__(self, files):
        from syntax import syntax  # field of every character and definitions, from tree-sitter
        self.typos, self.fixed = True, {}
        self.paths, self.langs, self.texts = [f[0] for f in files], [f[1] for f in files], [f[2] for f in files]
        self.chunks = []  # (file, start line, end line, first char, end char, header)
        self.post = {}  # term -> (chunk ids, weights)
        self.path_post = defaultdict(list)  # term -> [(file, weight)]
        self.first = [0]  # first chunk of each file, and the end
        self.file_len = []  # parts in the file
        self.defs = []  # per file [(stems of the name, kind, line, name)], func and type only
        self.by_name = defaultdict(list)  # name in lower case without _ -> [(file, line, name)]
        self.ddf = Counter()  # stem -> files that define a name with it
        for fi, (path, lang, text) in enumerate(files):
            classes, defs = syntax(text, lang)
            self._add_chunks(fi, text, lang, classes)
            self._add_path(fi, path)
            mine = [(frozenset(stems(n)), kind, line, n) for n, kind, line in defs if kind in ("func", "type")]
            self.defs.append(mine)
            for _, _, line, n in mine:
                self.by_name[n.lower().replace("_", "")].append((fi, line, n))
            self.ddf.update({t for s, *_ in mine for t in s})
        self.chunk_file = np.array([c[0] for c in self.chunks])
        self.n = len(self.chunks)
        vecs = [embed(self.texts[i:i + 256]) for i in range(0, len(files), 256)]
        self.vec = to_int8(np.vstack(vecs))

    @classmethod
    def from_dir(cls, root):
        return cls(read_dir(root))

    def _add_chunks(self, fi, text, lang, classes):
        line = [0] + [m.end() for m in re.finditer("\n", text)]
        try:
            cs = [(c.start_line, c.end_line, c.header) for c in chunk_file(text, lang, CHUNKER)]
        except RecursionError:  # see README, "Chunks"
            rows, size = _lines(text)
            cs = [(a + 1, b + 1, "") for a, b in _split_long(0, len(rows) - 1, size, CHUNKER.max) if any(x.strip() for x in rows[a:b + 1])]
        words = [(m.start(), m.group()) for m in WORD.finditer(text)]
        begin, total, k = [line[s - 1] for s, _, _ in cs], 0, 0
        for i, (s, e, head) in enumerate(cs):
            end = begin[i + 1] if i + 1 < len(cs) else len(text)
            fields = {"name": [], "comment": [], "code": [], "head": head}
            while k < len(words) and words[k][0] < end:  # text before the first chunk goes to the first chunk
                fields[("code", "name", "comment")[classes[words[k][0]]]].append(words[k][1])
                k += 1
            total += sum(len(stems(w)) for f in ("name", "comment", "code") for w in fields[f])
            for t, w in weigh(fields).items():
                ids, ws = self.post.setdefault(t, (array("i"), array("B")))
                ids.append(len(self.chunks))
                ws.append(pack(w))
            self.chunks.append((fi, s, e, begin[i], end, head))
        self.first.append(len(self.chunks))
        self.file_len.append(total)

    def _add_path(self, fi, path):
        p = Path(path)
        for t, w in weigh({"stem": p.stem, "dirs": " ".join(p.parent.parts[-3:])}).items():
            self.path_post[t].append((fi, w))

    # -------------------------------------------------------------- query

    def idf(self, t):
        """df = chunks that have the term in the text, or a file with it in the path."""
        ids = np.frombuffer(self.post[t][0], np.int32) if t in self.post else np.zeros(0, np.int32)
        df = len(ids)
        files = [f for f, _ in self.path_post.get(t, ())]
        if files:
            df += sum(self.first[f + 1] - self.first[f] for f in files) - int(np.isin(self.chunk_file[ids], files).sum())
        return math.log(1 + (self.n - df + 0.5) / (df + 0.5)) if df else 0.0

    def correct(self, part):
        """(closest term of the index, similarity) for a word that no file has; None if it is known or nothing is near."""
        if part in self.post or part in self.path_post or len(part) < 4 or not part.isalpha():
            return None
        if part not in self.fixed:
            lim, best = 1 if len(part) < 8 else 2, None
            for t in (*self.post, *self.path_post):
                if t[0] == part[0] and abs(len(t) - len(part)) <= lim and (d := edits(part, t, lim)) <= lim:
                    key = (d, -len(self.post.get(t, ((),))[0]), t)
                    best = min(best or key, key)
            self.fixed[part] = best and (best[2], 1 - best[0] / len(part))
        return self.fixed[part]

    def query(self, q):
        """[(term, weight = sqrt(x) * idf)], terms in order of first appearance"""
        words = [(m.group(), m.start(), m.end()) for m in WORD.finditer(q)]
        some = any(w.lower() not in STOP for w, *_ in words)
        x = {}
        for w, *_ in words:
            if not (some and w.lower() in STOP):
                t, e = terms(w)
                for a in t:
                    x[a] = x.get(a, 0) + 1
                for a in e:
                    x[a] = x.get(a, 0) + WEAK
                for a in stems(w):
                    if self.typos and (c := self.correct(a)):
                        x[c[0]] = max(x.get(c[0], 0), c[1])
        for (a, _, e), (b, s, _) in zip(words, words[1:]):
            if s - e <= 1 and stems(a) and stems(b):
                t = stems(a)[-1] + stems(b)[0]
                x[t] = x.get(t, 0) + WEAK
        return [(t, math.sqrt(v) * self.idf(t)) for t, v in x.items()]

    def bm25f(self, weights):
        score, per_file = np.zeros(self.n, np.float32), np.zeros(len(self.paths), np.float32)
        for t, g in weights:
            if t in self.post and g:
                ids, ws = self.post[t]
                T = UNPACK[np.frombuffer(ws, np.uint8)]
                score[np.frombuffer(ids, np.int32)] += g * (K1 + 1) * T / (T + K1)
            for f, p in self.path_post.get(t, ()):
                per_file[f] += g * PATH_WEIGHT * (PATH_K1 + 1) * p / (p + PATH_K1)
        return score + per_file[self.chunk_file], per_file

    def text(self, c):
        _, _, _, a, b, _ = self.chunks[c]
        return self.texts[self.chunks[c][0]][a:b]

    def candidates(self, q):
        """Everything the ranker sees: files, features, chunk scores."""
        weights = self.query(q)
        score, per_file = self.bm25f(weights)
        hit = np.flatnonzero(score > 0)
        order = hit[np.lexsort((hit, -score[hit]))]
        pool, near = order[:POOL], order[:TEXT_POOL]
        files = sorted(set(map(int, self.chunk_file[pool])))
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
        return {"weights": weights, "score": score, "order": order, "files": files, "rows": rows, "exact": exact}

    def shimmer(self, q, ids):
        """semble's sparse score of the chunks, from their text: header, text, 3 x file stem, last 3 directories."""
        m, texts = shimmer(), []
        for c in ids:
            p, head = Path(self.paths[self.chunks[c][0]]), self.chunks[c][5]
            texts.append(f"{head}\n{self.text(c)}".strip() + f" {p.stem} {p.stem} {p.stem} {' '.join(p.parent.parts[-3:])}")
        return np.asarray((m.encode_document(texts, max_length=None) @ m.encode_query(q, max_length=None).reshape(1, -1).T).todense()).ravel()

    def rank(self, c, w, k=10):
        """[(value, chunk id)]: the n-th chunk of a file (n from 0) pays GAP * n."""
        val = np.array([[r[f] for f in FEATURES] for r in c["rows"]]) @ np.array([w[f] for f in FEATURES])
        out = []
        for i in np.argsort(-val, kind="stable")[:k]:
            f = c["files"][i]
            a, b = self.first[f], self.first[f + 1]
            s = c["score"][a:b] / float(c["score"][a:b].max())
            for j in c["exact"].get(f, ()):
                for x in range(a, b):
                    if self.chunks[x][1] <= j <= self.chunks[x][2]:
                        s[x - a] = 1 + min(s[x - a], 1.0)
            for n, x in enumerate(np.argsort(-s, kind="stable")[:k]):
                if s[x] > 0:
                    out.append((float(val[i]) - GAP * n, a + int(x)))
        out.sort(key=lambda r: -r[0])  # stable: better file first, then better chunk
        return out[:k]

    def search(self, q, k=10, w=None):
        c = self.candidates(q)
        return [] if c is None else [{"path": self.paths[self.chunks[x][0]], "start_line": self.chunks[x][1], "end_line": self.chunks[x][2], "score": round(v, 6)}
                                     for v, x in self.rank(c, w or model(), k)]


def edits(a, b, lim):
    """Edit distance with transpositions of neighbours, lim + 1 when larger."""
    pp, p = None, list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        c = [i]
        for j, y in enumerate(b, 1):
            d = min(p[j] + 1, c[-1] + 1, p[j - 1] + (x != y))
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                d = min(d, pp[j - 2] + 1)
            c.append(d)
        if min(c) > lim:
            return lim + 1
        pp, p = p, c
    return min(p[-1], lim + 1)


@cache
def model():
    return json.loads((HERE / "model.json").read_text())["weights"]


def selfcheck():
    assert terms("getHTTPResponse") == (("get", "http", "respons", "gethttp", "httprespons", "gethttprespons"), ("=gethttprespons",))
    assert terms("retry_delay") == terms("retryDelays") and stems("RetryDelays") == ("retri", "delay")
    assert pack(1.0) == 32 and UNPACK[32] == 1.0
    assert (edits("retry", "rerty", 1), edits("retry", "retries", 1), edits("abc", "abc", 1)) == (1, 2, 0)
    assert SYMBOL.match("Foo::bar") and SYMBOL.match("get_user") and not SYMBOL.match("session") and not SYMBOL.match("get user")


if __name__ == "__main__":
    selfcheck()
    for h in Index.from_dir(sys.argv[1]).search(sys.argv[2]):
        print(f"{h['score']:8.3f}  {h['path']}:{h['start_line']}-{h['end_line']}")
