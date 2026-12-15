"""Stage 2: one feature vector per (query, candidate file). Everything is a table lookup or a dot product.

`mise x -- uv run ../007-ranking/features.py` (from experiments/bench) writes experiments/_cache/007/features.pkl.
"""
import math
import pickle
import re
from collections import Counter, defaultdict
from functools import lru_cache

from lab import B, CACHE, P, SEMBLE, TASKS, fuse, hits, load, np, penalty, score_query, topk

POOL = 128
WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*|[0-9]+")
CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+")
STOP = B._STOPWORDS | frozenset("this that into its their they there then than these those via using use used uses between when while "
                               "can could should would will may each any all some such own both other another per across without within".split())
SUFFIX = sorted("izations ization isation ations ation ators ator ments ment ings ing ers er ors or ies ied ions ion ives ive "
                "ables able als al es ed ly e s y".split(), key=len, reverse=True)
GENERIC = {"index", "mod", "main", "lib", "init", "__init__", "package", "default"}


@lru_cache(maxsize=None)
def stem(w):
    """Strip one suffix if 4 letters stay, then a left-over iz/at: serialize, serializer, serialization -> serial."""
    for s in SUFFIX:
        if w.endswith(s) and len(w) - len(s) >= 4 and not (s == "s" and w.endswith("ss")):
            w = w[: -len(s)]
            break
    if len(w) >= 6 and w.endswith(("iz", "at")):
        w = w[:-2]
    return w


@lru_cache(maxsize=1 << 20)
def split(token):
    """Identifier -> lowercase parts, no stemming."""
    return tuple(m.lower() for m in CAMEL.findall(token))


def norm(name):
    return name.lower().replace("_", "")


def stems(text):
    return [stem(p) for t in WORD.findall(text) for p in split(t)]


COMMENT = re.compile(r"^\s*(//|#(?!\s*(include|define|if|endif|else|pragma|undef|\[))|/?\*|--|;;|%|<!--|@doc|@moduledoc)")


def comment_mask(lines):
    """True for comment and docstring lines. shortcut: line prefixes and triple quotes, tree-sitter comment nodes in Rust."""
    out, quote = [], None
    for ln in lines:
        s = ln.strip()
        if quote:
            out.append(True)
            if quote in s:
                quote = None
            continue
        q = next((x for x in ('"""', "'''", "/*", "{-", "--[[") if x in s[:12]), None)
        if q:
            close = {"/*": "*/", "{-": "-}", "--[[": "]]"}.get(q, q)
            out.append(True)
            if close not in s[s.index(q) + len(q) :]:
                quote = close
            continue
        out.append(bool(COMMENT.match(ln)))
    return out


