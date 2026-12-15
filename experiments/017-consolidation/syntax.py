"""Field of every character and the definitions of a file, from tree-sitter: 008's walk with 007's kinds. One extractor for both."""
import re

import numpy as np

CONTAINER = re.compile(r"class|struct|enum|union|interface|trait|type|module|mod_|namespace|object|protocol|record|data|newtype|impl|extension")
FUNC = re.compile(r"func|method|macro|constructor|fn|def|signature")


def kind_of(node, data):
    """func, type, value, decl (a prototype), or None for a mere use."""
    t, body = node.type, data[node.start_byte:node.start_byte + 300]
    if t == "call":  # Elixir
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
    """(per character 0 code, 1 name, 2 comment; [(name, kind, line)])"""
    from prep import classify  # 008: which nodes are definitions, names, comments and docstrings
    from semble.chunking.core import _cached_get_parser
    parser = _cached_get_parser(lang) if lang else None
    if parser is None:
        return np.zeros(len(text) + 1, np.uint8), []
    data = text.encode("utf-8")
    root = parser.parse(data).root_node
    cls, defs = classify(data, root)
    own = {}
    for s, e, ns, ne in defs:
        node = root.descendant_for_byte_range(s, e - 1 if e > s else e)
        while node.parent is not None and (node.start_byte, node.end_byte) != (s, e):
            node = node.parent
        while node.parent is not None and (node.parent.start_byte, node.parent.end_byte) == (s, e) and kind_of(node, data) == "value":
            node = node.parent
        k, name = kind_of(node, data), re.split(r"[.:\\]+", data[ns:ne].decode("utf-8", "replace").strip("\"'"))[-1]
        old = own.get(ns)
        if k and name and (old is None or (old[1] in ("value", "decl") and k in ("func", "type"))):
            own[ns] = (name, k, data.count(b"\n", 0, s) + 1)
    if len(data) != len(text):
        starts = np.flatnonzero((np.frombuffer(data, np.uint8) & 0xC0) != 0x80)
        cls = np.append(cls[starts], 0)
    return np.array([0, 1, 0, 2, 0], np.uint8)[cls], list(own.values())
