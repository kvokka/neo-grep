"""Build the lab cache: per repo, semble's chunks, dense top-128, Shimmer top-128 and raw tokens with a syntactic class.

Run from experiments/bench:  HF_HUB_OFFLINE=1 mise x -- uv run python ../008-lexical/prep.py [repo ...]
Writes experiments/_cache/008/<repo>.pkl. Everything later (lab.py) starts from these files.
"""
import json
import pickle
import re
import sys
from collections import Counter
from multiprocessing import get_context
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "bench"))
import bench  # noqa: E402

CACHE = HERE.parent / "_cache" / "008"
TOKEN = re.compile(r"\w+")
BODY, NAME, SIG, COMMENT, STRING = range(5)  # token classes; the path and the enclosing scope are separate lists

# A definition = a named node whose type contains a definition word and no exclusion word, and that has a name.
DEF = re.compile(r"function|method|class|struct|union|enum|trait|interface|type_alias|type_spec|type_decl|type_def|"
                 r"type_item|type_syn|module|mod_item|namespace|macro|protocol|object_d|record|constructor|extension|"
                 r"const_item|static_item|preproc_def|data_type|newtype|subroutine|property_d|const_spec|"
                 r"signature|variable_decl|assignment_statement|lexical|test_decl|container")
NOT_DEF = re.compile(r"param|argument|call|expression|access|reference|import|body|modifier|list|comment|"
                     r"pattern|_type$|^type$|^function$_|literal|invocation|using")
VAR = re.compile(r"variable|property|assignment|lexical|const_spec")
FUNC = re.compile(r"function|method|constructor")
IDENT = re.compile(r"identifier$|^constant$|^name$|^word$|^variable$|^alias$")
ELIXIR = {b"def", b"defp", b"defmodule", b"defmacro", b"defmacrop", b"defstruct", b"defprotocol", b"defimpl", b"defguard"}


def name_node(n):
    """The identifier node that a definition names, or None."""
    c = n.child_by_field_name("name")
    d = None if c else n.child_by_field_name("declarator")
    while d is not None:  # C family: the name is at the end of a declarator chain
        c, d = d, d.child_by_field_name("declarator")
    if c is None:
        c = next((x for x in n.named_children[:4] if IDENT.search(x.type)), None)
    return c if c is not None and c.end_byte - c.start_byte <= 120 else None


def classify(data, root):
    """Return (class per byte, [(start, end, name_start, name_end)] of definitions)."""
    cls = np.zeros(len(data) + 1, np.uint8)
    defs, late = [], []
    stack = [(root, False)]
    while stack:
        n, in_func = stack.pop()
        t = n.type
        if n.is_named and n.child_count:
            hit = None
            if t == "call" and n.children[0].type == "identifier" and n.children[0].text in ELIXIR and n.child_count > 1:
                a = n.children[1]
                while a.named_child_count and a.type != "alias":
                    a = a.named_children[0]
                hit = a
            elif DEF.search(t) and not NOT_DEF.search(t) and not (in_func and VAR.search(t)):
                hit = name_node(n)
            if hit is not None:
                b = n.child_by_field_name("body")
                if b is None or b.start_byte <= hit.start_byte:
                    nl = data.find(b"\n", hit.end_byte)
                    end = n.end_byte if nl < 0 else min(nl, n.end_byte)
                else:
                    end = b.start_byte
                cls[n.start_byte:end] = SIG
                defs.append((n.start_byte, n.end_byte, hit.start_byte, hit.end_byte))
                late.append((hit.start_byte, hit.end_byte, NAME))
            if FUNC.search(t) and "type" not in t:
                in_func = True
        if "heading" in t and n.is_named and n.child_count:  # Markdown: a heading names its section
            late.append((n.start_byte, n.end_byte, NAME))
            continue
        if "comment" in t or "haddock" in t:
            late.append((n.start_byte, n.end_byte, COMMENT))
            continue
        if "string" in t and n.is_named:
            # Python docstring: the first expression of a block or a module
            p = n.parent
            doc = t == "string" and p is not None and p.type == "expression_statement" and p.prev_named_sibling is None
            if t == "string" and p is not None and p.type == "arguments" and p.parent.type == "call":  # Elixir @doc "..."
                doc = p.parent.children[0].text in (b"doc", b"moduledoc", b"typedoc") and p.parent.parent.type == "unary_operator"
            late.append((n.start_byte, n.end_byte, COMMENT if doc else STRING))
            if doc:
                continue
        stack.extend((c, in_func) for c in n.children)
    late.sort(key=lambda x: x[2] == NAME)  # names win
    for s, e, c in late:
        cls[s:e] = c
    return cls, defs