class Repo:
    """What a Rust index would hold: path tokens, definition names, and term postings per field."""

    def __init__(self, d):
        self.d = d
        self.files = list(d["files"])
        self.fid = {f: i for i, f in enumerate(self.files)}
        self.chunk_file = np.array([self.fid[c.file_path] for c in d["chunks"]])
        self.name, self.dirs, self.defs, self.lines, self.tf, self.ctf, self.sig = [], [], [], [], [], [], []
        self.df, self.pdf, self.ddf = Counter(), Counter(), Counter()  # files per term: anywhere, in the path, in definition names
        self.by_def = defaultdict(list)  # lowercased last name part -> [(file, def)]
        self.by_name = defaultdict(set)  # stemmed path token -> files
        for i, f in enumerate(self.files):
            _, text, defs = d["files"][f]
            parts = f.split("/")
            base = parts[-1].rsplit(".", 1)[0] if "." in parts[-1][1:] else parts[-1]
            dirs = parts[:-1]
            if base.lower() in GENERIC and dirs:
                base, dirs = dirs[-1], dirs[:-1]
            name = [stem(p) for t in WORD.findall(base) for p in split(t)]
            self.name.append(name)
            self.dirs.append([set(stems(x)) for x in dirs[-3:]][::-1])
            lines = text.split("\n")
            self.lines.append(len(lines))
            mask = comment_mask(lines)
            ct = Counter(stems("\n".join(l for l, m in zip(lines, mask) if m)))
            body = Counter(stems("\n".join(l for l, m in zip(lines, mask) if not m)))
            self.ctf.append(ct)
            self.tf.append(body)
            for t in set(ct) | set(body) | set(name):
                self.df[t] += 1
            for t in name:
                self.by_name[t].add(i)
            mine, sig = [], Counter()
            for n, kind, s, e, owner in defs:
                last = re.split(r"[.:\\]+", n)[-1]
                toks = [stem(p) for p in split(last)]
                mine.append((last, kind, s, e, toks, re.split(r"[.:\\]+", owner)[-1], n))
                self.by_def[norm(last)].append((i, len(mine) - 1))
                if kind in ("func", "type") and s <= len(lines):
                    sig.update(set(stems(lines[s - 1])))
            self.defs.append(mine)
            self.sig.append(sig)
            for t in set(name).union(*self.dirs[-1]):
                self.pdf[t] += 1
            for t in {t for x in mine if x[1] in ("func", "type") for t in x[4]}:
                self.ddf[t] += 1
        self.avg = np.mean([sum(t.values()) for t in self.tf]) or 1
        self.cavg = np.mean([sum(t.values()) for t in self.ctf]) or 1
        self.chunk_terms = {}
        self.imports = None

    def idf(self, t):
        n, df = len(self.files), self.df.get(t, 0)
        return math.log(1 + (n - df + 0.5) / (df + 0.5)) if df else 0.0

    def field_idf(self, t, df):
        """Terms that the field never holds keep the full weight in the denominator: they say the field misses them."""
        n, k = len(self.files), df.get(t, 0)
        return math.log(1 + (n - k + 0.5) / (k + 0.5)) if self.df.get(t) else 0.0

    def cterms(self, ci):
        if ci not in self.chunk_terms:
            c = self.d["chunks"][ci]
            self.chunk_terms[ci] = stems(c.content)
        return self.chunk_terms[ci]

    def neighbours(self, f):
        """One hop: files whose base name is a word on an import/use/include/require line of f."""
        if self.imports is None:
            self.imports, names = {}, defaultdict(set)
            for i, n in enumerate(self.files):
                names[re.sub(r"\.\w+$", "", n.rsplit("/", 1)[-1]).lower()].add(i)
            for i, n in enumerate(self.files):
                out = set()
                for ln in self.d["files"][n][1].split("\n"):
                    if re.match(r"\s*(import|from|use|using|require|include|#\s*include|pub use|export .* from|alias|const .*require|"
                                r"local .*require|const .*@import|pub const .*@import|source|\. )", ln) or "require(" in ln or "@import(" in ln:
                        for w in set(re.findall(r"[A-Za-z_][\w-]*", ln)):
                            hit = names.get(w.lower(), ())
                            if 0 < len(hit) <= 3:
                                out |= hit
                self.imports[i] = out - {i}
        return self.imports[f]


def parse_query(r, q):
    raw = WORD.findall(q)
    terms, seen = [], set()
    for t in raw:
        for p in split(t):
            if p in STOP or len(p) < 2:
                continue
            s = stem(p)
            if s not in seen:
                seen.add(s)
                terms.append((s, p))
    seq = [stem(p) for t in raw for p in split(t) if p not in STOP]
    idents = {t for t in raw if re.search(r"[a-z0-9][A-Z]|_|^[A-Z][a-z]+[A-Z]", t.strip("_")) or t.startswith("_")}
    return terms, seq, idents, raw


def prefix(a, b):
    short, long = (a, b) if len(a) < len(b) else (b, a)
    return len(short) >= 3 and long.startswith(short)


TEST_WORDS = re.compile(r"\b(tests?|testing|specs?|unit tests?|test suite|fixtures?|mocks?)\b", re.I)
DOC_WORDS = re.compile(r"\b(examples?|docs?|documentation|tutorial|sample|demo)\b", re.I)

NAMES = None


