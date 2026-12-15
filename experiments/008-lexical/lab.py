"""Lexical lab: score sparse generators raw and under semble's own fusion + rerank. Needs the cache from prep.py.

A variant is a dict of options over DEFAULT. `run(variants)` returns {name: array[query, metric]}, metrics =
(raw ndcg@10, raw recall@10, raw recall@128, reranked ndcg@10, postings touched). See sweep*.py for use.
"""
import functools
import json
import math
import os
import pickle
import re
import sys
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import scipy.sparse as sp

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "bench"))
import bench  # noqa: E402

CACHE = HERE.parent / "_cache" / "008"
MODELS = CACHE / "models"
SPLITS = json.loads((HERE.parent / "bench" / "splits.json").read_text())
REPOS = sorted(SPLITS["dev"] + SPLITS["test"])
METRICS = ("raw_ndcg10", "raw_recall10", "raw_recall128", "rerank_ndcg10", "touched", "raw_ndcg10_1perfile", "rerank_ndcg10_no_dense")
TOKEN = re.compile(r"\w+")
CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+|[^\W\d_a-zA-Z]+")
FIELDS = ("body", "name", "sig", "comment", "string", "stem", "dirs", "scope")
FULL = bool(os.environ.get("FULL"))  # keep every term, to count postings
DISC = 1 / np.log2(np.arange(10) + 2)

# ------------------------------------------------------------------ tokenizers: raw identifier -> [(term, kind)]


@functools.cache
def _snow():
    import snowballstemmer
    return snowballstemmer.stemmer("english")


@functools.lru_cache(None)
def stem(w, how):
    if how == "none" or not w.isascii() or len(w) < 4:
        return w
    if how == "porter":
        return _snow().stemWord(w)
    # "s": Harman's S-stemmer, plural only
    if w.endswith("ies") and not w.endswith(("eies", "aies")):
        return w[:-3] + "y"
    if w.endswith("es") and not w.endswith(("aes", "ees", "oes", "ses", "xes", "hes", "zes")):
        return w[:-1]
    if w.endswith(("sses", "xes", "ches", "shes", "zes")):
        return w[:-2]
    if w.endswith("s") and not w.endswith(("us", "ss", "is")):
        return w[:-1]
    return w


def trigrams(w):
    w = f"^{w}$"
    return {w[i:i + 3] for i in range(len(w) - 2)}


def subsequence(a, b):
    it = iter(b)
    return all(c in it for c in a)


@functools.lru_cache(None)
def skeleton(w):
    """First letter, then consonants, without doubles: message -> msg, config -> cnfg."""
    out = w[0]
    for c in w[1:]:
        if c not in "aeiouy" and c != out[-1]:
            out += c
    return out


def osa(a, b, lim):
    """Edit distance with transpositions (optimal string alignment), lim + 1 when larger."""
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


STOP = frozenset("a an and are as at be been by can could do does for from had has have how if in into is it its of on or over "
                 "should so that the their then there these this those to under use used uses using via was were what when where "
                 "which who why will with within without would".split())
STOP2 = STOP | frozenset("i me my we our us you your he she they them not no may must might shall also any all some each other than such "
                        "before after between during about out up down off again only just get gets got make makes let s t d ll re ve "
                        "one two still yet per via instead so then now here".split())


def parts(raw):
    return [p.lower() for p in CAMEL.findall(raw)]


@functools.lru_cache(None)
def terms(raw, how):
    """('p', word) for each part, ('j', joined) for adjacent pairs and the whole identifier, joined without '_'."""
    ps = [stem(p, how) for p in parts(raw)]
    out = [("p", p) for p in ps]
    if len(ps) > 1:
        out += [("j", a + b) for a, b in zip(ps, ps[1:])]
        if len(ps) > 2:
            out.append(("w", "".join(ps)))
    if ps:
        out.append(("x", "=" + "".join(ps)))
    return out


# ------------------------------------------------------------------ static tables (norm = learned IDF, neighbours)


@functools.cache
def wp(model):
    from tokenizers import Tokenizer
    t = Tokenizer.from_file(str(MODELS / model / "tokenizer.json"))
    t.no_truncation()
    t.no_padding()
    return t


@functools.cache
def vectors(model):
    from safetensors.numpy import load_file
    return load_file(MODELS / model / "model.safetensors")["embeddings"].astype(np.float32)


