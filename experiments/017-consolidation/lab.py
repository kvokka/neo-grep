"""Stage 2: BM25F of 008 on any cut and any set of files, one feature row per candidate file, one per chunk, both metrics.

A view = (corpus, chunker, scope). `table(view)` returns per query the candidate files, their features and their chunks.
"""
import hashlib
import importlib.util
import json
import math
import os
import pickle
import re
import sys
from collections import defaultdict
from functools import lru_cache
from multiprocessing import get_context
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import numpy as np  # noqa: E402
np.seterr(divide="ignore")  # a field without a word, only with b = 1
import scipy.sparse as sp  # noqa: E402

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
sys.path.insert(0, str(EXP / "bench"))
import bench  # noqa: E402
import t3  # noqa: E402

_s = importlib.util.spec_from_file_location("lab008", EXP / "008-lexical" / "lab.py")
L8 = importlib.util.module_from_spec(_s)
_s.loader.exec_module(L8)
CACHE = EXP / "_cache" / "017"
VERSION = "v5"  # of the cached feature tables: raise it when featurize changes
SPLITS = json.loads((EXP / "bench" / "splits.json").read_text())
DEV, TEST = SPLITS["dev"], SPLITS["test"]
TOKEN, STOP, terms, parts, stem = L8.TOKEN, L8.STOP, L8.terms, L8.parts, L8.stem
SCOPES = {"code": ("code",), "semble-all": ("code", "docs", "config"), "all": ("code", "docs", "config", "data")}
t3dev = lambda qid: int(hashlib.sha256(qid.encode()).hexdigest(), 16) % 2 == 0  # noqa: E731  008's halves

# 008's recipe, flat
BM = {"w": {"name": 6.0, "comment": 1.5, "code": 1.0, "stem": 2.0, "dirs": 1.0, "head": 0.0}, "b": {"name": 0.75, "comment": 0.5, "code": 0.5, "stem": 1.0, "dirs": 0.0, "head": 0.5},
      "avg": {"name": 3, "comment": 23, "code": 54, "stem": 1.6, "dirs": 1, "head": 8}, "k1": 0.45, "path_w": 0.4, "path_k1": 8.0, "q_weak": 0.0625}
TEST_WORDS = re.compile(r"\b(tests?|testing|specs?|unit tests?|test suite|fixtures?|mocks?)\b", re.I)
DOC_WORDS = re.compile(r"\b(examples?|docs?|documentation|tutorial|sample|demo)\b", re.I)
GENERIC = {"index", "mod", "main", "lib", "init", "__init__", "package", "default"}


@lru_cache(None)
def stems(word):
    return tuple(stem(p, "porter") for p in parts(word))


class Corpus:
    def __init__(self, name):
        d = pickle.load((CACHE / f"{name}.pkl").open("rb"))
        self.__dict__.update(d)
        self.vid = {t: i for i, t in enumerate(self.vocab)}


