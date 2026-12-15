"""Stage 2: the candidates of recipe 017 with every feature that was tried, to _cache/020.

features.py dev 0 0 and dev 64 0: files_min and spread of build.Lab.candidates, tables in _cache/020/tab-<files_min>-<spread>
"""
import math
import pickle
import re
import sys
from collections import defaultdict
from multiprocessing import get_context
from pathlib import Path

import numpy as np
from build import Lab  # noqa: F401  the pickles name it
from common import CACHE, DEV, TEST, Slim, bench, r17, t3, t3dev
from r17 import ASKS_TEST, STOP, SYMBOL, TEST_FILE, TEST_PATH, UNPACK, WORD, embed, stems, unit
from semble.index.files import get_extensions
from semble.ranking import penalties as P
from semble.types import ContentType

GENERIC = {"index", "mod", "main", "lib", "init", "__init__", "package", "default"}
CODE, DOCS, CONF = (get_extensions([t]) for t in (ContentType.CODE, ContentType.DOCS, ContentType.CONFIG))
ASKS_DOC = re.compile(r"\b(examples?|docs?|documentation|tutorial|samples?|demo|readme|guides?|changelog)\b", re.I)
PERSON = re.compile(r"\b(I|we|my|our|should|must|may|why|guidelines?|conventions?|policy|difference)\b")
norm = lambda s: s.lower().replace("_", "").replace("-", "")  # noqa: E731


def kind(path):
    """code, docs, config or data, by extension alone"""
    e = Path(path).suffix.lower()
    return "code" if e in CODE else "docs" if e in DOCS or e in (".txt", ".rst") else "config" if e in CONF else "data"


def name_of(path):
    p = path.split("/")
    base = p[-1].rsplit(".", 1)[0] if "." in p[-1][1:] else p[-1]
    return p[-2] if base.lower() in GENERIC and len(p) > 1 else base