def build_codes(e, k=15, tau=0.4):
    """Shimmer's published recipe: diag = norm / median norm, neighbours = rescaled cosine * diag. CSR."""
    n = np.linalg.norm(e, axis=1)
    u = e / np.maximum(n, 1e-9)[:, None]
    n = n / np.median(n[n > 0])
    r, c, v = [np.arange(len(e))], [np.arange(len(e))], [n]
    for s in range(0, len(e), 2048):
        cos = u[s:s + 2048] @ u.T
        cos[np.arange(len(cos)), np.arange(s, s + len(cos))] = -1
        top = np.argpartition(-cos, k, axis=1)[:, :k]
        val = (np.take_along_axis(cos, top, 1) - tau) / (1 - tau)
        i, j = np.nonzero(val > 0)
        r.append(i + s), c.append(top[i, j]), v.append(val[i, j] * n[i + s])
    return sp.csr_matrix((np.concatenate(v), (np.concatenate(r), np.concatenate(c))), (len(e), len(e)), np.float32)


@functools.cache
def codes(model, k=15, tau=0.4):
    if model == "shimmer":
        from safetensors.numpy import load_file
        d = load_file(MODELS / "shimmer" / "model.safetensors")
        return sp.csr_matrix((d["embeddings.data"], d["embeddings.indices"], d["embeddings.indptr"]), (30000, 30000))
    f = CACHE / f"codes-{model}-{k}-{tau}.npz"
    if not f.exists():
        sp.save_npz(f, build_codes(vectors(model), k, tau))
    return sp.load_npz(f)


# ------------------------------------------------------------------ one repository


