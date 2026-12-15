"""Symbol-aware chunker under test. One algorithm, every variant is a setting of Params.

Everything works on whole lines. A chunk is (start_line, end_line, header, body), 1-based and inclusive. Chunks never
overlap and cover every non-blank line. `header` is context that is indexed but not part of the returned lines.

1. flatten: walk the tree-sitter tree; a node of at most `max` bytes is one segment, a bigger one is replaced by its
   children. A definition that is opened this way becomes the scope of the segments inside it.
2. glue: segments that share a line are one segment; a comment or attribute joins the segment on the next line;
   a closing bracket joins the segment before it.
3. pack: neighbours in the same scope are joined while they fit: up to `max` bytes for plain statements, up to `pack`
   bytes when one of them is a definition. So definitions stay alone unless they are tiny.
4. header: the signatures of the enclosing definitions (they are not in the chunk itself).
"""

import re
from dataclasses import dataclass, replace

from semble.chunking.core import _cached_get_parser


@dataclass(frozen=True)
class Params:
    max: int = 1000  # largest chunk, bytes
    pack: int = 200  # tiny definitions are joined up to this size; `max` = ignore symbols when packing
    header: str = "sig"  # none | sig: enclosing signatures | sym: sig + "kind name" of the chunk's own definition
    comments: int = 0  # a comment block of at least this many bytes is its own chunk (0 = never)
    markdown: str = "heading"  # heading | tree (the code path)
    md_max: int = 0  # max for markdown (0 = max)
    data: str = "indent"  # indent: top-level key / indented block | tree (the code path)
    doc: bool = False  # header also repeats the first 200 bytes of the enclosing definition's doc comment


FUNCTION = set(
    "function_declaration generator_function_declaration function_definition function_item method_definition "
    "method_declaration constructor_declaration init_declaration method singleton_method function_signature "
    "abstract_method_signature macro_definition preproc_function_def test_declaration function create_function".split()
)
TYPE = {
    **dict.fromkeys("class_declaration abstract_class_declaration class_definition class_specifier class object_definition "
                    "object_declaration companion_object impl_item instance record_declaration".split(), "class"),
    **dict.fromkeys("interface_declaration protocol_declaration interface_type_definition".split(), "interface"),
    **dict.fromkeys("struct_item struct_specifier struct_declaration union_item union_specifier data_type newtype".split(), "struct"),
    **dict.fromkeys("enum_item enum_declaration enum_specifier enum_definition enum_type_definition".split(), "enum"),
    **dict.fromkeys("trait_item trait_definition trait_declaration".split(), "trait"),
    **dict.fromkeys("type_alias_declaration type_item type_declaration type_definition type_alias typealias_declaration "
                    "type_synomym object_type_definition input_object_type_definition union_type_definition scalar_type_definition "
                    "create_table create_view create_index create_trigger operation_definition fragment_definition".split(), "type"),
    **dict.fromkeys("mod_item internal_module module namespace_definition namespace_declaration".split(), "module"),
}
# Values are definitions at module or class level; inside a function only when they span 3+ lines.
VALUE = set("lexical_declaration variable_declaration const_item static_item const_declaration var_declaration "
            "property_declaration public_field_definition val_definition".split())
WRAPPER = set("export_statement decorated_definition template_declaration ambient_declaration statement".split())
COMMENT = re.compile(r"comment|attribute_item|^annotation$|^decorator$|^attribute_list$")
ELIXIR_DEF = {"def": "function", "defp": "function", "defmacro": "function", "defmodule": "module", "defprotocol": "interface", "defimpl": "class"}
CLOSER = re.compile(r"[\s\])};,>]*(end|fi|done|esac)?[\s;]*")
DATA = {"yaml", "json", "json5", "toml", "xml", "ini", "properties", "hocon", "css"}


@dataclass
class Scope:
    parent: "Scope | None"
    signature: str
    kind: str = ""
    name: str = ""
    doc: str = ""


@dataclass
class Seg:
    start: int  # 0-based rows, inclusive
    end: int
    scope: Scope | None
    define: tuple[str, str] | None = None  # (kind, name) when the segment is a whole definition or opens one
    comment: bool = False
    opens: Scope | None = None  # set on the first line of a definition that was too big for one segment


@dataclass
class Out:
    start_line: int
    end_line: int
    header: str
    body: str
    define: tuple[str, str] | None = None


