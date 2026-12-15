#!/usr/bin/env python3
"""What the grammars prove about tokens, from the grammar.json files in the cargo registry.

1. The node kinds of JavaScript, TypeScript and TSX with a token that every production of the kind contains: the
   source of KIND_TOKENS in src/astquery.rs. A kind is listed when all three grammars that have it agree.
2. The unnamed nodes of all grammars whose text can differ from their kind, so that the kind proves no text.

Usage: cargo fetch && python3 kind_tokens.py
"""
import glob
import json
import os

REGISTRY = os.path.expanduser("~/.cargo/registry/src/*/tree-sitter-*/**/src/grammar.json")
WRAPPERS = {"TOKEN", "IMMEDIATE_TOKEN", "PREC", "PREC_LEFT", "PREC_RIGHT", "PREC_DYNAMIC", "FIELD", "RESERVED"}
ALL = None  # the set of all tokens: the start value of the greatest fixed point


def either(sets):
    out = ALL
    for s in sets:
        if s is not ALL:
            out = s if out is ALL else out & s
    return out


def both(sets):
    sets = list(sets)
    return ALL if any(s is ALL for s in sets) else frozenset().union(*sets)


def analyse(grammar):
    rules = grammar["rules"]
    tokens = dict.fromkeys(rules, ALL)

    def of(node):
        match node["type"]:
            case "STRING":
                return frozenset([node["value"]])
            case "PATTERN" | "BLANK" | "REPEAT":  # REPEAT can be empty
                return frozenset()
            case "SYMBOL":  # an external token has no rule
                return tokens.get(node["name"], frozenset())
            case "SEQ":
                return both(map(of, node["members"]))
            case "CHOICE":
                return either(map(of, node["members"]))
            case "ALIAS" | "REPEAT1":
                return of(node["content"])
            case kind if kind in WRAPPERS:
                return of(node["content"])
            case kind:
                raise ValueError(kind)

    changed = True
    while changed:
        new = {name: of(rule) for name, rule in rules.items()}
        changed, tokens = new != tokens, new

    kinds = {name: [tokens[name]] for name in rules if not name.startswith("_")}
    renamed = set()

    def walk(node):
        if isinstance(node, list):
            for child in node:
                walk(child)
        elif isinstance(node, dict):
            if node.get("type") == "ALIAS" and node["named"]:
                kinds.setdefault(node["value"], []).append(of(node["content"]))
            elif node.get("type") == "ALIAS":
                content = node["content"]
                while content["type"] in WRAPPERS:
                    content = content["content"]
                if content != {"type": "STRING", "value": node["value"]}:
                    renamed.add((node["value"], json.dumps(content)))
            for child in node.values():
                walk(child)

    walk(list(rules.values()))
    return {kind: either(sets) for kind, sets in kinds.items()}, renamed


ecma = []
print("## unnamed nodes whose text can differ from the kind")
for path in sorted(glob.glob(REGISTRY, recursive=True)):
    kinds, renamed = analyse(json.load(open(path)))
    name = path.split("/registry/src/")[1].split("/", 1)[1]
    if "javascript" in name or "typescript" in name:
        ecma.append(kinds)
    for kind, content in sorted(renamed):
        if len(kind) > 1:
            print(f"{name.split('/src/')[0]}\t{kind}\t{content[:100]}")
print("## kinds of JavaScript, TypeScript and TSX with a mandatory token")
for kind in sorted(set().union(*ecma)):
    found = either(kinds[kind] for kinds in ecma if kind in kinds) or ()
    if found := sorted(t for t in found if len(t) > 1):
        print(f"{kind}\t{' '.join(found)}")