class Repo:
    fb = None

    def __init__(self, name):
        d = pickle.load((CACHE / f"{name}.pkl").open("rb"))
        self.name, self.chunks, self.tasks, self.dense, self.shimmer = name, d["chunks"], d["tasks"], d["dense"], d["shimmer"]
        self.n = n = len(self.chunks)
        vocab = {t: i for i, t in enumerate(d["vocab"])}
        add = lambda text: [vocab.setdefault(t, len(vocab)) for t in TOKEN.findall(text)]  # noqa: E731
        lists = {"stem": [], "dirs": [], "scope": d["scope"]}
        seen = {}
        for c in self.chunks:
            if c.file_path not in seen:
                p = Path(c.file_path)
                seen[c.file_path] = (len(seen), add(p.stem), add(" ".join(p.parent.parts[-3:])))
            lists["stem"].append(seen[c.file_path][1])
            lists["dirs"].append(seen[c.file_path][2])
        self.file = np.array([seen[c.file_path][0] for c in self.chunks])
        self.qraw = [[(m.group(), m.start(), m.end()) for m in TOKEN.finditer(t["query"])] for t in self.tasks]
        for q in self.qraw:
            for t, _, _ in q:
                vocab.setdefault(t, len(vocab))
        self.vocab = list(vocab)
        self.vid = vocab
        (row, cls, tok), cnt = d["tf"]
        shape = (n, len(vocab))
        self.x = {f: sp.csr_matrix((cnt[cls == i], (row[cls == i], tok[cls == i])), shape, np.float32)
                  for i, f in enumerate(FIELDS[:5])}
        for f, ls in lists.items():
            r = np.repeat(np.arange(n), [len(x) for x in ls])
            self.x[f] = sp.csr_matrix((np.ones(len(r)), (r, np.array([t for x in ls for t in x], int))), shape, np.float32)
        self.x["code"] = (self.x["body"] + self.x["sig"] + self.x["string"]).tocsr()  # everything but names and comments
        # relevance: query -> bool[targets, chunks]
        paths = list(seen)
        self.rel = []
        for t in self.tasks:
            m = np.zeros((len(t["targets"]), n), bool)
            for i, g in enumerate(t["targets"]):
                ok = np.array([bench._path_matches(p, g["path"]) for p in paths])
                for j in np.flatnonzero(ok[self.file]):
                    c = self.chunks[j]
                    m[i, j] = bench._covers({"path": c.file_path, "start_line": c.start_line, "end_line": c.end_line}, g)
            self.rel.append(m)
        self.cache = {}

    # -------------------------------------------------------------- metrics

    def raw(self, qi, order):
        rel = self.rel[qi]
        first = [(np.flatnonzero(r[order[:128]])[:1].tolist() or [999])[0] for r in rel]
        gains = DISC[sorted({f for f in first if f < 10})].sum() if any(f < 10 for f in first) else 0.0
        ideal = DISC[:min(10, len(rel))].sum()
        return gains / ideal, np.mean([f < 10 for f in first]), np.mean([f < 128 for f in first])

    def rerank(self, qi, order, alpha=None, rerank=True):
        """semble.search.search with the sparse list replaced by `order` (ranked chunk ids, score > 0)."""
        from semble.ranking import apply_query_boost, boost_multi_chunk_files, rerank_topk, resolve_alpha
        q, ch = self.tasks[qi]["query"], self.chunks
        a = resolve_alpha(q, alpha)
        comb = {}
        for rank, (i, _) in enumerate(self.dense[qi][:50], 1):
            comb[i] = a / (60 + rank)
        for rank, i in enumerate(order[:50], 1):
            i = int(i)
            comb[i] = comb.get(i, 0.0) + (1 - a) / (60 + rank)
        comb = {ch[i]: s for i, s in sorted(comb.items(), key=lambda x: ch[x[0]].start_line) if s}
        boost_multi_chunk_files(comb)
        comb = apply_query_boost(comb, q, ch)
        top = rerank_topk(comb, 10, penalise_paths=a < 1.0)
        hits = [{"path": c.file_path, "start_line": c.start_line, "end_line": c.end_line} for c, _ in top]
        return bench.score_query(hits, self.tasks[qi]["targets"])[0]

    def evaluate(self, scores, touched=None):
        out = np.zeros((len(self.tasks), 7))
        one = cap_files(self, scores, 1) if FULL else None
        for qi in range(len(self.tasks)):
            s = scores[qi]
            k = min(128, self.n)
            top = np.argpartition(-s, k - 1)[:k] if k < self.n else np.arange(self.n)
            top = np.sort(top)
            order = top[np.argsort(-s[top], kind="stable")]
            order = order[s[order] > 0]
            out[qi] = (*self.raw(qi, order), self.rerank(qi, order), 0 if touched is None else touched[qi], 0, 0)
            if FULL:  # the two extra columns
                out[qi][5] = self.raw(qi, np.array([i for i in np.argsort(-one[qi], kind="stable")[:128] if one[qi][i] > 0], int))[0]
                out[qi][6] = self.rerank(qi, order, alpha=0.0)
        return out

    # -------------------------------------------------------------- generators

    def wordmap(self, how, kinds, unit=None):
        """raw token -> term matrix for the given kinds ('p', 'pj', 'pjw'); rows also cover query tokens."""
        key = ("map", how, kinds)
        if key not in self.cache:
            tv = self.cache.setdefault(("tv", how), {})
            r, c = [], []
            for i, t in enumerate(self.vocab):
                for kind, w in terms(t, how):
                    if kind in kinds:
                        r.append(i), c.append(tv.setdefault(w, len(tv)))
            for q in self.qraw:  # terms made of adjacent query words
                for w in self.adjacent(q, how):
                    tv.setdefault(w, len(tv))
            self.cache[key] = (r, c)
        r, c = self.cache[key]
        return sp.csr_matrix((np.ones(len(r)), (r, c)), (len(self.vocab), self.nterms(how)), np.float32)

    def nterms(self, how):
        return len(self.cache[("tv", how)])

    def adjacent(self, q, how):
        out = []
        for (a, _, e), (b, s, _) in zip(q, q[1:]):
            if s - e <= 1:
                pa, pb = parts(a), parts(b)
                if pa and pb:
                    out.append(stem(pa[-1], how) + stem(pb[0], how))
        return out

    def dictionary(self, how):
        """{part: number of raw doc tokens with it} and its trigram index, for the zero-df fallback."""
        key = ("dict", how)
        if key not in self.cache:
            n = sum(np.asarray(x.sum(0)).ravel() for x in self.x.values())
            d = {}
            for i in np.flatnonzero(n):
                for kind, w in terms(self.vocab[i], how):
                    if kind in "pj":
                        d[w] = d.get(w, 0) + int(n[i])
            tri = {}
            for w in d:
                for g in trigrams(w):
                    tri.setdefault(g, []).append(w)
            self.cache[key] = d, tri
        return self.cache[key]

    def fallback(self, w, v):
        """[(doc term, similarity)] for a query term that no document has."""
        d, tri = self.dictionary(v["stem"])
        if w in d or not w.isalpha() or len(w) < 2:
            return []
        out = {}
        if "abbr" in v["fallback"]:
            for c in d:
                if c[0] == w[0] and c != w and c.isalpha():
                    if len(c) > len(w) and c.startswith(w) and len(w) >= 3:
                        out[c] = 0.8
                    elif len(w) <= 5 and len(c) > len(w) and subsequence(w, skeleton(c)):
                        out[c] = 0.6 * len(w) / len(skeleton(c))
                    elif 2 <= len(c) <= 4 and len(w) >= 2 * len(c) and (subsequence(c, skeleton(w)) and len(c) >= 3):
                        out[c] = 0.6 * len(c) / len(skeleton(w))
        if len(w) >= 4:
            g = trigrams(w)
            if "tri" in v["fallback"]:
                cnt = {}
                for x in g:
                    for c in tri.get(x, ()):
                        cnt[c] = cnt.get(c, 0) + 1
                for c, k in cnt.items():
                    s = 2 * k / (len(g) + len(c))  # a padded word of n letters has n trigrams
                    if s >= v["tri_min"]:
                        out[c] = max(out.get(c, 0), s)
            if "edit" in v["fallback"]:
                lim = 1 if len(w) < 8 else 2
                for c in d:
                    if abs(len(c) - len(w)) <= lim and c[0] == w[0] and (e := osa(w, c, lim)) <= lim:
                        out[c] = max(out.get(c, 0), 1 - e / len(w))
        return sorted(out.items(), key=lambda x: (-x[1], -d[x[0]]))[:v["fb_top"]]

    def set_queries(self, queries):
        self.tasks = [t | {"query": q} for t, q in zip(self.tasks, queries)]
        self.qraw = [[(m.group(), m.start(), m.end()) for m in TOKEN.finditer(q)] for q in queries]
        for q in self.qraw:
            for t, _, _ in q:
                if t not in self.vid:
                    self.vid[t] = len(self.vocab)
                    self.vocab.append(t)
        self.x = {f: sp.csr_matrix((x.data, x.indices, x.indptr), (self.n, len(self.vocab))) for f, x in self.x.items()}
        self.cache = {}

    def query_terms(self, qi, v):
        """{term: weight before idf}: parts, parts of compounds, joined forms, adjacent word pairs."""
        how, out = v["stem"], {}
        out_words = {False: (), True: STOP, 2: STOP2}[v["stop"]]
        stop = any(raw.lower() not in out_words for raw, _, _ in self.qraw[qi])  # a query of stopwords only keeps them
        for raw, _, _ in self.qraw[qi]:
            ts = terms(raw, how)
            compound = len(ts) > 2
            if stop and raw.lower() in out_words:
                continue
            for kind, w in ts:
                x = (v["q_cpart"] if compound else 1.0) if kind == "p" else v["q_join"] if kind == "j" else v["q_whole"] if kind == "w" else v["q_exact"]
                if x and (kind in v["kinds"]):
                    out[w] = out.get(w, 0) + x
        if v["q_adj"]:
            for w in self.adjacent(self.qraw[qi], how):
                out[w] = out.get(w, 0) + v["q_adj"]
        if v["fallback"]:
            for w in {w for raw, _, _ in self.qraw[qi] for kind, w in terms(raw, how) if kind == "p"}:
                for c, s in self.fallback(w, v):
                    out[c] = max(out.get(c, 0), v["fb_w"] * s)
        return out

    def expmap(self, how, model, k, tau):
        """raw token -> neighbour terms of its parts, value = rescaled cosine. Parts outside the vocabulary have none."""
        tv, r, c, x = self.cache[("tv", how)], [], [], []
        for i, t in enumerate(self.vocab):
            for p in parts(t):
                for w, s in neighbours(p, how, model, k, tau):
                    r.append(i), c.append(tv.setdefault(w, len(tv))), x.append(s)
        return r, c, x

    def field_tf(self, how, kinds, exp=None):
        key = ("tf", how, kinds, exp)
        if key not in self.cache:
            for k in kinds:
                self.wordmap(how, k)
            e = self.expmap(how, *exp) if exp else None
            maps = {k: self.wordmap(how, k) for k in kinds}
            if e:
                maps["e"] = sp.csr_matrix((e[2], (e[0], e[1])), (len(self.vocab), self.nterms(how)), np.float32)
            tv = self.cache[("tv", how)]
            if FULL:
                cols = np.arange(len(tv))
            else:  # only the terms of this repo's queries matter for the scores
                want = {w for q in self.qraw for t, _, _ in q for _, w in terms(t, how)} | {w for q in self.qraw for w in self.adjacent(q, how)}
                if self.fb:
                    want |= {c for q in self.qraw for t, _, _ in q for k, w in terms(t, how) if k == "p" for c, _ in self.fallback(w, self.fb)}
                cols = np.array(sorted(tv[w] for w in want if w in tv))
            pos = np.full(len(tv), -1)
            pos[cols] = np.arange(len(cols))
            self.cache[("col", key)] = {w: pos[i] for w, i in tv.items() if pos[i] >= 0}
            out = {}
            for f, x in self.x.items():
                out[f] = {"len": np.asarray((x @ maps["p"]).sum(1)).ravel()}
                for k, m in maps.items():  # "x" = the whole name, only where something is named
                    out[f][k] = (x @ m[:, cols]).tocsr() if k != "x" or f in ("name", "stem") else sp.csr_matrix((self.n, len(cols)), dtype=np.float32)
            self.cache[key] = out, self.cache[("col", key)]
        return self.cache[key]

    def bm25f(self, v):
        how, kinds = v["stem"], v["kinds"]
        self.fb = v if v["fallback"] else None
        if self.fb:
            self.cache.pop(("tf", how, kinds, None), None)
        tf, tv = self.field_tf(how, kinds, (v["exp_model"], v["exp_k"], v["exp_tau"]) if v["exp"] else None)
        tot = own = None
        path, flen = None, np.zeros(self.n, np.float32)
        for f, w in v["w"].items():
            if not w:
                continue
            ln = tf[f]["len"]
            b = v["b"][f] if f in v["b"] else v["b"]["*"]
            if v["len"] and f not in ("stem", "dirs"):  # one length for the whole chunk
                ln = sum(tf[x]["len"] for x in ("code", "name", "comment"))
            avg = v["len"] if v["len"] and f not in ("stem", "dirs") else v["avg"][f] if v["avg"] else max(ln.mean(), 1e-9)
            norm = w / np.maximum(1 - b + b * ln / avg, 1e-6) if b else np.full(self.n, w)
            if v["path_w"] and f in ("stem", "dirs"):
                for k in kinds:
                    m = sp.diags(norm.astype(np.float32)) @ tf[f][k]
                    path = m if path is None else path + m
                continue
            flen += tf[f]["len"]
            for k in kinds:
                m = sp.diags(norm.astype(np.float32)) @ tf[f][k]
                tot = m if tot is None else tot + m
            if v["exp"]:
                m = sp.diags((norm * v["exp"]).astype(np.float32)) @ tf[f]["e"]
                own = m if own is None else own + m
        tot = tot.tocsr()
        tot.sum_duplicates()
        nf = self.file.max() + 1
        G = sp.csr_matrix((np.ones(self.n), (self.file, np.arange(self.n))), (nf, self.n), np.float32)
        if v["idf_on"] == "file":
            N, df = nf, np.bincount((G @ (tot if path is None else tot + path)).tocsr().indices, minlength=tot.shape[1])
        else:
            N, df = self.n, np.bincount((tot if path is None else (tot + path).tocsr()).indices, minlength=tot.shape[1])
        if own is not None:
            tot = (tot + own).tocsr()
        if path is not None:
            path = path.tocsc()
            path.sum_duplicates()
            path.data = path.data * (v["path_k1"] + 1) / (path.data + v["path_k1"])
        hasdf = np.bincount(tot.indices, minlength=tot.shape[1])
        idf = np.log(1 + np.maximum(N - df + 0.5, 0) / (df + 0.5))
        if v["quant"]:  # one byte per posting: 8 steps per doubling, 1/16 .. 2^28
            tot.data = 2 ** (np.clip(np.round((np.log2(tot.data) + 4) * 8), 0, 255) / 8 - 4).astype(np.float32)
        if v["file_w"]:  # the same term anywhere in the file, as weak context
            ft = (G @ tot).tocsr()
            fl = G @ flen
            ft = sp.diags(1 / (1 - v["file_b"] + v["file_b"] * fl / fl.mean())) @ ft
            ft.data = ft.data / (ft.data + v["file_k1"])
        tot.data = tot.data * (v["k1"] + 1) / (tot.data + v["k1"])
        scores = np.zeros((len(self.tasks), self.n), np.float32)
        touched = np.zeros(len(self.tasks))
        csc = self.csc(tot)
        fcsc = ft.tocsc() if v["file_w"] else None
        for qi in range(len(self.tasks)):
            for w, x in self.query_terms(qi, v).items():
                t = tv.get(w)
                if t is None or not df[t]:
                    continue
                q = math.sqrt(x) * idf[t] ** v["idf"] * prior(w, v)
                if q <= 0:
                    continue
                a, b = csc.indptr[t], csc.indptr[t + 1]
                scores[qi][csc.indices[a:b]] += q * csc.data[a:b]
                touched[qi] += b - a
                if path is not None:
                    a, b = path.indptr[t], path.indptr[t + 1]
                    scores[qi][path.indices[a:b]] += v["path_w"] * q * path.data[a:b]
                if fcsc is not None:
                    a, b = fcsc.indptr[t], fcsc.indptr[t + 1]
                    fs = np.zeros(nf, np.float32)
                    fs[fcsc.indices[a:b]] = fcsc.data[a:b]
                    scores[qi] += v["file_w"] * q * fs[self.file]
        info = {"postings": tot.nnz, "terms": int((hasdf > 0).sum())}
        if FULL and path is not None:
            words = [w for w, i in tv.items() if df[i]]
            gaps = np.diff(csc.indices, prepend=0)
            gaps[csc.indptr[:-1][np.diff(csc.indptr) > 0]] = csc.indices[csc.indptr[:-1][np.diff(csc.indptr) > 0]]
            info |= {"doc_bytes": int((1 + (gaps > 127) + (gaps > 16383)).sum()), "dict_bytes": sum(len(w.encode()) + 6 for w in words),
                     "path_postings": int((G @ path).tocsr().nnz), "files": int(nf)}
        return scores, touched, info

    @staticmethod
    def csc(m):
        return m.tocsc()

    def old_bm25(self, v):
        """semble's BM25 before 22a6c4c: [A-Za-z_]\\w* tokens, whole + camel/snake parts, stem x2 + 3 dirs, k1 1.5, b .75."""
        from semble.tokens import split_identifier
        rx = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]*")
        tv, r, c = {}, [], []
        for i, ch in enumerate(self.chunks):
            p = Path(ch.file_path)
            for t in rx.findall(f"{ch.content} {p.stem} {p.stem} {' '.join(p.parent.parts[-3:])}"):
                for w in split_identifier(t):
                    r.append(i), c.append(tv.setdefault(w, len(tv)))
        m = sp.csr_matrix((np.ones(len(r)), (r, c)), (self.n, len(tv)), np.float32)
        m.sum_duplicates()
        ln = np.asarray(m.sum(1)).ravel()
        df = np.bincount(m.indices, minlength=len(tv))
        idf = np.log(1 + (self.n - df + 0.5) / (df + 0.5))
        m.data /= m.data + np.repeat(1.5 * (0.25 + 0.75 * ln / ln.mean()), np.diff(m.indptr))
        csc, scores, touched = m.tocsc(), np.zeros((len(self.tasks), self.n)), np.zeros(len(self.tasks))
        for qi, t in enumerate(self.tasks):
            for w in (w for x in rx.findall(t["query"]) for w in split_identifier(x)):
                if w in tv:
                    a, b = csc.indptr[tv[w]], csc.indptr[tv[w] + 1]
                    scores[qi][csc.indices[a:b]] += idf[tv[w]] * csc.data[a:b]
                    touched[qi] += b - a
        return scores, touched, {"postings": m.nnz, "terms": len(tv)}

    def wpmap(self, model, split):
        """raw token -> wordpiece counts; split = camelCase/digit split before WordPiece. Unknown ids are dropped."""
        key = ("wp", model, split)
        if key not in self.cache:
            t = wp(model)
            texts = [" ".join(parts(x)) if split else x for x in self.vocab]
            enc = t.encode_batch(texts, add_special_tokens=False)
            unk = t.token_to_id("[UNK]")
            r = [i for i, e in enumerate(enc) for x in e.ids if x != unk]
            c = [x for e in enc for x in e.ids if x != unk]
            self.cache[key] = sp.csr_matrix((np.ones(len(r)), (r, c)), (len(self.vocab), t.get_vocab_size()), np.float32)
        return self.cache[key]

    def shim(self, v):
        """Shimmer's formula with options: table, camel split, field weights, corpus idf."""
        E = codes(v["model"], v["k"], v["tau"])
        M = self.wpmap(v["model"], v["split"])
        diag = E.diagonal()
        if v["hard"]:  # drop neighbours whose rescaled cosine is under (hard - .4) / .6
            coo = E.tocoo()
            keep = (coo.row == coo.col) | (coo.data / diag[coo.row] > (v["hard"] - 0.4) / 0.6)
            E = sp.csr_matrix((coo.data[keep], (coo.row[keep], coo.col[keep])), E.shape)
        X = sum(self.x[f] * w for f, w in v["w"].items() if w)
        bag = (X @ M).tocsr()
        L = np.maximum(bag @ diag, 1)
        pooled = (bag @ E).tocsr()
        pooled.data = pooled.data ** v["gamma"] * np.repeat(L ** -v["alpha"], np.diff(pooled.indptr))
        pooled.data = pooled.data * (v["k1"] + 1) / (pooled.data + v["k1"])
        df = np.bincount((bag if v["idf_on"] == "bag" else pooled).indices, minlength=E.shape[0])
        idf = np.log(1 + (self.n - df + 0.5) / (df + 0.5)) ** v["idf"]
        csc = pooled.tocsc()
        scores, touched = np.zeros((len(self.tasks), self.n), np.float32), np.zeros(len(self.tasks))
        for qi, q in enumerate(self.qraw):
            ids = np.array([self.vid[t] for t, _, _ in q])
            b = np.asarray(M[ids].sum(0)).ravel()
            for t in np.flatnonzero(b):
                s, e = csc.indptr[t], csc.indptr[t + 1]
                scores[qi][csc.indices[s:e]] += math.sqrt(b[t]) * diag[t] ** v["p"] * idf[t] * csc.data[s:e]
                touched[qi] += e - s
        if v["oov_exact"]:  # one extra exact term for every query word that the vocabulary breaks
            P = {w: i for i, w in enumerate(dict.fromkeys("".join(parts(t)) for q in self.qraw for t, _, _ in q if M[self.vid[t]].sum() > 1))}
            ij = [(i, P[w]) for i, t in enumerate(self.vocab) if (w := "".join(parts(t))) in P]
            J = sp.csr_matrix((np.ones(len(ij)), tuple(zip(*ij))), (len(self.vocab), len(P)), np.float32)
            T = (X @ J).tocsc()
            T.data = (T.data * np.maximum(L, 1)[T.indices] ** -v["alpha"]) ** v["gamma"]
            T.data = T.data * (v["k1"] + 1) / (T.data + v["k1"])
            for qi, q in enumerate(self.qraw):
                for t, _, _ in q:
                    if (j := P.get("".join(parts(t)))) is not None:
                        s, e = T.indptr[j], T.indptr[j + 1]
                        scores[qi][T.indices[s:e]] += v["oov_exact"] * T.data[s:e]
                        touched[qi] += e - s
        return scores, touched, {"postings": pooled.nnz, "terms": int((df > 0).sum()), "bag": bag.nnz}

    def shimmer_exact(self, v):
        s = np.zeros((len(self.tasks), self.n))
        for qi, r in enumerate(self.shimmer):
            for i, x in r:
                s[qi, i] = x
        return s, None, {}

    def dense_only(self, v):
        s = np.zeros((len(self.tasks), self.n))
        for qi, r in enumerate(self.dense):
            for i, x in r:
                s[qi, i] = x + 1
        return s, None, {}


