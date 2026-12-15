"""Stage 1: cache per corpus. One token stream per file, the cuts of every chunker, and what semble's two models say.

Run from experiments/bench:
  mise x -- uv run ../017-consolidation/build.py semble              # 63 repos, 4 processes
  flock ../_cache/heavy.lock mise x -- uv run ../017-consolidation/build.py t3code
Writes _cache/017/<corpus>.pkl. File kinds: code, docs, config as semble sorts them, data = json and every other text file.
"""
import json
import pickle
import re
import sys
import time
from multiprocessing import get_context
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
EXP = HERE.parent
for p in ("bench", "012-chunking", "008-lexical", "007-ranking"):
    sys.path.append(str(EXP / p))
sys.path.insert(0, str(EXP / "bench"))
import bench  # noqa: E402
import t3  # noqa: E402

CACHE = EXP / "_cache" / "017"
DEPTH = 500
TOKEN = re.compile(r"\w+")
CONTAINER = re.compile(r"class|struct|enum|union|interface|trait|type|module|mod_|namespace|object|protocol|record|data|newtype|impl|extension")
FUNC = re.compile(r"func|method|macro|constructor|fn|def|signature")
CUTS = {  # chunker -> settings of 012's chunker; None = semble's own
    "semble": None, "sym750-pack0": dict(max=750, pack=0, header="sym"), "sym750": dict(max=750, header="sym"),
    "final200": dict(max=750, header="sym", md_max=500), "final500": dict(max=500, header="sym", md_max=500), "final1000": dict(max=1000, header="sym", md_max=500),
    "sym1000": dict(max=1000, header="sym"), "sym1500": dict(max=1500, header="sym"), "sym500": dict(max=500, header="sym"),
}


def own_kind(node, data):
    """007's kinds on 008's definitions, so that one extractor can serve both: func, type, value, or None for a mere use."""
    t, body = node.type, data[node.start_byte:node.start_byte + 300]
    if t == "call":
        return "type" if body.startswith((b"defmodule", b"defprotocol", b"defimpl")) else "func"
    if t in ("struct_specifier", "union_specifier", "enum_specifier", "class_specifier") and node.child_by_field_name("body") is None:
        return None
    if t == "function_declarator":
        p = node.parent
        while p is not None and p.type.endswith("declarator"):
            p = p.parent
        return "func" if p is not None and p.type == "function_definition" else "decl"
    if CONTAINER.search(t) and "variable" not in t:
        return "type"
    if FUNC.search(t):
        return "func"
    if re.search(rb"=\s*(async\s+)?(function\b|\([^()]*\)\s*(:[^=]+)?=>|\w+\s*=>)", body):
        return "func"
    if re.search(rb"=\s*(extern |packed )?(struct|enum|union|class|opaque)\b", body):
        return "type"
    return "value"


def syntax(text, lang):
    """(class per char, 008's definitions as (name, kind, line), 007's definitions as (name, kind, line))"""
    from build_007 import definitions
    from prep import classify
    from semble.chunking.core import _cached_get_parser
    parser = _cached_get_parser(lang) if lang else None
    if parser is None:
        return np.zeros(len(text) + 1, np.uint8), [], []
    data = text.encode("utf-8")
    root = parser.parse(data).root_node
    cls, defs = classify(data, root)
    own = {}
    for s, e, ns, ne in defs:
        node = root.descendant_for_byte_range(s, e - 1 if e > s else e)
        while node.parent is not None and (node.start_byte, node.end_byte) != (s, e):
            node = node.parent
        while node.parent is not None and (node.parent.start_byte, node.parent.end_byte) == (s, e) and own_kind(node, data) == "value":
            node = node.parent
        k = own_kind(node, data)
        name = re.split(r"[.:\\]+", data[ns:ne].decode("utf-8", "replace").strip("\"'"))[-1]
        if k and name:
            old = own.get(ns)
            if old is None or (old[1] in ("value", "decl") and k in ("func", "type")):
                own[ns] = (name, k, data.count(b"\n", 0, s) + 1)
    if len(data) != len(text):
        starts = np.flatnonzero((np.frombuffer(data, np.uint8) & 0xC0) != 0x80)
        cls = np.append(cls[starts], 0)
    return cls, list(own.values()), [(re.split(r"[.:\\]+", n)[-1], k, s) for n, k, s, _, _ in definitions(lang, data)]