def _name(node):
    for _ in range(6):
        n = node.child_by_field_name("name")
        if n is not None:
            return n.text.decode("utf-8", "replace")[:80]
        nxt = node.child_by_field_name("declarator") or node.child_by_field_name("declaration") or node.child_by_field_name("definition")
        if nxt is None:
            if "identifier" in node.type:
                return node.text.decode("utf-8", "replace")[:80]
            nxt = next((c for c in node.named_children if c.type.endswith(("identifier", "declarator", "_spec", "name"))), None)
        if nxt is None:
            return ""
        node = nxt
    return ""


def _definition(node, in_function):
    """(kind, name) when the node defines something worth its own chunk."""
    t = node.type
    if not node.is_named:
        return None
    if t in WRAPPER:
        inner = node.child_by_field_name("declaration") or node.child_by_field_name("definition")
        inner = inner or next((c for c in node.named_children if _definition(c, in_function)), None)
        return _definition(inner, in_function) if inner is not None else None
    if t in FUNCTION:
        return "function", _name(node)
    if t in TYPE:
        # C: `struct x *f;` uses the specifier as a plain type
        return None if t.endswith("_specifier") and node.child_by_field_name("body") is None else (TYPE[t], _name(node))
    if t in VALUE:
        rows = node.end_point[0] - node.start_point[0] + 1
        if in_function and rows < 3:
            return None
        head = node.text[:400]
        return "function" if b"=>" in head or b"function" in head else "const", _name(node)
    if t == "call" and node.children and (w := node.children[0].text.decode("utf-8", "replace")) in ELIXIR_DEF:
        args = node.named_children[1].text.decode("utf-8", "replace") if node.named_child_count > 1 else ""
        return ELIXIR_DEF[w], (re.match(r"[\w.!?]+", args) or [""])[0]
    return None


def _signature(node, lines):
    """Lines of the definition up to the start of its body, without attributes; at most 160 characters."""
    text = ""
    for row in range(node.start_point[0], min(node.end_point[0], node.start_point[0] + 8) + 1):
        line = lines[row].strip()
        if not text and line.startswith(("@", "#[")):
            continue
        text = f"{text} {line}".strip()
        if len(text) > 160 or line.endswith(("{", "=>", "=", ":")) or text.count("(") <= text.count(")"):
            break
    return text[:160]


def _flatten(root, lines, size, limit):
    segs: list[Seg] = []
    stack = [(root, None, False)]
    doc = ""
    while stack:
        node, scope, in_function = stack.pop()
        a, b = node.start_point[0], node.end_point[0]
        if node.end_point[1] == 0 and b > a:
            b -= 1  # the node ends with its newline
        a, b = min(a, len(lines) - 1), min(b, len(lines) - 1)
        define = _definition(node, in_function)
        if COMMENT.search(node.type) and node.is_named:
            doc = " ".join(x.strip(" \t/*#-") for x in lines[a : min(b, a + 6) + 1])[:200] if node.type.endswith("comment") else doc
            segs.append(Seg(a, b, scope, comment=True))
            continue
        if size(a, b) <= limit or not node.children:
            segs.append(Seg(a, b, scope, define))
            doc = ""
            continue
        if define and not (scope and scope.signature == (sig := _signature(node, lines))):  # export_statement wraps its declaration
            scope = Scope(scope, _signature(node, lines), *define, doc=doc)
            segs.append(Seg(a, a, scope.parent, define, opens=scope))  # the first line belongs to the outer scope, as a definition
            in_function = in_function or define[0] in ("function", "const")
        doc = ""
        stack.extend((c, scope, in_function) for c in reversed(node.children))
    return segs


def _fill(segs, lines):
    """Rows that no node covers (text that only a parent holds, grammar errors) become plain segments."""
    out, seen = [], -1
    for s in [*segs, Seg(len(lines), len(lines), None)]:
        if any(x.strip() for x in lines[seen + 1 : s.start]):
            out.append(Seg(seen + 1, s.start - 1, s.scope))
        seen = max(seen, s.end)
        out.append(s)
    return out[:-1]


def _glue(segs, lines, size, p):
    out: list[Seg] = []
    for s in segs:
        prev = out[-1] if out else None
        if prev is not None and s.start <= prev.end:  # shares a line
            if s.end > prev.end:
                prev.end = s.end
                prev.scope = s.scope if prev.define is None else prev.scope
            prev.define = prev.define or s.define
            prev.opens = s.opens or prev.opens
            prev.comment = prev.comment and s.comment
            continue
        if prev is not None and not s.comment and CLOSER.fullmatch("\n".join(lines[s.start : s.end + 1])):
            prev.end = s.end
            continue
        if prev is not None and prev.comment and s.start - prev.end <= 1:
            own = p.comments and size(prev.start, prev.end) >= p.comments and not s.comment
            if not own and size(prev.start, s.end) <= max(p.max, size(s.start, s.end)) * 1.5:
                prev.end, prev.define, prev.comment, prev.scope, prev.opens = s.end, s.define, s.comment, s.scope, s.opens
                continue
        out.append(replace(s))
    return out