class Feats:
    def __init__(self, ix, files_min=0, per_file=0):
        self.pool = (files_min, per_file)
        self.ix, self.F = ix, len(ix.paths)
        self.kind = [kind(p) for p in ix.paths]
        self.name = [frozenset(s for w in WORD.findall(name_of(p)) for s in stems(w)) for p in ix.paths]
        self.joined = ["".join(s for w in WORD.findall(name_of(p)) for s in stems(w)) for p in ix.paths]
        self.dirs = [frozenset(s for w in WORD.findall(" ".join(Path(p).parent.parts[-2:])) for s in stems(w)) for p in ix.paths]
        self.ndf = defaultdict(int)
        for n in self.name:
            for s in n:
                self.ndf[s] += 1
        self.depth = np.array([p.count("/") for p in ix.paths])
        self.lines = [t.count("\n") + 1 for t in ix.texts]
        self.size = [len(t) for t in ix.texts]
        self.code_lines = sorted(n for n, k in zip(self.lines, self.kind) if k == "code")
        self.by_any = defaultdict(list)
        for f, ds in enumerate(ix.alldefs):
            for n, k, line in ds:
                self.by_any[norm(n)].append((f, n, k, line))
        words = [" ".join(w.lower() for x in WORD.findall(" ".join(p.rsplit(".", 1)[0].split("/")[-2:])) for w in r17.PART.findall(x)) for p in ix.paths]
        self.pv = np.vstack([embed(words[i:i + 2048]) for i in range(0, len(words), 2048)])

    def __call__(self, q):
        ix = self.ix
        c = ix.candidates(q, *self.pool)
        if c is None:
            return None
        files, score = c["files"], c["score"]
        words = WORD.findall(q)
        content = list(dict.fromkeys(s for w in words if w.lower() not in STOP for s in stems(w) if len(s) > 1))
        if ix.typos:
            content = list(dict.fromkeys(x[0] if (x := ix.correct(t)) else t for t in content))
        Q = set(content)
        allq = [s for w in words for s in stems(w)]
        pairs = {"".join(allq[i:i + n]) for n in (2, 3) for i in range(len(allq) - n + 1)}
        wanted = {w for w in words if re.search(r"[a-z0-9][A-Z]|_|^[A-Z][a-z]+[A-Z]", w.strip("_")) or w.startswith("_")}
        sym = bool(SYMBOL.match(q.strip()))
        if sym:
            wanted |= {q.strip(), re.split(r"::|\\|->|\.", q.strip())[-1]}
        one = len(words) <= 3 and not sym  # "formatter", "session": a bare name
        wanted = {w for w in wanted if len(w) > 1}
        loose = {norm(w) for w in wanted} | ({norm("".join(words))} if len(words) <= 2 else set())
        F = self.F
        idf = {t: ix.idf(t) for t in content}
        isum = sum(idf.values()) or 1.0
        known = {t for t in content if t in ix.post or t in ix.path_post}
        didf = lambda t: math.log(1 + (F - ix.ddf[t] + 0.5) / (ix.ddf[t] + 0.5)) if t in ix.ddf else math.log(2 * F + 2) if t in known else 0.0  # noqa: E731
        nidf = lambda t: math.log(1 + (F - self.ndf[t] + 0.5) / (self.ndf[t] + 0.5))  # noqa: E731
        dsum = sum(map(didf, content)) or 1.0
        smax = float(score.max())
        near = c["near"]
        sh = ix.shimmer(q, near)
        shm = float(sh.max()) or 1.0
        shf = defaultdict(list)
        for j, v in zip(near, sh):
            shf[int(ix.chunk_file[j])].append(float(v) / shm)
        pcos = self.pv[files] @ embed([q])[0]
        pcos = (pcos - pcos.min()) / max(float(pcos.max() - pcos.min()), 1e-6)
        fcos = unit(ix.vec[files].astype(np.float32)) @ embed([q])[0]
        has = {}  # chunk coverage: which terms each chunk has
        for t in content:
            if t in ix.post:
                has[t] = np.zeros(ix.n, bool)
                has[t][np.frombuffer(ix.post[t][0], np.int32)] = True
        asks_test, asks_doc, lowest = bool(ASKS_TEST.search(q)), bool(ASKS_DOC.search(q)), int(self.depth[files].min())
        med = float(np.median(self.depth))
        best = {f: float(score[ix.first[f]:ix.first[f + 1]].max()) for f in files}
        rank_bm = {f: i for i, f in enumerate(sorted(files, key=lambda f: -best[f]))}
        rank_sh = {f: i for i, f in enumerate(sorted(shf, key=lambda f: -max(shf[f])))}
        rank_fv = {files[i]: n for n, i in enumerate(np.argsort(-fcos, kind="stable"))}
        ideal = (r17.K1 + 1) * sum(g for _, g in c["weights"]) or 1.0
        alen = float(np.mean(ix.file_len)) or 1.0
        ft = {t: np.bincount(ix.chunk_file[np.frombuffer(ix.post[t][0], np.int32)], UNPACK[np.frombuffer(ix.post[t][1], np.uint8)], F) for t, _ in c["weights"] if t in ix.post}
        nmax = math.log1p(max(self.lines[f] for f in files))
        for f, row, cp, cf in zip(files, c["rows"], pcos, fcos):
            path, a, b = ix.paths[f], ix.first[f], ix.first[f + 1]
            s = np.sort(score[a:b])[::-1]
            name, dirs = self.name[f], self.dirs[f]
            un = {t for t in name if t not in Q and t not in pairs} if self.joined[f] not in pairs | Q else set()
            x = row
            x["bm_norm"], x["bm_sum3"], x["bm_decay"] = float(s[0]) / smax, float(s[:3].sum()) / 30, float((s[:8] * 0.5 ** np.arange(len(s[:8]))).sum()) / 20
            x["bm_hits"] = math.log1p(int((s > 0.5 * smax).sum()))
            x["sh_sum3"], x["sh_n"] = sum(sorted(shf[f], reverse=True)[:3]) / 3, len(shf[f]) / 8
            x["sh_decay"] = sum(v * 0.5 ** i for i, v in enumerate(sorted(shf[f], reverse=True)))/ 2
            x["bm_rr"], x["sh_rr"], x["fv_rr"] = 1 / (1 + rank_bm[f]), 1 / (1 + rank_sh[f]) if f in rank_sh else 0.0, 1 / (1 + rank_fv[f])
            x["rrf"] = 10 / (10 + rank_bm[f]) + (10 / (10 + rank_sh[f]) if f in rank_sh else 0) + 10 / (10 + rank_fv[f])
            for tag, b0, k0 in (("doc0", 0.0, 8), ("doc25", 0.25, 8), ("doc50", 0.5, 8), ("doc50k2", 0.5, 2), ("doc75", 0.75, 4)):
                z = 1 - b0 + b0 * ix.file_len[f] / alen
                x[tag] = sum(g * u / (u + k0) for t, g in c["weights"] if t in ft for u in (ft[t][f] / z,)) / ideal
            x["head_bm"], x["head2"] = float(score[a]) / smax, float(score[a:a + 3].max()) / smax
            x["bm_mean"] = float(score[a:b].mean()) / smax
            x["n_rel"] = math.log1p(self.lines[f]) / nmax
            x["path_vec"], x["file_cos"] = float(cp), float(cf)
            x["extra"] = len(un) / 4
            x["extra_raw"] = len(name - Q) / 4
            x["extra_frac"] = sum(map(nidf, un)) / (sum(map(nidf, name)) or 1)
            x["extra_any"] = float(bool(un))
            x["name_all"] = float(bool(name) and not un)
            x["name_cov"] = sum(idf[t] for t in content if t in name) / isum
            x["path_cov"] = sum(idf[t] for t in content if t in name or t in dirs) / isum
            qn = sum(nidf(t) for t in content if t in known) or 1.0  # the formula of def_name, with the file name as the definition
            g, nm = sum(nidf(t) for t in name if t in Q or t in pairs) if un != set() or name else 0.0, sum(map(nidf, name)) or 1.0
            if name and not un:
                g = nm
            x["name_prod"] = min(g / qn, 1) * g / nm
            x["name_sqrt"] = math.sqrt(min(g / qn, 1)) * g / nm
            x["name_dice"] = 2 * g / (qn + nm)
            x["extra_rel"] = (nm - g) / (nm - g + qn)
            dg = sum(didf(t) for t in name if t in known)
            x["name_as_def"] = max(x["def_name"], dg / dsum * dg / (sum(didf(t) or 0.1 for t in name) or 1))
            dn = dirs | name
            g2 = sum(nidf(t) for t in dn if t in Q)
            x["path_prod"] = min(g2 / qn, 1) * g2 / (sum(map(nidf, dn)) or 1)
            x["depth_frac"] = self.depth[f] / (self.depth.mean() + 1)
            x["size_cov"] = math.log1p(self.lines[f]) / 8 * sum(idf[t] for t in content if t in has and has[t][a:b].any()) / isum
            x["def_dens"] = math.log1p(len(ix.defs[f]) * x["def_name"]) / 4
            x["extra_dirs"] = len(dirs - Q) / 4
            cov = sum(has[t][a:b] * idf[t] for t in has) if has else np.zeros(b - a)
            x["cov_chunk"], x["cov_file"] = float(np.max(cov)) / isum, sum(idf[t] for t in content if (t in has and has[t][a:b].any()) or t in name or t in dirs) / isum
            got = {t for st, *_ in ix.defs[f] for t in st if t in Q}
            x["d_cov"] = sum(map(didf, got)) / dsum
            x["d_n"] = math.log1p(sum(1 for st, *_ in ix.defs[f] if st & Q)) / 4
            e = [(n, k) for w in loose for g, n, k, _ in self.by_any.get(w, ()) if g == f]
            for k in ("func", "type", "value"):
                x["ex_" + k] = float(any(n in wanted and kk == k for n, kk in e))
                x["exi_" + k] = float(any(n not in wanted and kk == k for n, kk in e))
            x["ex_any"] = max(x["ex_func"], x["ex_type"])
            stem = norm(Path(path).name.split(".")[0])
            x["stem_sym"] = float(stem in loose)  # the file is named after the symbol
            x["stem_def"] = float(stem in loose and bool(e))
            x["full_stem_sym"] = float(norm(Path(path).stem) in loose)
            x["depth"], x["depth_rel"], x["depth_med"] = self.depth[f] / 5, (self.depth[f] - lowest) / 5, (self.depth[f] - med) / 5
            x["n_lines"], x["n_defs"] = math.log1p(self.lines[f]) / 8, math.log1p(len(ix.defs[f])) / 5
            x["n_chunks"] = math.log1p(b - a) / 6
            x["short"] = float(self.lines[f] < 30)
            for k in ("docs", "config", "data"):
                x["is_" + k] = float(self.kind[f] == k)
            x["is_noncode"] = float(self.kind[f] != "code")
            x["is_md_rule"] = x["is_docs"] * (not asks_doc)
            x["is_header"] = float(path.endswith((".h", ".hpp", ".hh", ".d.ts", ".pyi")))
            x["is_reexport"] = float(path.rsplit("/", 1)[-1] in P._REEXPORT_FILENAMES)
            x["is_example"] = float(bool(re.search(r"(^|/)(_?examples?|docs?_src|samples?|demos?|benchmarks?|bench)(/|$)", path.lower())) and not asks_doc)
            x["is_compat"] = float(bool(re.search(r"(^|/)(_?compat|legacy|deprecated|vendor|third_party|v[0-9]+-compat)(/|$)", path)))
            x["is_gen"] = float(bool(re.search(r"generated|\.pb\.|_gen\.|\.g\.|(^|/)locales?/", path)))
            x["is_hidden"] = float(bool(re.search(r"(^|/)\.[^/.]", path)))
            x["test_any"] = float(bool(TEST_PATH.search(path.lower()) or TEST_FILE.search(path)))
            x["test_asked"] = x["test_any"] * asks_test
            x["is_meta"] = float(bool(re.search(r"(^|/)(CHANGELOG|CHANGES|HISTORY|NEWS|LICENSE|CONTRIBUTING|CODE_OF_CONDUCT|SECURITY|AUTHORS|ROADMAP|GOVERNANCE|PROJECT_CHARTER|AGENTS|CLAUDE|SKILL|COPILOT)[^/]*$", path, re.I)))
        c["gate"] = {"sym": sym, "one": one, "ident": bool(wanted), "prose": not wanted, "how": bool(re.match(r"\s*(how|where|what|which)\b", q, re.I)), "person": bool(PERSON.search(q)), "askdoc": asks_doc,
                     "short": len(Q) <= 2, "long": len(Q) >= 6,
                     "brief": min(max((9 - len(Q)) / 6, 0), 1), "b6": len(Q) <= 6, "b7": len(Q) <= 7, "b8": len(Q) <= 8, "inv": 4 / max(4, len(Q)), "n": len(Q), "isum": isum, "ideal": sum(g for _, g in c["weights"]), "smax": smax}
        return c