@functools.lru_cache(None)
def _norm(word, model):
    """Learned importance of a word: norm / median norm for one wordpiece; None when the vocabulary splits it."""
    ids = wp(model).encode(word, add_special_tokens=False).ids
    return float(codes(model).diagonal()[ids[0]]) if len(ids) == 1 and ids[0] != wp(model).token_to_id("[UNK]") else None


def prior(word, v):
    if not v["prior"]:
        return 1.0
    n = _norm_cached(word, v["prior_model"])
    return min(v["oov"] if n is None else n, v["cap"]) ** v["prior"]


@functools.lru_cache(None)
def _inv(model):
    inv = {i: w for w, i in wp(model).get_vocab().items()}
    return inv, codes(model), codes(model).diagonal()


@functools.lru_cache(None)
def neighbours(word, how, model, k, tau):
    """[(stemmed neighbour, rescaled cosine)] of a word that is one wordpiece, without its own stem; tau as in Shimmer."""
    i = wp(model).token_to_id(word)
    if i is None:
        return ()
    inv, E, d = _inv(model)
    own, out = stem(word, how), {}
    a, b = E.indptr[i], E.indptr[i + 1]
    for j, x in sorted(zip(E.indices[a:b], E.data[a:b] / d[i]), key=lambda t: -t[1])[1:k + 1]:
        x = (x * 0.6 + 0.4 - tau) / (1 - tau)  # the table is built with tau 0.4
        w = inv[j]
        if x > 0 and w.isalnum():
            w = stem(w, how)
            if w != own:
                out[w] = max(out.get(w, 0), float(x))
    return tuple(out.items())