def _split_long(a, b, size, limit):
    """Line windows for a segment the tree could not split (long strings, broken syntax)."""
    start = a
    for row in range(a, b + 1):
        if row > start and size(start, row) > limit:
            yield start, row - 1
            start = row
    yield start, b


def _pack(segs, size, p):
    out: list[Seg] = []
    for s in segs:
        if size(s.start, s.end) > p.max * 1.5:
            for i, (a, b) in enumerate(_split_long(s.start, s.end, size, p.max)):
                out.append(Seg(a, b, s.scope, s.define if i == 0 else None))
            continue
        prev = out[-1] if out else None
        # A chunk that opens a definition takes the statements that follow: signature and body start stay together.
        opened = prev is not None and prev.opens is not None and prev.opens is s.scope
        if prev is not None and (prev.scope is s.scope or opened) and s.opens is None:
            limit = p.max if s.define is None and (opened or prev.define is None) else p.pack
            own_comment = p.comments and (prev.comment or s.comment)
            if size(prev.start, s.end) <= limit and not own_comment:
                prev.end = s.end
                prev.define = prev.define or s.define
                continue
        out.append(replace(s))
    return out


def chunk_code(source, language, p):
    parser = _cached_get_parser(language)
    if parser is None:
        return chunk_indent(source, p)
    raw = source.encode("utf-8")
    root = parser.parse(raw).root_node
    lines, size = _lines(source)
    segs = _fill(_flatten(root, lines, size, p.max), lines)
    out = []
    for s in _pack(_glue(segs, lines, size, p), size, p):
        chain, scope = [], s.scope
        while scope is not None:
            # A signature that is inside the chunk is not repeated.
            if scope.signature[:60] not in " ".join(x.strip() for x in lines[s.start : min(s.end, s.start + 12) + 1]):
                chain.append(scope.signature + (f"\n{scope.doc}" if p.doc and scope.doc else ""))
            scope = scope.parent
        header = "\n".join(reversed(chain)) if p.header != "none" else ""
        if p.header == "sym" and s.define and s.define[1]:
            header += f"\n{s.define[0]} {s.define[1]}"
        out.append(Out(s.start + 1, s.end + 1, header.strip(), "\n".join(lines[s.start : s.end + 1]), s.define))
    return out


def _lines(source):
    lines = source.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    lines = lines or [""]
    total = [0]
    for x in lines:
        total.append(total[-1] + len(x.encode("utf-8")) + 1)
    return lines, lambda a, b: total[b + 1] - total[a]


def _blocks_to_chunks(blocks, lines, size, limit):
    """blocks: (start, end, header). Joins neighbours with the same header up to the limit and cuts long ones."""
    out = []
    for a, b, header in blocks:
        for a, b in _split_long(a, b, size, limit) if size(a, b) > limit * 1.5 else [(a, b)]:
            if out and out[-1][2] == header and size(out[-1][0], b) <= limit:
                out[-1][1] = b
            else:
                out.append([a, b, header])
    chunks = []
    for a, b, header in out:
        while a < b and not lines[a].strip():
            a += 1
        while b > a and not lines[b].strip():
            b -= 1
        chunks.append(Out(a + 1, b + 1, header, "\n".join(lines[a : b + 1])))
    return chunks


def chunk_markdown(source, p):
    """One chunk per heading section, headed by the heading path; a long section is cut at blank lines."""
    lines, size = _lines(source)
    limit = p.md_max or p.max
    path, blocks, fence, start, header, in_section = [], [], None, 0, "", False
    for i, line in enumerate(lines):
        if m := re.match(r"\s*(```+|~~~+)", line):
            fence = None if fence and m[1].startswith(fence) else fence or m[1]
        elif fence is None and (m := re.match(r"(#{1,6})\s+(.*)", line)):
            # A heading with no text under it stays with the next section.
            if i > start and any(x.strip() and not x.startswith("#") for x in lines[start:i]):
                blocks.append((start, i - 1, header))
                start = i
            path = [h for h in path if h[0] < len(m[1])] + [(len(m[1]), m[2].strip())]
            header = " > ".join(t for _, t in path[:-1])
            in_section = False
        elif fence is None and not line.strip() and in_section and size(start, i) > limit * 0.6:
            blocks.append((start, i, header))
            start, header = i + 1, " > ".join(t for _, t in path)  # a later part also carries its own heading
        in_section = True
    if start < len(lines):
        blocks.append((start, len(lines) - 1, header))
    out = []
    for a, b, h in blocks:  # sections are not joined with each other
        out += _blocks_to_chunks([(a, b, h if p.header != "none" else "")], lines, size, limit)
    return out