def collect(root):
    """[(path, language, kind, text)]: semble's walk for code, docs and config; git's list for the other text files."""
    from semble.index.file_walker import walk_files
    from semble.index.files import _CODE_LANGUAGES, _CONFIG_LANGUAGES, _DOC_LANGUAGES, detect_language, get_extensions
    from semble.types import ContentType
    from lab012 import wide_files
    kinds = dict.fromkeys(_CODE_LANGUAGES, "code") | dict.fromkeys(_DOC_LANGUAGES, "docs") | dict.fromkeys(_CONFIG_LANGUAGES, "config")
    out, seen = [], set()
    for src in (walk_files(root, get_extensions(tuple(ContentType))), wide_files(root, None)):
        for p in src:
            rel = str(p.relative_to(root))
            lang = detect_language(p)
            if rel in seen or p.stat().st_size > 1_000_000:
                continue
            seen.add(rel)
            text = p.read_text(encoding="utf-8", errors="replace")
            if text.strip():
                out.append((rel, lang, kinds.get(lang, "data"), text))
    return sorted(out)


def cut(text, lang, rel, params):
    """[(char offset of the first char, start line, end line, header)]"""
    if params is None:
        from semble.chunking import chunk_source
        out, pos = [], 0
        for c in chunk_source(text, rel, lang):
            pos = text.index(c.content, pos)
            out.append((pos, c.start_line, c.end_line, "", c.content))
            pos += len(c.content)
        return out
    from chunker import Params, _lines, _split_long, chunk_file
    nl = [0] + [m.end() for m in re.finditer("\n", text)]
    p = Params(**params)
    try:
        return [(nl[c.start_line - 1], c.start_line, c.end_line, c.header, c.body) for c in chunk_file(text, lang, p)]
    except RecursionError:  # 012's chunk_indent nests one call per indent level or per sibling: plain line windows instead
        print("too deep:", rel, flush=True)
        lines, size = _lines(text)
        return [(nl[a], a + 1, b + 1, "", "\n".join(lines[a:b + 1])) for a, b in _split_long(0, len(lines) - 1, size, p.max) if any(x.strip() for x in lines[a:b + 1])]


def words(text):  # 007's words, for the path vector
    import features
    return " ".join(p for t in features.WORD.findall(text) for p in features.split(t))


def unit(m):
    return m / np.maximum(np.linalg.norm(m, axis=1, keepdims=True), 1e-9)


def top(s, k, mask, positive):
    ids = np.flatnonzero(mask & (s > 0) if positive else mask)
    o = ids[np.lexsort((ids, -s[ids]))][:k]
    return o.astype(np.int32), s[o].astype(np.float32)


def cut_all(files, cn):
    params = CUTS[cn]
    rows = [(fi, *c) for fi, (rel, lang, _, text) in enumerate(files) for c in cut(text, lang, rel, params)]
    heads = {}
    return rows, {"file": np.array([r[0] for r in rows], np.int32), "pos": np.array([r[1] for r in rows], np.int32),
                  "start": np.array([r[2] for r in rows], np.int32), "end": np.array([r[3] for r in rows], np.int32),
                  "head": [heads.setdefault(r[4], len(heads)) for r in rows], "heads": list(heads)}