_DIAG = {}


@functools.lru_cache(None)
def _norm_cached(word, model):
    if model not in _DIAG:
        _DIAG[model] = codes(model).diagonal()
    t = wp(model)
    ids = t.encode(word, add_special_tokens=False).ids
    if len(ids) != 1 or ids[0] == t.token_to_id("[UNK]"):
        return None
    return float(_DIAG[model][ids[0]])


BM25F = {"gen": "bm25f", "stem": "none", "kinds": "p", "k1": 1.2, "b": {"*": 0.75}, "idf": 1.0,
         "w": dict.fromkeys(FIELDS[:5], 1.0) | {"stem": 2.0, "dirs": 1.0},
         "q_cpart": 1.0, "q_join": 1.0, "q_whole": 1.0, "q_exact": 0.0, "stop": False, "q_adj": 0.0,
         "prior": 0.0, "prior_model": "shimmer", "oov": 1.2, "cap": 99.0, "idf_on": "chunk",
         "exp": 0.0, "exp_model": "shimmer", "exp_k": 15, "exp_tau": 0.4, "fallback": "", "tri_min": 0.5, "fb_top": 3, "fb_w": 1.0, "avg": None, "len": 0, "quant": False, "path_w": 0.0, "path_k1": 1.0, "file_w": 0.0, "file_b": 0.5, "file_k1": 2.0}