class View:
    """Postings of one cut over one set of files."""

    def __init__(self, c, chunker="semble", scope="code", names="own", prose=False):
        self.c, self.chunker, self.scope, self.names = c, chunker, scope, names
        keep = np.array([f[2] in SCOPES[scope] for f in c.files])
        cut = c.cuts[chunker]
        self.sel = np.flatnonzero(keep[cut["file"]])  # chunk ids of the cut that are in scope
        self.file, self.start, self.end, pos = (cut[k][self.sel] for k in ("file", "start", "end", "pos"))
        self.n, self.nf = len(self.sel), int(keep.sum())
        self.keep = keep
        self.back = np.full(len(cut["file"]), -1)
        self.back[self.sel] = np.arange(self.n)
        key = (self.file.astype(np.int64) << 32) + pos
        tf = np.repeat(np.arange(len(c.files)), np.diff(c.fstart))
        use = keep[tf]
        tk = (tf[use].astype(np.int64) << 32) + c.pos[use]
        row = np.searchsorted(key, tk, "right") - 1
        late = (row < 0) | (self.file[np.maximum(row, 0)] != tf[use])  # text before the first chunk of a file
        row[late] += 1
        cls = np.array([2, 0, 2, 1, 2], np.uint8)[c.cls[use]]  # name, comment, code
        if prose:  # running text of documents counts as comment
            cls[(cls == 2) & np.array([f[2] == "docs" for f in c.files])[tf[use]]] = 1
        tok = c.tok[use]
        vocab = dict(c.vid)
        add = lambda text: [vocab.setdefault(t, len(vocab)) for t in TOKEN.findall(text)]  # noqa: E731
        self.paths = [f[0] for f in c.files]
        stem_ = [add(Path(p).stem) for p in self.paths]
        dirs = [add(" ".join(Path(p).parent.parts[-3:])) for p in self.paths]
        heads = [add(h) for h in cut["heads"]]
        self.q = [[(m.group(), m.start(), m.end()) for m in TOKEN.finditer(t["query"])] for t in c.tasks]
        self.vocab = list(vocab)
        V = len(vocab)
        self.x = {f: self._csr(row[cls == i], tok[cls == i], self.n, V) for i, f in enumerate(("name", "comment", "code"))}
        self.px = {"stem": self._lists(stem_, V), "dirs": self._lists(dirs, V)}
        self.x["head"] = self._lists([heads[cut["head"][i]] for i in self.sel], V) if any(heads) else None
        # the terms that the queries can ask for
        self.qt = [self.query(q) for q in self.q]
        self.tv = {w: i for i, w in enumerate(sorted({w for q in self.qt for w in q} | {w for q in self.qt for w in self.content(q)}))}
        r, k, rx, kx = [], [], [], []
        npart = np.zeros(V, np.float32)
        for i, t in enumerate(self.vocab):
            for kind, w in terms(t, "porter"):
                npart[i] += kind == "p"
                if (j := self.tv.get(w)) is not None:
                    (rx if kind == "x" else r).append(i), (kx if kind == "x" else k).append(j)
        self.npart = npart
        self.map = sp.csr_matrix((np.ones(len(r), np.float32), (r, k)), (V, len(self.tv)))
        self.mapx = sp.csr_matrix((np.ones(len(rx), np.float32), (rx, kx)), (V, len(self.tv)))
        self._defs()

    @staticmethod
    def _csr(r, c, n, m):
        x = sp.csr_matrix((np.ones(len(r), np.float32), (r, c)), (n, m))
        x.sum_duplicates()
        return x

    def _lists(self, ls, m):
        return self._csr(np.repeat(np.arange(len(ls)), [len(x) for x in ls]), np.array([t for x in ls for t in x], int), len(ls), m)

    # ---------------------------------------------------------------- query

    def query(self, q, weak=0.0625):
        out = {}
        stop = any(w.lower() not in STOP for w, _, _ in q)
        for w, _, _ in q:
            if stop and w.lower() in STOP:
                continue
            for kind, t in terms(w, "porter"):
                out[t] = out.get(t, 0) + (weak if kind == "x" else 1)
        for (a, _, e), (b, s, _) in zip(q, q[1:]):
            if s - e <= 1 and parts(a) and parts(b):
                t = stems(a)[-1] + stems(b)[0]
                out[t] = out.get(t, 0) + weak
        return out

    def content(self, q):  # only here to keep the column set closed under the features
        return ()

    # ---------------------------------------------------------------- BM25F

    def bm25f(self, o=BM):
        T = None
        for f, w in o["w"].items():
            x = self.x.get(f)
            if x is None or not w:
                continue
            ln = x @ self.npart
            m = x @ (self.map + self.mapx if f == "name" else self.map)
            m = sp.diags((w / (1 - o["b"][f] + o["b"][f] * ln / o["avg"][f])).astype(np.float32)) @ m
            T = m if T is None else T + m
        T = T.tocsr()
        T.sum_duplicates()
        T.data = 2 ** (np.clip(np.round((np.log2(T.data) + 4) * 8), 0, 255) / 8 - 4).astype(np.float32)
        P = None
        for f, x in self.px.items():
            ln = x @ self.npart
            m = x @ (self.map + self.mapx if f == "stem" else self.map)
            m = sp.diags((o["w"][f] / (1 - o["b"][f] + o["b"][f] * ln / o["avg"][f])).astype(np.float32)) @ m
            P = m if P is None else P + m
        P = P.tocsr()
        P.data = 9 * P.data / (P.data + o["path_k1"]) if o["path_k1"] == 8 else (o["path_k1"] + 1) * P.data / (P.data + o["path_k1"])
        PC = P[self.file]
        df = np.asarray(((T != 0) + (PC != 0)).sum(0)).ravel()
        self.df = df
        self.idf = np.where(df > 0, np.log(1 + (self.n - df + 0.5) / (df + 0.5)), 0)
        self.T = T
        S = T.copy()
        S.data = (o["k1"] + 1) * S.data / (S.data + o["k1"])
        self.S, self.P = S.tocsc(), P.tocsc()
        out = np.zeros((len(self.q), self.n), np.float32)
        self.touched = np.zeros(len(self.q))
        for qi, qt in enumerate(self.qt):
            for w, x in qt.items():
                t = self.tv[w]
                g = math.sqrt(x) * self.idf[t]
                if not g:
                    continue
                a, b = self.S.indptr[t], self.S.indptr[t + 1]
                out[qi][self.S.indices[a:b]] += g * self.S.data[a:b]
                self.touched[qi] += b - a
                a, b = self.P.indptr[t], self.P.indptr[t + 1]
                if b > a:
                    pf = np.zeros(len(self.paths), np.float32)
                    pf[self.P.indices[a:b]] = self.P.data[a:b]
                    out[qi] += o["path_w"] * g * pf[self.file]
        return out

    # ---------------------------------------------------------------- definitions and names

    def _defs(self):
        c, self.by_name, self.ddf, self.fdef = self.c, defaultdict(list), defaultdict(int), defaultdict(list)
        self.name = {}
        for f in np.flatnonzero(self.keep):
            p = self.paths[f].split("/")
            base = p[-1].rsplit(".", 1)[0] if "." in p[-1][1:] else p[-1]
            if base.lower() in GENERIC and len(p) > 1:
                base = p[-2]
            self.name[f] = {s for w in TOKEN.findall(base) for s in stems(w)}
            mine = set()
            for n, kind, line in (c.own if self.names == "own" else c.old)[f]:
                self.by_name[n.lower().replace("_", "")].append((f, n, kind, line))
                if kind in ("func", "type"):
                    ws = frozenset(stems(n))
                    self.fdef[f].append((ws, line))
                    mine |= ws
            for w in mine:
                self.ddf[w] += 1