def build(name, root, tasks):
    out = CACHE / f"{name}.pkl"
    if out.exists():  # only the cuts that are new in CUTS
        d = pickle.load(out.open("rb"))
        new = [c for c in CUTS if c not in d["cuts"]]
        for cn in new:
            d["cuts"][cn] = cut_all(d["files"], cn)[1]
        if new:
            pickle.dump(d, out.open("wb"), protocol=5)
        return f"cached {name}, added {new}"
    t0 = time.time()
    from semble.index.dense import load_model
    from semble.index.sparse import enrich_for_sparse
    from semble.index.sparse_index import load_sparse_model
    from semble.types import Chunk
    files = collect(root)
    vocab, tok, cls, pos, fstart = {}, [], [], [], [0]
    own, old = [], []
    for rel, lang, _, text in files:
        c, d8, d7 = syntax(text, lang)
        own.append(d8), old.append(d7)
        for m in TOKEN.finditer(text):
            tok.append(vocab.setdefault(m.group(), len(vocab)))
            cls.append(c[m.start()])
            pos.append(m.start())
        fstart.append(len(tok))
    cuts, texts = {}, None
    for cn in CUTS:
        rows, cuts[cn] = cut_all(files, cn)
        if cn == "semble":
            texts = [r[5] for r in rows]
    # semble's models on semble's chunks, over all kinds and over code alone (neither model knows corpus statistics)
    cf, queries = cuts["semble"]["file"], [t["query"] for t in tasks]
    code = np.array([f[2] == "code" for f in files])[cf]
    everything = np.ones(len(cf), bool)
    semantic = np.array([f[2] != "data" for f in files])[cf]  # semble --content all
    model, _ = load_model()
    sparse = load_sparse_model()
    qv = unit(np.array(model.encode(queries), np.float32))
    cv = np.vstack([unit(np.array(model.encode(texts[i:i + 4096], max_length=None), np.float32)) for i in range(0, len(texts), 4096)])
    fv = np.zeros((len(files), cv.shape[1]), np.float32)
    np.add.at(fv, cf, cv)
    pv = unit(np.array(model.encode([words("/".join(re.sub(r"\.\w+$", "", f[0]).split("/")[-2:])) or "x" for f in files]), np.float32))
    views = {"all": everything, "code": code, "semble-all": semantic}
    dense = {v: [] for v in views}
    for q in qv:
        s = cv @ q
        for v, m in views.items():
            dense[v].append(top(s, DEPTH, m, False))
    paths = [f[0] for f in files]
    enriched = [enrich_for_sparse(Chunk(content=x, file_path=paths[f], start_line=1, end_line=1)) for x, f in zip(texts, cf)]
    qs = [sparse.encode_query(q, max_length=None).reshape(1, -1) for q in queries]
    score = np.hstack([np.stack([np.asarray((m @ q.T).todense()).ravel() for q in qs])
                       for i in range(0, len(enriched), 8192) for m in [sparse.encode_document(enriched[i:i + 8192], max_length=None)]])
    shimmer = {v: [top(s, DEPTH, m, True) for s in score] for v, m in views.items()}
    tz = model.tokenizer
    ids = [np.unique(np.array(e.ids, np.uint32)).astype(np.uint16) for i in range(0, len(texts), 4096) for e in tz.encode_batch_fast(texts[i:i + 4096], add_special_tokens=False)]
    pickle.dump({"name": name, "files": files, "tasks": tasks, "vocab": list(vocab), "tok": np.array(tok, np.int32), "cls": np.array(cls, np.uint8),
                 "pos": np.array(pos, np.int32), "fstart": np.array(fstart, np.int64), "own": own, "old": old, "cuts": cuts, "fv": unit(fv), "pv": pv, "qv": qv,
                 "dense": dense, "shimmer": shimmer, "blink": (np.concatenate(ids), np.concatenate([[0], np.cumsum([len(x) for x in ids])]))},
                out.open("wb"), protocol=5)
    kinds = {k: sum(f[2] == k for f in files) for k in ("code", "docs", "config", "data")}
    return f"{name}: {kinds} chunks {({k: len(v['file']) for k, v in cuts.items()})} defs {sum(map(len, own))}/{sum(map(len, old))} {time.time() - t0:.0f}s"


def t3_tasks():
    return [{"repo": "t3code", "id": q["id"], "query": q["query"], "category": q["class"], "targets": q["relevant"]} for q in t3.load_queries()]


def work(repo):
    if repo == "t3code":
        return build(repo, t3.FAIR, t3_tasks())
    specs = bench.load_specs()
    return build(repo, bench.repo_dir(specs[repo]), [t for t in bench.load_tasks(specs) if t["repo"] == repo])


def _alias():
    """007/build.py and 012/lab.py share names with files here and in 008."""
    import importlib.util
    for alias, path in (("build_007", "007-ranking/build.py"), ("lab012", "012-chunking/lab.py"), ("features", None)):
        if path is None:  # only the word splitting of 007/features.py, whose import needs the whole 007 cache
            import types
            m = types.ModuleType("features")
            src = (EXP / "007-ranking/features.py").read_text()
            exec(re.search(r"^WORD = .*?(?=^STOP)", src, re.M | re.S)[0], m.__dict__ | {"re": re}, m.__dict__)
            m.split = lambda t: tuple(x.lower() for x in m.CAMEL.findall(t))
        else:
            s = importlib.util.spec_from_file_location(alias, EXP / path)
            m = importlib.util.module_from_spec(s)
            sys.modules[alias] = m
            s.loader.exec_module(m)
        sys.modules[alias] = m


_alias()
if __name__ == "__main__":
    CACHE.mkdir(parents=True, exist_ok=True)
    todo = sys.argv[1:]
    if todo == ["semble"]:
        todo = sorted({t["repo"] for t in bench.load_tasks(bench.load_specs())})
    if len(todo) == 1:
        print(work(todo[0]))
    else:
        with get_context("spawn").Pool(4, maxtasksperchild=4) as p:
            for line in p.imap_unordered(work, todo):
                print(line, flush=True)