SHIM = {"gen": "shim", "model": "shimmer", "split": False, "k": 15, "tau": 0.4, "gamma": 0.7, "alpha": 0.4, "k1": 0.2,
        "p": 1.0, "hard": 0.0, "oov_exact": 0.0, "idf": 0.0, "idf_on": "bag", "w": dict.fromkeys(FIELDS[:5], 1.0) | {"stem": 3.0, "dirs": 1.0}}


def rrf(a, b, w):
    """RRF of two score matrices: w on a, 1-w on b, k=60, depth 128."""
    out = np.zeros_like(a, dtype=np.float32)
    for s, x in ((a, w), (b, 1 - w)):
        for qi in range(len(s)):
            o = np.argsort(-s[qi], kind="stable")[:128]
            o = o[s[qi][o] > 0]
            out[qi][o] += x / (60 + 1 + np.arange(len(o)))
    return out


def znorm(a, b, w):
    """Weighted sum of the scores, each divided by its best score for the query."""
    return (w * a / np.maximum(a.max(1, keepdims=True), 1e-9) + (1 - w) * b / np.maximum(b.max(1, keepdims=True), 1e-9)).astype(np.float32)


def cap_files(repo, s, cap):
    """Keep the `cap` best chunks of each file."""
    out = np.zeros_like(s)
    for qi, x in enumerate(s):
        ids = np.flatnonzero(x > 0)
        o = ids[np.lexsort((ids, -x[ids], repo.file[ids]))]
        f = repo.file[o]
        first = np.flatnonzero(np.r_[True, f[1:] != f[:-1]]) if len(o) else np.zeros(0, int)
        rank = np.arange(len(o)) - np.repeat(first, np.diff(np.r_[first, len(o)]))
        o = o[rank < cap]
        out[qi][o] = x[o]
    return out