def symbol_query(q):
    from semble.ranking.boosting import is_symbol_query
    return is_symbol_query(q)


def wanted(q):
    out = {w for w in TOKEN.findall(q) if re.search(r"[a-z0-9][A-Z]|_|^[A-Z][a-z]+[A-Z]", w.strip("_")) or w.startswith("_")}
    if symbol_query(q):
        out |= {q.strip(), re.split(r"::|\\|->|\.", q.strip())[-1]}
    return {w for w in out if len(w) > 1}


def literals(q):
    """Strings that a trigram index can look up as they stand: wanted names, quoted text, and words with - . / : inside."""
    out = {w for w in wanted(q) if " " not in w} | set(re.findall(r'"([^"]{5,})"', q))
    return out | {w for w in (re.sub(r"^\W+|\W+$", "", x) for x in q.split()) if len(w) >= 5 and re.search(r"\w[-./:]+\w", w)}


def longest_run(a, b):
    """Length of the longest run of words of `a` that stands in `b`."""
    best, prev = 0, {}
    at = defaultdict(list)
    for i, w in enumerate(a):
        at[w].append(i)
    for w in b:
        cur = {i: prev.get(i - 1, 0) + 1 for i in at.get(w, ())}
        best, prev = max(best, max(cur.values(), default=0)), cur
    return best