def file_tokens(text, language):
    """Return char class array and definitions as char offsets."""
    from semble.chunking.core import _cached_get_parser
    parser = _cached_get_parser(language) if language else None
    if parser is None:
        return np.zeros(len(text) + 1, np.uint8), []
    data = text.encode("utf-8")
    cls, defs = classify(data, parser.parse(data).root_node)
    if len(data) != len(text):
        raw = np.frombuffer(data, np.uint8)
        starts = np.flatnonzero((raw & 0xC0) != 0x80)  # byte offset of each char
        cls = np.append(cls[starts], 0)
        defs = [tuple(int(v) for v in np.searchsorted(starts, d)) for d in defs]
    return cls, defs


def build(repo):
    out = CACHE / f"{repo}.pkl"
    if out.exists():
        return f"cached {repo}"
    from semble import SembleIndex
    from semble.index.files import detect_language, read_file_text
    from semble.search import _search_semantic
    from semble.types import ContentType
    specs = bench.load_specs()
    if repo == "t3code":  # second check: the 005 queries; the export is made as 007-ranking/t3code.py says
        root, content = CACHE.parent / "007" / "t3code", tuple(ContentType)
        tasks = [{"repo": repo, "query": q["query"], "category": q["class"], "targets": q["relevant"]}
                 for q in map(json.loads, (HERE.parent / "005-t3code-evalset" / "queries.jsonl").open())]
    else:
        root, content = bench.repo_dir(specs[repo]), ContentType.CODE
        tasks = [t for t in bench.load_tasks(specs) if t["repo"] == repo]
    ix = SembleIndex.from_path(root, content=content)
    chunks = ix.chunks
    vocab, names_per_lang = {}, Counter()
    rows, toks, clss = [], [], []
    scope = [[] for _ in chunks]
    by_file = {}
    for i, c in enumerate(chunks):
        by_file.setdefault(c.file_path, []).append(i)
    for path, ids in by_file.items():
        text = read_file_text(root / path)
        pos, starts = 0, []
        for i in ids:
            pos = text.index(chunks[i].content, pos)
            starts.append(pos)
            pos += len(chunks[i].content)
        cls, defs = file_tokens(text, detect_language(root / path))
        names_per_lang[chunks[ids[0]].language] += len(defs)
        for m in TOKEN.finditer(text):
            s = m.start()
            j = np.searchsorted(starts, s, "right") - 1 if len(starts) > 1 else 0
            rows.append(ids[max(j, 0)])
            toks.append(vocab.setdefault(m.group(), len(vocab)))
            clss.append(cls[s])
        for s, e, ns, ne in defs:  # names of definitions that started in an earlier chunk and still run
            a, b = np.searchsorted(starts, s, "right"), np.searchsorted(starts, e, "left")
            for j in range(a, b):
                scope[ids[j]] += [vocab.setdefault(t, len(vocab)) for t in TOKEN.findall(text[ns:ne])]
    key = np.unique(np.array([rows, clss, toks], np.int64), axis=1, return_counts=True)
    ident = {id(c): i for i, c in enumerate(chunks)}
    dense, shimmer = [], []
    for t in tasks:
        r = _search_semantic(t["query"], ix.model, ix._semantic_index, chunks, min(128, len(chunks)), None)
        dense.append([(ident[id(x.chunk)], x.score) for x in r])
        s = ix._sparse_index.get_scores(t["query"])
        top = np.argsort(-s, kind="stable")[:128]
        shimmer.append([(int(i), float(s[i])) for i in top if s[i] > 0])
    shimmer_postings = np.diff(ix._sparse_index._offsets)
    pickle.dump({"repo": repo, "chunks": chunks, "vocab": list(vocab), "tf": (key[0].astype(np.int32), key[1].astype(np.int32)),
                 "scope": scope, "tasks": tasks, "dense": dense, "shimmer": shimmer, "shimmer_df": shimmer_postings},
                out.open("wb"), protocol=5)
    return f"{repo}: {len(chunks)} chunks, {len(vocab)} raw tokens, defs {dict(names_per_lang)}"


if __name__ == "__main__":
    CACHE.mkdir(parents=True, exist_ok=True)
    repos = sys.argv[1:] or sorted({t["repo"] for t in bench.load_tasks(bench.load_specs())})
    with get_context("spawn").Pool(min(4, len(repos)), maxtasksperchild=4) as p:
        for line in p.imap_unordered(build, repos):
            print(line, flush=True)