def generate(repo, v):
    if v.get("per_file"):
        s, t, i = generate(repo, v | {"per_file": 0})
        return cap_files(repo, s, v["per_file"]), t, i
    if v["gen"] in ("rrf", "sum"):
        a, ta, ia = generate(repo, v["a"])
        b, tb, ib = generate(repo, v["b_"])
        t = None if ta is None or tb is None else ta + tb
        return (rrf if v["gen"] == "rrf" else znorm)(a, b, v["mix"]), t, {k: ia.get(k, 0) + ib.get(k, 0) for k in {*ia, *ib}}
    return getattr(repo, v["gen"])(v)


def _work(args):
    name, variants = args
    repo = Repo(name)
    out = {}
    for vn, v in variants.items():
        s, t, info = generate(repo, v)
        out[vn] = (repo.evaluate(s, t), info | {"chunks": repo.n})
    return name, out


def run(variants, repos=None, jobs=5):
    """{variant: {repo: (array[queries, 5], info)}}"""
    repos = repos or REPOS
    size = {r: -(CACHE / f"{r}.pkl").stat().st_size for r in repos}
    res = {v: {} for v in variants}
    with get_context("fork").Pool(jobs, maxtasksperchild=1) as p:
        for name, out in p.imap_unordered(_work, [(r, variants) for r in sorted(repos, key=size.get)]):
            for v, x in out.items():
                res[v][name] = x
    return res