def priors(path, q):
    from semble.ranking import penalties as P
    test = bool(P._TEST_FILE_RE.search(path) or P._TEST_DIR_RE.search(path) or re.search(r"(^|[/_.])(test|tests|testing|spec)s?([_./]|$)", path.lower()))
    return {"is_test": float(test and not TEST_WORDS.search(q)), "is_reexport": float(path.rsplit("/", 1)[-1] in P._REEXPORT_FILENAMES),
            "is_example": float(bool(P._EXAMPLES_DIR_RE.search(path)) and not DOC_WORDS.search(q)), "is_compat": float(bool(re.search(r"(^|/)(_?compat|legacy|deprecated|vendor|third_party|v[0-9]+-compat)(/|$)", path))),
            "is_dts": float(path.endswith(".d.ts")), "is_gen": float(bool(re.search(r"generated|\.pb\.|\.min\.|_gen\.|\.g\.|locales?/", path)))}


def scaled(v):
    lo = v.min() if len(v) else 0
    return (v - lo) / max(v.max() - lo, 1e-6) if len(v) else v


@lru_cache(None)
def token_table():
    """blink's token table, rows of length 1, and its tokenizer."""
    from semble.index.dense import load_model
    m, _ = load_model()
    e = np.asarray(m.embedding, np.float32)
    return m.tokenizer, e / np.maximum(np.linalg.norm(e, axis=1, keepdims=True), 1e-9)


class MaxSim:
    """009's late interaction: sum over query tokens of idf * best cosine in the chunk, as a share of the sum of idf."""

    def __init__(self, v):
        ids, off = v.c.blink
        if v.chunker != "semble":  # the cache has the tokens of semble's chunks only
            c, cut, tok = v.c, v.c.cuts[v.chunker], token_table()[0]
            f, pos = cut["file"], cut["pos"]
            end = np.where(np.append(f[1:] == f[:-1], False), np.append(pos[1:], 0), 10**9)
            txt = [c.files[a][3][b:e] for a, b, e in zip(f, pos, end)]
            got = [np.unique(np.array(x.ids, np.uint32)).astype(np.uint16) for i in range(0, len(txt), 4096) for x in tok.encode_batch_fast(txt[i:i + 4096], add_special_tokens=False)]
            ids, off = np.concatenate(got), np.concatenate([[0], np.cumsum([len(x) for x in got])])
        self.ids, self.lo, self.hi = ids, off[v.sel], off[v.sel + 1]
        df = np.bincount(np.concatenate([ids[a:b] for a, b in zip(self.lo, self.hi)]), minlength=len(token_table()[1]))
        self.idf = np.log(1 + (v.n - df + 0.5) / (df + 0.5)).astype(np.float32)

    def query(self, q):
        tok, e = token_table()
        qt = np.unique(tok.encode(q, add_special_tokens=False).ids).astype(np.int64)
        self.w = self.idf[qt] / max(self.idf[qt].sum(), 1e-9)
        self.sim = e[qt] @ e.T

    def score(self, js):
        return np.array([float(self.w @ self.sim[:, self.ids[self.lo[j]:self.hi[j]]].max(1)) if self.hi[j] > self.lo[j] else 0.0 for j in js], np.float32)


def shimmer_scores(v):
    """semble's sparse score of every chunk for every query: text, header and path, as semble feeds it. No corpus statistics."""
    from semble.index.sparse import enrich_for_sparse
    from semble.index.sparse_index import load_sparse_model
    from semble.types import Chunk
    c, cut, m = v.c, v.c.cuts[v.chunker], load_sparse_model()
    f, pos = cut["file"], cut["pos"]
    end = np.where(np.append(f[1:] == f[:-1], False), np.append(pos[1:], 0), 10**9)
    qs = sp.vstack([m.encode_query(t["query"], max_length=None).reshape(1, -1) for t in c.tasks]).T.tocsc()
    out = np.zeros((len(c.tasks), v.n), np.float32)
    for i in range(0, v.n, 8192):
        ids = v.sel[i:i + 8192]
        txt = [enrich_for_sparse(Chunk(content=f"{cut['heads'][cut['head'][j]]}\n{c.files[f[j]][3][pos[j]:end[j]]}".strip(), file_path=v.paths[f[j]], start_line=1, end_line=1)) for j in ids]
        out[:, i:i + 8192] = np.asarray((m.encode_document(txt, max_length=None) @ qs).todense()).T
    return out