def featurize(repo_name):
    d = load(repo_name)
    r = Repo(d)
    out = []
    for qi, task in enumerate(TASKS[repo_name]):
        q = d["queries"][qi]
        symbol = B.is_symbol_query(q)
        terms, seq, idents, raw = parse_query(r, q)
        idf = {s: r.idf(s) for s, _ in terms}
        total = sum(idf.values()) or 1.0
        top_idf = math.log(1 + (len(r.files) - 0.5) / 1.5)
        pidf = {s: r.field_idf(s, r.pdf) for s, _ in terms}
        didf = {s: r.field_idf(s, r.ddf) for s, _ in terms}
        ptotal, dtotal = sum(pidf.values()) or 1.0, sum(didf.values()) or 1.0
        sp, de = d["sparse"][qi], d["dense"][qi]
        st, dt = topk(sp, POOL, True), topk(de, POOL)
        srank, drank = {c: i + 1 for i, c in enumerate(st)}, {c: i + 1 for i, c in enumerate(dt)}
        smax, dmax = max(float(sp[st[0]]), 1e-9) if st else 1.0, float(de[dt[0]])
        dmin = float(de[dt[-1]])
        fchunks = defaultdict(list)
        for c in dict.fromkeys(st + dt):
            fchunks[int(r.chunk_file[c])].append(c)
        pool50 = {int(r.chunk_file[c]) for c in st[:50] + dt[:50]}

        # exact definitions: whole-query symbol, its last part, code-looking words
        want = set(idents)
        if symbol:
            want |= {B._extract_symbol_name(q), q.strip()}
        want = {w for w in want if len(w) > 1}
        caps = {t for t in raw if t[0].isupper() and len(t) > 2 and t.lower() not in STOP} if not symbol else set()
        # ordered multi-word names: `retry delay` -> retryDelay, retry_delay, RetryDelay
        grams = {"".join(p for t in raw[i : i + n] for p in split(t)) for n in (2, 3, 4) for i in range(len(raw) - n + 1)
                 if not any(t.lower() in STOP for t in raw[i : i + n])}
        exact_hits, gram_hits, cap_hits = defaultdict(list), defaultdict(list), defaultdict(list)
        for w in want:
            for f, k in r.by_def.get(norm(w), ()):
                exact_hits[f].append((r.defs[f][k], r.defs[f][k][0] == w))
        for w in caps - want:
            for f, k in r.by_def.get(norm(w), ()):
                if r.defs[f][k][0] == w:
                    cap_hits[f].append(r.defs[f][k])
        for text in grams:
            for f, k in r.by_def.get(text, ()) if text not in {norm(w) for w in want} else ():
                gram_hits[f].append(r.defs[f][k])
        cands = set(fchunks) | set(exact_hits)
        fused = fuse(d, qi, SEMBLE)
        fsum = defaultdict(float)
        for c, s in fused.items():
            fsum[int(r.chunk_file[c])] += s
        fsmax = max(fsum.values()) if fsum else 1.0
        neigh = Counter()
        seeds = sorted(fsum, key=lambda f: -fsum[f])[:8]
        for f in seeds:
            for g in r.neighbours(f):
                neigh[g] += 1
        asks_test, asks_doc = bool(TEST_WORDS.search(q)), bool(DOC_WORDS.search(q))

        rows, info, dspans = [], [], {}
        for f in sorted(cands):
            cs = fchunks.get(f, [])
            path = r.files[f]
            x = {}
            s_sorted = sorted((float(sp[c]) / smax for c in cs), reverse=True)
            d_sorted = sorted((max(float(de[c]) - dmin, 0) / (dmax - dmin + 1e-9) for c in cs), reverse=True)
            x["sp_max"] = s_sorted[0] if cs else 0.0
            x["de_max"] = d_sorted[0] if cs else 0.0
            x["sp_rrf"] = max((61 / (60 + srank[c]) for c in cs if c in srank), default=0.0)
            x["de_rrf"] = max((61 / (60 + drank[c]) for c in cs if c in drank), default=0.0)
            x["sp_top"] = max((1 / srank[c] for c in cs if c in srank), default=0.0)
            x["de_top"] = max((1 / drank[c] for c in cs if c in drank), default=0.0)
            x["sp_sum3"] = sum(s_sorted[:3]) / 3
            x["de_sum3"] = sum(d_sorted[:3]) / 3
            x["coher"] = fsum.get(f, 0.0) / fsmax

            # path
            name = r.name[f]
            nset = set(name)
            dirs = r.dirs[f]
            hit = {s for s, _ in terms if s in nset}
            pre = {s for s, p in terms if s not in nset and any(prefix(s, n) or prefix(p, n) for n in nset)}
            x["name_cov"] = sum(idf[s] for s in hit) / total
            x["name_cov_pre"] = sum(idf[s] for s in pre) / total
            x["name_frac"] = len([n for n in nset if n in idf]) / max(len(nset), 1) if nset else 0.0
            x["name_full"] = float(bool(nset) and all(n in idf for n in nset))
            w_name = {n: math.log(1 + (len(r.files) - r.pdf[n] + 0.5) / (r.pdf[n] + 0.5)) for n in nset}
            x["p_cov"] = sum(pidf[s] for s in hit) / ptotal
            x["p_pre"] = sum(pidf[s] for s in pre) / ptotal
            x["p_frac"] = sum(w_name[n] for n in nset if n in idf) / (sum(w_name.values()) or 1)
            x["p_f1"] = 2 * x["p_cov"] * x["p_frac"] / (x["p_cov"] + x["p_frac"]) if hit else 0.0
            x["p_best"] = max((w_name[n] for n in nset if n in idf), default=0.0) / top_idf
            x["p_full"] = x["name_full"] * x["p_best"]
            x["p_miss"] = sum(w_name[n] for n in nset if n not in idf and not any(prefix(n, s) for s, _ in terms)) / top_idf / 3
            in_dir = [{s for s, _ in terms if s in ds} for ds in dirs]
            x["dir1_cov"] = sum(idf[s] for s in in_dir[0]) / total if in_dir else 0.0
            up = set().union(*in_dir[1:]) if len(in_dir) > 1 else set()
            x["dirs_cov"] = sum(idf[s] for s in up) / total
            x["name_seq"] = float(len(name) >= 2 and any(seq[i : i + len(name)] == name for i in range(len(seq))))
            x["name_first"] = float(bool(terms) and bool(nset) and next((s for s, _ in terms if idf[s] > 0), None) in nset)

            x["pd1_cov"] = sum(pidf[s] for s in in_dir[0] - hit) / ptotal if in_dir else 0.0
            x["pd_cov"] = sum(pidf[s] for s in up - hit) / ptotal
            # share of the query that path and name explain together
            x["p_all"] = sum(pidf[s] for s in hit | (in_dir[0] if in_dir else set()) | up) / ptotal

            # definitions
            defs = r.defs[f]
            best_t = best_f = 0.0
            covered = set()
            n_match = 0
            for last, kind, s0, e0, toks, owner, full in defs:
                ts = {t for t in toks if t in idf}
                if not ts:
                    continue
                w = sum(idf[t] for t in ts) / total
                v = w * len([t for t in toks if t in ts]) / len(toks)
                if kind in ("func", "type"):
                    covered |= ts
                    n_match += w
                if kind == "type":
                    best_t = max(best_t, v)
                elif kind == "func":
                    best_f = max(best_f, v)
            x["def_type"] = best_t
            x["def_func"] = best_f
            dvals = []
            for k in defs:
                got = {t for t in k[4] if t in idf}
                if k[1] in ("func", "type") and got:
                    g = sum(didf[t] for t in got)
                    dvals.append((g / dtotal * g / sum(didf.get(t) or r.field_idf(t, r.ddf) or 0.1 for t in set(k[4])), k[2]))
            x["d_best"] = max(dvals)[0] if dvals else 0.0
            dspans[f] = dvals
            x["d_cov"] = sum(didf[t] for t in covered) / dtotal
            x["def_cov"] = sum(idf[t] for t in covered) / total
            x["def_mass"] = math.log1p(n_match)
            x["sig_cov"] = sum(idf[s] for s, _ in terms if r.sig[f].get(s)) / total
            eh = exact_hits.get(f, [])
            size = max((h[0][3] - h[0][2] + 1 for h in eh if h[1]), default=0)
            x["ex_type"] = float(any(h[1] and h[0][1] == "type" for h in eh))
            x["ex_func"] = float(any(h[1] and h[0][1] == "func" for h in eh))
            x["ex_value"] = float(not x["ex_type"] and not x["ex_func"] and any(h[1] and h[0][1] in ("value", "decl") for h in eh))
            x["ex_nocase"] = float(bool(eh) and not any(h[1] for h in eh))
            x["ex_size"] = math.log1p(size) / 6 if eh else 0.0
            x["ex_name"] = float(any(w.lower().replace("_", "") in ("".join(split(re.sub(r"\.\w+$", "", path.rsplit("/", 1)[-1]))),) for w in want))
            x["cap_def"] = float(any(h[1] in ("type", "func") for h in cap_hits.get(f, ())))
            x["cap_name"] = float(any(w.lower() == re.sub(r"\.\w+$", "", path.rsplit("/", 1)[-1]).lower() for w in caps))
            x["cap_rare"] = max((r.field_idf(stem(split(h[0])[-1]), r.pdf) / top_idf for h in cap_hits.get(f, ()) if h[1] in ("type", "func")), default=0.0)
            x["gram_def"] = float(any(h[1] in ("type", "func") for h in gram_hits.get(f, ())))
            x["ident_use"] = sum(1 for w in want if w in d["files"][path][1]) / len(want) if want else 0.0

            # body, comments
            tf, ctf = r.tf[f], r.ctf[f]
            lb, lc = sum(tf.values()) / r.avg, sum(ctf.values()) / r.cavg
            x["bm_body"] = sum(idf[s] * (tf[s] * 2.2) / (tf[s] + 1.2 * (0.25 + 0.75 * lb)) for s, _ in terms if s in tf) / total / 2.2
            x["bm_com"] = sum(idf[s] * (ctf[s] * 2.2) / (ctf[s] + 1.2 * (0.25 + 0.75 * lc)) for s, _ in terms if s in ctf) / total / 2.2
            x["cov_file"] = sum(idf[s] for s, _ in terms if s in tf or s in ctf) / total
            best_cov = best_pair = 0.0
            for c in cs[:24]:
                toks = r.cterms(c)
                present = {t for t in toks if t in idf}
                cv = sum(idf[t] for t in present) / total
                best_cov = max(best_cov, cv)
                if cv > 0 and len(seq) > 1:
                    pairs = set(zip(toks, toks[1:]))
                    want_pairs = list(zip(seq, seq[1:]))
                    best_pair = max(best_pair, sum((idf.get(a, 0) + idf.get(b, 0)) for a, b in want_pairs if (a, b) in pairs)
                                    / (sum(idf.get(a, 0) + idf.get(b, 0) for a, b in want_pairs) or 1))
            x["cov_chunk"] = best_cov
            x["pair_chunk"] = best_pair

            # priors
            test = bool(P._TEST_FILE_RE.search(path) or P._TEST_DIR_RE.search(path) or re.search(r"(^|[/_.])(test|tests|testing|spec)s?([_./]|$)", path.lower()))
            x["is_test"] = float(test and not asks_test)
            x["is_test_asked"] = float(test and asks_test)
            x["is_reexport"] = float(path.rsplit("/", 1)[-1] in P._REEXPORT_FILENAMES)
            x["is_compat"] = float(bool(re.search(r"(^|/)(_?compat|legacy|deprecated|vendor|third_party|v[0-9]+-compat)(/|$)", path)))
            x["is_example"] = float(bool(P._EXAMPLES_DIR_RE.search(path)) and not asks_doc)
            x["is_dts"] = float(path.endswith(".d.ts"))
            x["is_gen"] = float(bool(re.search(r"generated|\.pb\.|\.min\.|_gen\.|\.g\.|locales?/", path)))
            x["is_barrel"] = float(not any(k[1] == "func" for k in defs) and r.lines[f] < 60)
            x["depth"] = path.count("/") / 5
            x["log_lines"] = math.log1p(r.lines[f]) / 8
            x["n_parts"] = len(name) / 4
            x["extra_parts"] = len([n for n in nset if n not in idf]) / 4
            x["indeg"] = 0.0  # filled below
            x["neigh"] = min(neigh[f], 4) / 4
            x["in50"] = float(f in pool50)
            rows.append(x)
            info.append(f)
        rel = []
        for f in info:
            h = [{"path": r.files[f], "start_line": None, "end_line": None}]
            rel.append([i for i, t in enumerate(task["targets"]) if score_query(h, [t], 1)[2]])
        global NAMES
        NAMES = NAMES or list(rows[0])
        out.append({
            "X": np.array([[x[n] for n in NAMES] for x in rows], dtype=np.float32), "files": info, "rel": rel, "symbol": symbol,
            "ident": bool(idents), "fchunks": {f: fchunks.get(f, []) for f in info},
            "exact": {f: [(h[0][2], h[0][3], h[0][1], h[1]) for h in v] for f, v in exact_hits.items()},
            "asks": (asks_test, asks_doc), "dspans": dspans,
        })
    indeg = Counter(g for f in range(len(r.files)) for g in r.neighbours(f))
    col = NAMES.index("indeg")
    for o in out:
        o["X"][:, col] = [math.log1p(indeg[f]) / 5 for f in o["files"]]
    return out


if __name__ == "__main__":
    import sys
    import time
    from concurrent.futures import ProcessPoolExecutor

    assert len({stem(w) for w in "serialize serializer serialization serializing serializers".split()}) == 1
    assert len({stem(w) for w in "route routes router routing".split()}) == 1 and stem("error") == stem("errors") == "error"
    assert split("getHTTPResponse") == ("get", "http", "response") and split("retry_delay") == split("retryDelay")
    t0 = time.time()
    repos = sorted(TASKS)
    with ProcessPoolExecutor(5) as ex:
        res = dict(zip(repos, ex.map(featurize, repos)))
    featurize("flask")
    with open(CACHE / "features.pkl", "wb") as fh:
        pickle.dump({"names": NAMES, "repos": res}, fh)
    print(f"{sum(len(v) for v in res.values())} queries, {np.mean([len(o['files']) for v in res.values() for o in v]):.0f} files per query, {len(NAMES)} features, {time.time() - t0:.0f}s")