def shorten(ix, q, k=5):
    """The k content words with the highest idf, in their order: a brief query on the large repository."""
    ws = [w for w in WORD.findall(q) if w.lower() not in STOP and stems(w)]
    best = set(sorted(dict.fromkeys(ws), key=lambda w: -max(ix.idf(s) for s in stems(w)))[:k])
    return " ".join(dict.fromkeys(w for w in ws if w in best))


def one(a):
    name, tasks, out, pool = a
    ix = pickle.load((CACHE / "index" / f"{name.replace('t3short', 't3code')}.pkl").open("rb"))
    fe = Feats(ix, *pool)
    if name == "t3short":
        tasks = [t | {"query": shorten(ix, t["query"])} for t in tasks]
    s = Slim()
    s.paths, s.keep, s.n, s.nf = ix.paths, np.ones(len(ix.paths), bool), ix.n, len(ix.paths)
    s.file, s.start, s.end = ix.chunk_file, np.array([c[1] for c in ix.chunks]), np.array([c[2] for c in ix.chunks])
    s.c = Slim()
    s.c.tasks, s.c.name, s.c.langs, s.lines, s.kind = tasks, name.replace("t3short", "t3code"), ix.langs, fe.lines, fe.kind
    tables = []
    for t in tasks:
        c = fe(t["query"])
        chunks = []
        for f in c["files"]:
            a_, b_ = ix.first[f], ix.first[f + 1]
            v = c["score"][a_:b_] / c["score"][a_:b_].max()
            dx = np.zeros(b_ - a_)
            for line in c["exact"].get(f, ()):
                dx[(s.start[a_:b_] <= line) & (line <= s.end[a_:b_])] = 1
            top = np.argsort(-(v + dx), kind="stable")[:10]
            top = top[v[top] + dx[top] > 0]
            chunks.append({"id": a_ + top, "bm": v[top], "dx": dx[top]})
        names = list(c["rows"][0])
        tables.append({"files": c["files"], "names": names, "X": np.array([[r[k] for k in names] for r in c["rows"]], np.float32), "chunks": chunks, "gate": c["gate"]})
    pickle.dump((tables, s), (out / f"{name}.pkl").open("wb"), protocol=5)
    return name


if __name__ == "__main__":
    part = sys.argv[1]
    pool = tuple(map(int, sys.argv[2:4]))  # files_min, per_file
    out = CACHE / ("tab" + "".join(f"-{x}" for x in pool))
    out.mkdir(exist_ok=True)
    all_ = bench.load_tasks(bench.load_specs())
    jobs = [(r, [t for t in all_ if t["repo"] == r]) for r in (DEV if part == "dev" else TEST)]
    if part == "dev":
        jobs.insert(0, ("t3code", [{"repo": "t3code", "id": q["id"], "query": q["query"], "category": q["class"], "targets": q["relevant"]} for q in t3.load_queries()]))
        jobs.insert(1, ("t3short", [t for t in jobs[0][1] if t3dev(t["id"])]))
    with get_context("fork").Pool(4, maxtasksperchild=1) as p:
        for n in p.imap_unordered(one, [(*j, out, pool) for j in jobs]):
            print(n, end=" ", flush=True)
    print()