def featurize(v, o=BM, depth=500, extra=()):
    """Per query: files (candidates), X (features), chunks of each candidate with their own features.
    Files come from the top `depth` chunks of BM25F, the top 128 of semble's two lists, and the definitions of wanted names."""
    c, out = v.c, []
    ms = MaxSim(v) if "ms" in extra else None
    SH = shimmer_scores(v) if "shim" in extra else None
    S = v.bm25f(o)
    by_file = defaultdict(list)
    for j, f in enumerate(v.file):
        by_file[f].append(j)
    by_sorted = by_file = {f: np.array(x) for f, x in by_file.items()}
    texts = {f: c.files[f][3] for f in np.flatnonzero(v.keep)}
    cpos = c.cuts[v.chunker]["pos"][v.sel]
    span_len = np.append(np.where(v.file[1:] == v.file[:-1], cpos[1:] - cpos[:-1], 4000), 4000)
    T, Sr, Pr = v.T.tocsr(), v.S.tocsr(), v.P.tocsr()
    G = sp.csr_matrix((np.ones(v.n, np.float32), (v.file, np.arange(v.n))), (len(v.paths), v.n))
    FT = (G @ T).tocsr()  # the file as one document, fields weighted as in the chunks
    flen = G @ sum(v.x[f] @ v.npart for f in ("name", "comment", "code"))
    for qi, task in enumerate(c.tasks):
        q, s = task["query"], S[qi]
        hit = np.flatnonzero(s > 0)
        order = hit[np.lexsort((hit, -s[hit]))]
        rank = {int(j): i + 1 for i, j in enumerate(order[:500])}
        top, smax = order[:depth], float(s[order[0]]) if len(order) else 1.0
        want = wanted(q)
        lits, qwords = [], [w.lower() for w in TOKEN.findall(q)]
        for w in literals(q):
            hit_files = {f for f, x in texts.items() if w in x or w in v.paths[f]}
            if hit_files:
                lits.append((w, math.log((v.nf + 1) / (len(hit_files) + 0.5)) / math.log(v.nf + 1), hit_files))
        qw = [(v.tv[w], math.sqrt(x) * v.idf[v.tv[w]]) for w, x in v.qt[qi].items()]
        ideal = sum(g for _, g in qw) * (o["k1"] + 1) or 1.0  # what a chunk with every query term would get, path aside
        qc, qg = [t for t, _ in qw], np.array([g for _, g in qw], np.float32)
        exact = defaultdict(list)  # file -> definitions of a wanted name
        for w in want:
            for f, n, kind, line in v.by_name.get(w.lower().replace("_", ""), ()):
                exact[f].append((kind, line, n == w))
        ts = list(dict.fromkeys(p for w, _, _ in v.q[qi] if w.lower() not in STOP for p in stems(w) if len(p) > 1))
        idf = np.array([v.idf[v.tv[t]] if t in v.tv else 0.0 for t in ts])
        col = [v.tv.get(t, 0) for t in ts]
        N = v.nf
        known = {t: i > 0 for t, i in zip(ts, idf)}
        didf = lambda t: math.log(1 + (N - v.ddf[t] + 0.5) / (v.ddf[t] + 0.5)) if t in v.ddf else (math.log(2 * N + 2) if known.get(t) else 0.0)  # noqa: B023, E731
        dtotal = sum(map(didf, ts)) or 1.0
        pools = {"bm": set(map(int, v.file[top])), "def": set(exact)}
        sh = [(int(v.back[j]), float(x)) for j, x in zip(*c.shimmer["all" if v.scope == "all" else v.scope][qi])] if v.chunker == "semble" else []
        if SH is not None:
            w_ = np.argsort(-SH[qi], kind="stable")[:500]
            sh = [(int(j), float(SH[qi][j])) for j in w_ if SH[qi][j] > 0]
            in_pool = {n: max((float(SH[qi][j]) for j in order[:n]), default=1.0) or 1.0 for n in (32, 64, 128)}
        de = [(int(v.back[j]), float(x)) for j, x in zip(*c.dense["all" if v.scope == "all" else v.scope][qi])] if v.chunker == "semble" else []
        pools["sh"], pools["de"] = {int(v.file[j]) for j, _ in sh[:128]}, {int(v.file[j]) for j, _ in de[:128]}
        if ms:
            ms.query(q)
        pools["lit"] = set().union(*(h for _, _, h in lits if len(h) <= 50))
        files = sorted(set().union(*pools.values()))
        shr, der = {j: i + 1 for i, (j, _) in enumerate(sh)}, {j: i + 1 for i, (j, _) in enumerate(de)}
        shs, shm = dict(sh), sh[0][1] if sh else 1.0
        rows, chunks = [], []
        for f in files:
            js = by_file.get(f, np.zeros(0, int))
            sc = s[js]
            o_ = np.lexsort((js, -sc))
            js, sc = js[o_], sc[o_]
            got = np.asarray((T[js][:, col] > 0).todense()) if len(col) and len(js) else np.zeros((len(js), len(ts)), bool)
            cov = got @ idf / (idf.sum() or 1)
            x = {"bm_max": float(sc[0]) / smax if len(sc) else 0.0, "bm_sum3": float(sc[:3].sum()) / 3 / smax, "bm_rrf": 61 / (60 + rank[int(js[0])]) if len(js) and int(js[0]) in rank else 0.0}
            x["bm_top"] = 1 / rank[int(js[0])] if len(js) and int(js[0]) in rank else 0.0
            x["bm_decay"] = float((sc[:8] * 0.5 ** np.arange(len(sc[:8]))).sum()) / 2 / smax
            x["bm_abs"], x["bm_abs3"] = x["bm_max"] * smax / ideal, x["bm_sum3"] * smax / ideal
            best_t = np.asarray(Sr[js][:, qc].max(0).todense()).ravel() if len(js) and qc else np.zeros(len(qc))  # best chunk of the file per term
            path_t = o["path_w"] * np.asarray(Pr[f][:, qc].todense()).ravel() if qc else np.zeros(0)
            x["bm_file"] = float((best_t + path_t) @ qg) / ideal
            ft = np.asarray(FT[f][:, qc].todense()).ravel() if qc else np.zeros(0)
            for tag, b, k in (("bm_doc", 0.5, 2), ("bm_dens", 1.0, 2), ("bm_dens8", 1.0, 8)):
                u = ft / (1 - b + b * flen[f] / 1000)
                x[tag] = float((u / (u + k) + path_t) @ qg) / ideal
            x["bm_path"] = float(path_t @ qg) / ideal
            x["cov_chunk"] = float(cov[:24].max()) if len(js) else 0.0
            x["cov_top"] = float(cov[0]) if len(js) else 0.0
            x["cov_file"] = float(got.any(0) @ idf / (idf.sum() or 1)) if len(js) else 0.0
            shl = sorted((shs[j] for j in map(int, js) if j in shs), reverse=True)
            x["sh_max"], x["sh_sum3"] = (shl[0] / shm if shl else 0.0), sum(shl[:3]) / 3 / shm
            for n in (32, 64, 128):  # Shimmer only where BM25F already found something: no postings, computed from the text
                got_ = sorted((float(SH[qi][j]) / in_pool[n] for j in map(int, js) if rank.get(j, 999) <= n), reverse=True) if SH is not None else []
                x[f"shp{n}"], x[f"shp{n}_3"] = (got_[0] if got_ else 0.0), sum(got_[:3]) / 3
            x["sh_rrf"] = max((61 / (60 + shr[j]) for j in map(int, js) if j in shr), default=0.0)
            x["de_rrf"] = max((61 / (60 + der[j]) for j in map(int, js) if j in der), default=0.0)
            x["de_file"], x["de_path"] = float(c.fv[f] @ c.qv[qi]), float(c.pv[f] @ c.qv[qi])
            name = v.name[f]
            x["extra_parts"] = len(name - set(ts)) / 4
            x["name_cov"] = sum(i for t, i in zip(ts, idf) if t in name) / (idf.sum() or 1)
            x["name_frac"] = len(name & set(ts)) / max(len(name), 1)
            best, dval = 0.0, {}
            for ws, line in v.fdef.get(f, ()):
                g = sum(didf(t) for t in ws if t in known)
                if g:
                    val = g / dtotal * g / sum((didf(t) or 0.1) for t in ws)
                    best = max(best, val)
                    dval[line] = max(dval.get(line, 0), val)
            x["d_best"] = best
            got_d = {t for ws, _ in v.fdef.get(f, ()) for t in ws if known.get(t)}
            x["d_cov"] = sum(map(didf, got_d)) / dtotal
            e = exact.get(f, ())
            x["ex_func"], x["ex_type"] = float(any(k == "func" and z for k, _, z in e)), float(any(k == "type" and z for k, _, z in e))
            x["ex_any"] = float(any(k in ("func", "type") and z for k, _, z in e))
            x["ex_value"] = float(not x["ex_any"] and any(z for _, _, z in e))
            x["ex_nocase"] = float(bool(e) and not any(z for _, _, z in e))
            x["depth"] = v.paths[f].count("/") / 5
            x["n_lines"] = math.log1p(c.files[f][3].count("\n")) / 8
            x |= priors(v.paths[f], q)
            for k in ("docs", "config", "data"):
                x["is_" + k] = float(c.files[f][2] == k)
            x["lit"] = max((r for _, r, h in lits if f in h), default=0.0)
            x["lang"] = float(bool({c.files[f][1], Path(v.paths[f]).suffix[1:].lower()} & set(qwords)))
            rows.append(x)
            # every chunk of the file that matches anything or defines something asked for, best 40
            st, en = v.start[js], v.end[js]
            dx = np.zeros(len(js)); db = np.zeros(len(js)); dany = np.zeros(len(js))
            for k, line, z in e:
                m = (st <= line) & (line <= en)
                if z and k in ("func", "type"):
                    dx[m] = 1
                elif z:
                    dany[m] = 1
            for line, val in dval.items():
                m = (st <= line) & (line <= en)
                db[m] = np.maximum(db[m], val)
            x["ex_start"] = float(dx.any())
            dl = np.zeros(len(js))
            for w, r, h in lits:
                if f in h:
                    for m in re.finditer(re.escape(w), texts[f]):
                        own = js == by_sorted[f][max(np.searchsorted(cpos[by_sorted[f]], m.start(), "right") - 1, 0)]
                        dl[own] = np.maximum(dl[own], r)
            ph = np.zeros(len(js))
            for k in range(min(len(js), 5)):
                if rank.get(int(js[k]), 999) <= 100 and len(qwords) > 2:
                    n = longest_run(qwords, [w.lower() for w in TOKEN.findall(texts[f][cpos[js[k]]:][:span_len[js[k]]])])
                    ph[k] = n / len(qwords) if n > 2 else 0
            x["phrase"] = float(ph.max()) if len(js) else 0.0
            keep = np.argsort(-(sc / smax + 10 * dx + 5 * dany + db + dl), kind="stable")[:40] if len(js) > 40 else np.arange(len(js))
            chunks.append({"lit": dl[keep], "phrase": ph[keep], "id": js[keep], "bm": sc[keep] / smax, "cov": cov[keep], "dx": dx[keep], "dv": dany[keep], "db": db[keep], "sh": np.array([shs.get(int(j), 0) / shm for j in js[keep]]), "der": np.array([61 / (60 + der[int(j)]) if int(j) in der else 0 for j in js[keep]]), "len": (en - st + 1)[keep]})
            chunks[-1]["ms"] = ms.score(js[keep]) if ms else np.zeros(len(keep))
            x["ms_max"] = float(chunks[-1]["ms"].max()) if len(keep) else 0.0
            x["best_rank"] = rank.get(int(js[0]), 9999) if len(js) else 9999
        names = list(rows[0]) if rows else []
        out.append({"files": files, "names": names, "X": np.array([[r[k] for k in names] for r in rows], np.float32), "chunks": chunks, "pools": pools,
                    "smax": smax, "ideal": ideal, "idf_sum": float(idf.sum()), "symbol": symbol_query(q), "want": want, "order": order[:500].astype(np.int32), "sh": [j for j, _ in sh], "de": [j for j, _ in de], "touched": v.touched[qi]})
    return out


