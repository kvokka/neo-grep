"""Stage 1: index every benchmark repo with semble's own objects and cache what a ranker can see.

Per repo: chunks, files, tree-sitter definitions, and the raw Shimmer and blink score of every chunk for every query.
Run from experiments/bench:  mise x -- uv run ../007-ranking/build.py [repo...]
"""
import pickle
import re
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "bench"))
from bench import load_specs, load_tasks, repo_dir  # noqa: E402
from semble import SembleIndex  # noqa: E402
from semble.chunking.core import _cached_get_parser  # noqa: E402

CACHE = HERE.parent / "_cache" / "007"

# A node is a definition if its type says so and it has a name. One rule for all grammars, plus the special cases below.
DEF_TYPE = re.compile(
    r"^(function|method|class|struct|enum|union|interface|trait|type|type_alias|alias|module|mod|namespace|object|"
    r"protocol|record|macro|constructor|const|static|property|var|variable|typealias|delegate|extension|func|data_type|"
    r"newtype|synonym|associatedtype|singleton_method|abstract_class|annotation_type|test|function_signature|given|val|"
    r"package_object|type_synomym|type_family|class_declaration|local_function|impl|field|enum_constant|enum_variant)?_?"
    r"(definition|declaration|declarator|item|specifier|spec|signature|statement|entry|method|module|class|function|newtype|data_type|"
    r"synonym|type_synomym|bind|variant|constant|assignment)$"
)
NAME_TYPE = re.compile(r"(identifier|name|constant|variable|word|type|operator|path|string)$|^(dot_index|method_index)")
CONTAINER = re.compile(r"class|struct|enum|union|interface|trait|type|module|mod_|namespace|object|protocol|record|data|newtype|impl|extension")
FUNC = re.compile(r"func|method|macro|constructor|fn|def|signature")
ELIXIR_DEF = {"def", "defp", "defmacro", "defmacrop", "defmodule", "defprotocol", "defimpl", "defguard", "defdelegate"}


def _leaf_name(node, src):
    """Descend through declarators to the identifier that is being declared."""
    for _ in range(8):
        inner = node.child_by_field_name("declarator") or node.child_by_field_name("name")
        if inner is None:
            break
        node = inner
    return src[node.start_byte : node.end_byte].decode("utf-8", "replace")