def means(r, repos):
    return np.mean([r[x][0].mean(0) for x in repos], axis=0)


def boot(a, b, repos, col, n=10000, seed=0, other=None):
    """Paired difference a-b of the mean over repos, 95% interval, repos resampled with all their queries."""
    d = np.array([a[r][0][:, col].mean() - b[r][0][:, col if other is None else other].mean() for r in repos])
    i = np.random.default_rng(seed).integers(0, len(d), (n, len(d)))
    return d.mean(), *np.percentile(d[i].mean(1), [2.5, 97.5])


def show(res, split="dev"):
    repos = [r for r in (REPOS if split == "all" else SPLITS[split]) if r in next(iter(res.values()))]
    print(f"{'variant':<46} {split}: ndcg10  rec10  rec128 | rerank | touched post/chunk")
    for v, r in res.items():
        m = means(r, repos)
        ch = sum(r[x][1]["chunks"] for x in repos)
        print(f"{v:<50} {m[0]:.4f} {m[1]:.4f} {m[2]:.4f} | {m[3]:.4f} | {m[4]:7.0f} {sum(r[x][1].get('postings', 0) for x in repos) / ch:5.0f}", flush=True)


def opt(base, **kw):
    """Copy of a variant with options changed; w_<field>=x and b_<field>=x set one field."""
    v = {k: dict(x) if isinstance(x, dict) else x for k, x in base.items()}
    for k, x in kw.items():
        if k[:2] in ("w_", "b_"):
            v[k[0]][k[2:] if k != "b_all" else "*"] = x
        else:
            assert k in v, k
            v[k] = x
    return v


def selfcheck():
    assert terms("getHTTPResponse", "none") == [("p", "get"), ("p", "http"), ("p", "response"), ("j", "gethttp"), ("j", "httpresponse"), ("w", "gethttpresponse"), ("x", "=gethttpresponse")]
    assert [w for k, w in terms("retry_delay", "porter") if k == "j"] == [w for k, w in terms("retryDelays", "porter") if k == "j"] == ["retridelay"]
    assert [stem(w, "s") for w in ("queries", "classes", "files", "status")] == ["query", "class", "file", "status"]
    assert (osa("retry", "rerty", 1), osa("retry", "retries", 1), osa("abc", "abc", 1)) == (1, 2, 0)
    assert skeleton("message") == "msg" and subsequence("cfg", skeleton("config"))
    e = np.array([[2.0, 0], [1.9, 0.1], [0, 1]], np.float32)  # rows 0 and 1 are neighbours, row 2 is not
    c = build_codes(e, k=1).toarray()
    assert c[0, 1] > 0.9 and c[0, 2] == 0 and abs(c[0, 0] - 2 / np.median(np.linalg.norm(e, axis=1))) < 1e-6
    print("selfcheck ok")


if __name__ == "__main__":
    selfcheck()