# ---------------------------------------------------------------- relevance and metrics


class Judge:
    """Which targets a chunk covers; file and span level for t3code, semble's rule for its benchmark."""

    def __init__(self, v):
        self.v, self.t3 = v, v.c.name == "t3code"
        self.memo = {}
        self.lab = [self._labels(t) for t in v.c.tasks]

    def _labels(self, task):
        v, tg = self.v, task["targets"]
        out = {}  # file -> [(target, start, end)]
        for i, g in enumerate(tg):
            for f in np.flatnonzero(v.keep):
                if (v.paths[f] == g["path"]) if self.t3 else bench._path_matches(v.paths[f], g["path"]):
                    out.setdefault(int(f), []).append((i, g.get("start_line"), g.get("end_line")))
        return out

    def gain(self, qi, f):
        """Relevance of a file for training: its highest grade."""
        hit = self.lab[qi].get(int(f))
        return max(self.v.c.tasks[qi]["targets"][i].get("grade", 1) for i, _, _ in hit) if hit else 0

    def hits(self, ids):
        v = self.v
        return [{"path": v.paths[v.file[j]], "start_line": int(v.start[j]), "end_line": int(v.end[j])} for j in ids]

    def score(self, qi, ids):
        """semble: (ndcg, s1). t3code: (file ndcg, span ndcg, file s1, span s1, lines5, r100L, cov5)"""
        key = (qi, tuple(int(j) for j in ids[:10]))
        if key not in self.memo:
            h, tg = self.hits(key[1]), self.v.c.tasks[qi]["targets"]
            if self.t3:
                r = t3.score(h, tg)
                self.memo[key] = (r["file"]["ndcg10"], r["span"]["ndcg10"], r["file"]["s1"], r["span"]["s1"], r["lines5"], r["span"]["r100L"], r["span"]["cov5"])
            else:
                self.memo[key] = (bench.score_query(h, tg)[0], float(bench.score_query(h[:1], tg, 1)[2] > 0))
        return self.memo[key]