def definitions(language, src):
    """[(name, kind, start_line, end_line, container)], kind in {type, func, value, decl}; decl = prototype, no body."""
    parser = _cached_get_parser(language) if language else None
    if parser is None:
        return []
    out, stack = [], [(parser.parse(src).root_node, 0, "")]
    while stack:
        node, depth, owner = stack.pop()
        name = kind = None
        t = node.type
        if language == "elixir" and t == "call":
            target = node.child_by_field_name("target")
            word = src[target.start_byte : target.end_byte].decode("utf-8", "replace") if target else ""
            if word in ELIXIR_DEF and len(node.children) > 1:
                arg = node.children[1]
                text = src[arg.start_byte : arg.end_byte].decode("utf-8", "replace").lstrip("( ")
                m = re.match(r"[\w.!?]+", text)
                if m:
                    name, kind = m.group(), "type" if word in ("defmodule", "defprotocol", "defimpl") else "func"
        elif node.is_named and (DEF_TYPE.match(t) or t in ("class", "module", "function", "method", "newtype", "data_type")):
            field = node.child_by_field_name("name")
            if field is None and re.search(r"declar|defin", t) and "param" not in t:
                field = node.child_by_field_name("declarator")
            if field is None and t in ("impl_item", "assignment"):
                field = node.child_by_field_name("type" if t == "impl_item" else "left")
            if field is None and t == "variable_declaration":  # zig: const X = struct {..}
                field = next((c for c in node.children if c.type == "identifier"), None)
            if field is not None:
                name = _leaf_name(field, src)
                kind = "type" if CONTAINER.search(t) else "func" if FUNC.search(t) else "value"
                body = src[node.start_byte : node.end_byte]
                if t == "property_signature" or t in ("declaration", "field_declaration") and b"(" not in body:
                    kind = "value"
                if t == "function_declarator":
                    kind, name = "decl", None if owner.removeprefix("fn:") == name else name
                elif t in ("struct_specifier", "union_specifier", "enum_specifier", "class_specifier"):
                    name = name if node.child_by_field_name("body") else None  # `struct x *` is a use
                elif t == "declaration" and kind != "value":
                    name = None  # its declarator child is reported instead
                elif kind == "value":
                    if re.search(rb"=\s*(async\s+)?(function\b|\([^()]*\)\s*(:[^=]+)?=>|\w+\s*=>)", body[:300]):
                        kind = "func"
                    elif re.search(rb"=\s*(extern |packed )?(struct|enum|union|class|opaque)\b", body[:300]):
                        kind = "type"
        elif t == "assignment_expression" and language in ("javascript", "typescript", "tsx"):
            m = re.match(rb"([\w.$]+)\s*=\s*(async\s+)?(function\b|\([^()]*\)\s*=>|\w+\s*=>)", src[node.start_byte : node.start_byte + 300])
            if m:  # res.redirect = function () {...}
                name, kind = m.group(1).decode(), "func"
        elif t == "assignment_statement" and language == "lua":
            m = re.match(rb"([\w.:]+)\s*=\s*function\b", src[node.start_byte : node.start_byte + 200])
            if m:
                name, kind = m.group(1).decode(), "func"
        if name:
            name = re.split(r"[<(\s]", name.strip().strip("\"'"))[0]
            if 0 < len(name) <= 100:
                if not (kind == "value" and owner.startswith("fn:")):  # locals are not definitions
                    out.append((name, kind, node.start_point[0] + 1, node.end_point[0] + 1, owner.removeprefix("fn:")))
                if kind in ("type", "func"):
                    owner = ("fn:" if kind == "func" else "") + name
        if depth < 200:
            stack += [(c, depth + 1, owner) for c in reversed(node.children)]
    return out


def index_repo(root, queries):
    index = SembleIndex.from_path(root)
    sparse = np.stack([index._sparse_index.get_scores(q) for q in queries])
    dense = np.stack([1 - index._semantic_index._dist(index.model.encode([q]))[0] for q in queries]).astype(np.float32)
    files = list(dict.fromkeys(c.file_path for c in index.chunks))
    lang = {c.file_path: c.language for c in index.chunks}
    texts = {f: (root / f).read_bytes() for f in files}
    defs = {f: definitions(lang[f], texts[f]) for f in files}
    return {
        "chunks": [(c.file_path, c.start_line, c.end_line, c.content) for c in index.chunks],
        "files": {f: (lang[f], texts[f].decode("utf-8", "replace"), defs[f]) for f in files},
        "queries": queries, "sparse": sparse, "dense": dense,
        "semble": [[(h.chunk.file_path, h.chunk.start_line, h.chunk.end_line) for h in index.search(q, top_k=10)] for q in queries],
    }


def save(name, data):
    CACHE.mkdir(parents=True, exist_ok=True)
    with open(CACHE / f"{name}.pkl", "wb") as f:
        pickle.dump(data, f)
    defs = [x[2] for x in data["files"].values()]
    print(f"{name:<22} files={len(defs):<5} chunks={len(data['chunks']):<6} defs={sum(map(len, defs)):<6} "
          f"nodef_files={sum(not d for d in defs)}", flush=True)


def main():
    specs = load_specs()
    tasks = load_tasks(specs)
    for repo in sys.argv[1:] or sorted({t["repo"] for t in tasks}):
        save(repo, index_repo(repo_dir(specs[repo]), [t["query"] for t in tasks if t["repo"] == repo]))


if __name__ == "__main__":
    main()
