import functools
import json
import math
import os
import re
import sys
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