def chunk_indent(source, p):
    """Data and unknown files: blocks of lines that start at the lowest indent; a long block is opened one level deeper
    and its first line becomes the header. Small neighbours are joined up to `max`."""
    lines, size = _lines(source)
    indent = [len(x) - len(x.lstrip()) if x.strip() else None for x in lines]

    def walk(a, b, header):
        rows = [i for i in range(a, b + 1) if indent[i] is not None]
        if not rows:
            return
        low = min(indent[i] for i in rows)
        starts = [i for i in rows if indent[i] == low and not CLOSER.fullmatch(lines[i])]
        if not starts:
            yield a, b, header
            return
        for s, e in zip([a, *starts[1:]], [*(x - 1 for x in starts[1:]), b]):
            inner = [i for i in range(s + 1, e + 1) if indent[i] is not None and indent[i] > low]
            if size(s, e) <= p.max or not inner:
                yield s, e, header
            else:
                key = lines[starts[0] if s == a else s].strip()[:120]
                yield s, inner[0] - 1, header
                yield from walk(inner[0], e, f"{header}\n{key}".strip() if len(key) > 1 else header)

    blocks = list(walk(0, len(lines) - 1, ""))
    if p.header == "none":
        blocks = [(a, b, "") for a, b, _ in blocks]
    return _blocks_to_chunks(blocks, lines, size, p.max)


def chunk_file(source, language, p):
    if not source.strip():
        return []
    if language == "markdown" and p.markdown == "heading":
        chunks = chunk_markdown(source, p)
    elif language is None or (language in DATA and p.data == "indent"):
        chunks = chunk_indent(source, p)
    else:
        chunks = chunk_code(source, language, p)
    return [c for c in chunks if c.body.strip()]


def _selftest():
    ts = '''import a from "a";
import b from "b";

/** Adds. */
export function add(x: number, y: number) {
  return x + y;
}

export class Box<T> {
  private v = 1;
  // opens it
  open(key: string) {
    const first = key;
%s
    return first;
  }
  close() { return 2; }
}
export const LIMIT = 5;
''' % "\n".join(f"    step{i}(first, {i});" for i in range(30))
    p = Params(max=300, pack=60)
    chunks = chunk_file(ts, "typescript", p)
    for c in chunks:
        print(f"--- {c.start_line}-{c.end_line} [{c.header!r}] {c.define}")
    covered = [n for c in chunks for n in range(c.start_line, c.end_line + 1)]
    assert len(covered) == len(set(covered)), "overlap"
    assert {i for i, x in enumerate(ts.split("\n"), 1) if x.strip()} <= set(covered), "a line is lost"
    add = next(c for c in chunks if c.define == ("function", "add"))
    assert (add.start_line, add.end_line) == (4, 7)  # with its doc comment, without the imports
    tail = next(c for c in chunks if "step29" in c.body)
    head = next(c for c in chunks if "const first" in c.body)
    assert head.start_line == 11 and head.header == "export class Box<T> {"  # comment, signature and body start together
    assert tail.header == "export class Box<T> {\nopen(key: string) {", tail.header
    md = "# A\n\n## B\ntext\n\n### C\nmore\n```sh\n# not a heading\n```\n## D\nx\n"
    got = [(c.start_line, c.end_line, c.header) for c in chunk_file(md, "markdown", p)]
    assert got == [(1, 4, "A"), (6, 10, "A > B"), (11, 12, "A")], got
    yml = "name: x\njobs:\n" + "".join(f"  job{i}:\n    run: {'y' * 80}\n    if: z\n" for i in range(6))
    got = chunk_file(yml, "yaml", p)
    assert got[-1].header == "jobs:" and got[0].start_line == 1 and got[-1].end_line == 20, got
    print("selftest ok")


if __name__ == "__main__":
    _selftest()