def _work(a):
    name, chunker, scope, names, o, depth, extra = a
    v = View(Corpus(name), chunker, scope, names, "prose" in extra)
    return name, featurize(v, o, depth, extra), slim(v)


class Slim:
    """What scoring needs from a view, without the postings."""


def slim(v):
    s = Slim()
    s.file, s.start, s.end, s.paths, s.keep, s.n, s.nf = v.file, v.start, v.end, v.paths, v.keep, v.n, v.nf
    s.c = Slim()
    s.c.tasks, s.c.name, s.c.kinds = v.c.tasks, v.c.name, [f[2] for f in v.c.files]
    return s


def load(tag, chunker="semble", scope="code", names="own", o=BM, depth=500, extra=(), repos=None, jobs=5):
    """{repo: (tables, slim view)}, cached under the tag."""
    f = CACHE / "views" / f"{VERSION}-{tag}.pkl"
    if f.exists():
        return pickle.load(f.open("rb"))
    repos = repos or DEV + TEST
    f.parent.mkdir(exist_ok=True)
    size = lambda r: -(CACHE / f"{r}.pkl").stat().st_size  # noqa: E731
    args = [(r, chunker, scope, names, o, depth, extra) for r in sorted(repos, key=size)]
    if len(args) == 1:
        res = {args[0][0]: _work(args[0])[1:]}
    else:
        with get_context("fork").Pool(jobs, maxtasksperchild=1) as p:
            res = {n: (t, s) for n, t, s in p.imap_unordered(_work, args)}
    pickle.dump(res, f.open("wb"), protocol=5)
    return res
