//! Cuts a file into chunks of whole lines along its definitions: `final-pack200` of experiments/012-chunking, which has
//! the algorithm step by step. Chunks of a file do not overlap and cover every line that is not blank.

use tree_sitter::{Node, Tree};

/// Bytes of a chunk, with the line ends.
const MAX: usize = 750;
const MAX_MARKDOWN: usize = 500;
/// Definitions are joined with their neighbours up to this size.
const PACK: usize = 200;
/// Deeper indented text is cut by size alone: the header would grow with every level.
const MAX_INDENTS: usize = 100;

/// Rows count from 0, and `last` is part of the chunk.
#[derive(Debug, PartialEq)]
pub struct Chunk {
    pub first: usize,
    pub last: usize,
    /// What the chunk is in, and the kind and name of what it defines. Searched, but not shown.
    pub header: String,
}

pub struct Lines<'a> {
    text: &'a str,
    /// Where every line starts, and where one more would.
    starts: Vec<usize>,
}

impl<'a> Lines<'a> {
    pub fn new(text: &'a str) -> Self {
        let ends = text.bytes().enumerate().filter(|(_, b)| *b == b'\n').map(|(at, _)| at + 1);
        let mut starts: Vec<usize> = std::iter::once(0).chain(ends).collect();
        if starts.last() != Some(&text.len()) {
            starts.push(text.len() + 1);
        }
        Self { text, starts }
    }

    pub fn len(&self) -> usize {
        self.starts.len() - 1
    }

    /// Where the row starts.
    pub fn start(&self, row: usize) -> usize {
        self.starts[row]
    }

    fn line(&self, row: usize) -> &'a str {
        &self.text[self.starts[row]..self.starts[row + 1] - 1]
    }

    /// The text of the rows without the last line end.
    fn text(&self, first: usize, last: usize) -> &'a str {
        &self.text[self.starts[first]..self.starts[last + 1] - 1]
    }

    fn size(&self, first: usize, last: usize) -> usize {
        self.start(last + 1) - self.start(first)
    }

    fn is_blank(&self, row: usize) -> bool {
        self.line(row).trim().is_empty()
    }
}

/// `tree` is the syntax tree of the text, if its language has a grammar.
pub fn chunks(lines: &Lines, language: &str, tree: Option<&Tree>) -> Vec<Chunk> {
    if lines.text.trim().is_empty() {
        return Vec::new();
    }
    let mut chunks = match (language, tree) {
        ("markdown", _) => markdown(lines),
        ("css" | "yaml", _) | (_, None) => indented(lines),
        (_, Some(tree)) => code(lines, tree.root_node()),
    };
    chunks.retain(|chunk| !lines.text(chunk.first, chunk.last).trim().is_empty());
    chunks
}

/// The kind that a chunk shows for what it defines.
fn kind(node: Node, in_function: bool, source: &str) -> Option<&'static str> {
    Some(match node.kind() {
        "function_declaration"
        | "generator_function_declaration"
        | "function_definition"
        | "function_item"
        | "method_definition"
        | "method_declaration"
        | "constructor_declaration"
        | "init_declaration"
        | "method"
        | "singleton_method"
        | "function_signature"
        | "abstract_method_signature"
        | "macro_definition"
        | "preproc_function_def"
        | "test_declaration"
        | "function"
        | "create_function" => "function",
        // In C, `struct x *f;` uses the specifier as a plain type.
        "class_specifier" | "struct_specifier" | "union_specifier" | "enum_specifier"
            if node.child_by_field_name("body").is_none() =>
        {
            return None;
        }
        "class_declaration"
        | "abstract_class_declaration"
        | "class_definition"
        | "class_specifier"
        | "class"
        | "object_definition"
        | "object_declaration"
        | "companion_object"
        | "impl_item"
        | "instance"
        | "record_declaration" => "class",
        "interface_declaration" | "protocol_declaration" | "interface_type_definition" => "interface",
        "struct_item" | "struct_specifier" | "struct_declaration" | "union_item" | "union_specifier" | "data_type"
        | "newtype" => "struct",
        "enum_item" | "enum_declaration" | "enum_specifier" | "enum_definition" | "enum_type_definition" => "enum",
        "trait_item" | "trait_definition" | "trait_declaration" => "trait",
        "type_alias_declaration"
        | "type_item"
        | "type_declaration"
        | "type_definition"
        | "type_alias"
        | "typealias_declaration"
        | "type_synomym"
        | "type_synonym"
        | "object_type_definition"
        | "input_object_type_definition"
        | "union_type_definition"
        | "scalar_type_definition"
        | "create_table"
        | "create_view"
        | "create_index"
        | "create_trigger"
        | "operation_definition"
        | "fragment_definition" => "type",
        "mod_item" | "internal_module" | "module" | "namespace_definition" | "namespace_declaration" => "module",
        "lexical_declaration"
        | "variable_declaration"
        | "const_item"
        | "static_item"
        | "const_declaration"
        | "var_declaration"
        | "property_declaration"
        | "public_field_definition"
        | "val_definition" => {
            if in_function && node.end_position().row - node.start_position().row < 2 {
                return None;
            }
            let text = &source.as_bytes()[node.byte_range()];
            let head = &text[..text.len().min(400)];
            let has = |word: &[u8]| head.windows(word.len()).any(|window| window == word);
            if has(b"=>") || has(b"function") { "function" } else { "const" }
        }
        "call" => match &source[node.child(0)?.byte_range()] {
            "def" | "defp" | "defmacro" => "function",
            "defmodule" => "module",
            "defprotocol" => "interface",
            "defimpl" => "class",
            _ => return None,
        },
        _ => return None,
    })
}

/// Kind and name if the node defines something that is worth its own chunk.
fn definition(node: Node, in_function: bool, source: &str) -> Option<(&'static str, String)> {
    if !node.is_named() {
        return None;
    }
    if matches!(
        node.kind(),
        "export_statement" | "decorated_definition" | "template_declaration" | "ambient_declaration" | "statement"
    ) {
        let inner = node.child_by_field_name("declaration").or_else(|| node.child_by_field_name("definition"));
        return match inner {
            Some(inner) => definition(inner, in_function, source),
            None => node.named_children(&mut node.walk()).find_map(|child| definition(child, in_function, source)),
        };
    }
    let kind = kind(node, in_function, source)?;
    let name = if node.kind() == "call" {
        let arguments = node.named_child(1).map_or("", |arguments| &source[arguments.byte_range()]);
        let end = arguments.find(|c: char| !(c.is_alphanumeric() || "_.!?".contains(c))).unwrap_or(arguments.len());
        arguments[..end].to_owned()
    } else {
        name(node, source)
    };
    Some((kind, name))
}

fn name(mut node: Node, source: &str) -> String {
    let text = |node: Node| source[node.byte_range()].chars().take(80).collect();
    for _ in 0..6 {
        if let Some(name) = node.child_by_field_name("name") {
            return text(name);
        }
        let inner = ["declarator", "declaration", "definition"].iter().find_map(|name| node.child_by_field_name(name));
        if inner.is_none() && node.kind().contains("identifier") {
            return text(node);
        }
        let leads_to_name =
            |child: &Node| ["identifier", "declarator", "_spec", "name"].iter().any(|end| child.kind().ends_with(end));
        let Some(next) = inner.or_else(|| node.named_children(&mut node.walk()).find(leads_to_name)) else { break };
        node = next;
    }
    String::new()
}

/// The lines of a definition up to its body, without attributes, in at most 160 characters.
fn signature(lines: &Lines, first: usize, last: usize) -> String {
    let mut text = String::new();
    for row in first..=last.min(first + 8) {
        let line = lines.line(row).trim();
        if text.is_empty() && (line.starts_with('@') || line.starts_with("#[")) {
            continue;
        }
        if !text.is_empty() && !line.is_empty() {
            text.push(' ');
        }
        text.push_str(line);
        let ends = ["{", "=>", "=", ":"].iter().any(|end| line.ends_with(end));
        if ends || text.matches('(').count() <= text.matches(')').count() || text.chars().count() > 160 {
            break;
        }
    }
    cut(&text, 160).to_owned()
}

/// The first `count` characters.
fn cut(text: &str, count: usize) -> &str {
    text.char_indices().nth(count).map_or(text, |(end, _)| &text[..end])
}

/// A definition that is too big for one chunk.
struct Scope {
    parent: Option<usize>,
    signature: String,
}

/// Rows that stay together.
#[derive(Clone)]
struct Segment {
    first: usize,
    last: usize,
    /// The number of the scope that it is in.
    scope: Option<usize>,
    definition: Option<(&'static str, String)>,
    is_comment: bool,
    /// The scope whose first line this is.
    opens: Option<usize>,
}

fn code(lines: &Lines, root: Node) -> Vec<Chunk> {
    let mut scopes = Vec::new();
    let segments = pack(lines, glue(lines, fill(lines, flatten(lines, root, &mut scopes))));
    let chunk = |segment: Segment| {
        let start: Vec<&str> =
            (segment.first..=segment.last.min(segment.first + 12)).map(|row| lines.line(row).trim()).collect();
        let (start, mut header, mut scope) = (start.join(" "), Vec::new(), segment.scope);
        while let Some(Scope { parent, signature }) = scope.map(|scope| &scopes[scope]) {
            // A signature that the chunk has itself is not repeated.
            if !start.contains(cut(signature, 60)) {
                header.push(signature.clone());
            }
            scope = *parent;
        }
        header.reverse();
        if let Some((kind, name)) = segment.definition.filter(|(_, name)| !name.is_empty()) {
            header.push(format!("{kind} {name}"));
        }
        Chunk { first: segment.first, last: segment.last, header: header.join("\n").trim().to_owned() }
    };
    segments.into_iter().map(chunk).collect()
}

/// Nodes that fit a chunk, in order. A bigger one is replaced by its children, and becomes their scope if it is a
/// definition.
fn flatten(lines: &Lines, root: Node, scopes: &mut Vec<Scope>) -> Vec<Segment> {
    let mut segments = Vec::new();
    let mut stack = vec![(root, None, false)];
    while let Some((node, mut scope, mut in_function)) = stack.pop() {
        let (first, mut last) = (node.start_position().row, node.end_position().row);
        if node.end_position().column == 0 && last > first {
            last -= 1; // the node ends with its line end
        }
        let (first, last) = (first.min(lines.len() - 1), last.min(lines.len() - 1));
        let mut segment = Segment { first, last, scope, definition: None, is_comment: false, opens: None };
        let kind = node.kind();
        if node.is_named()
            && (kind.contains("comment")
                || kind.contains("attribute_item")
                || matches!(kind, "annotation" | "decorator" | "attribute_list"))
        {
            segments.push(Segment { is_comment: true, ..segment });
            continue;
        }
        let definition = definition(node, in_function, lines.text);
        if lines.size(first, last) <= MAX || node.child_count() == 0 {
            segments.push(Segment { definition, ..segment });
            continue;
        }
        if let Some((kind, _)) = &definition {
            let end = node.end_position().row.min(lines.len() - 1);
            let signature = signature(lines, first, end);
            // `export` and what it exports are one scope.
            if scope.is_none_or(|scope: usize| scopes[scope].signature != signature) {
                scopes.push(Scope { parent: scope, signature });
                scope = Some(scopes.len() - 1);
                in_function |= matches!(*kind, "function" | "const");
                (segment.last, segment.opens, segment.definition) = (first, scope, definition);
                segments.push(segment);
            }
        }
        let at = stack.len();
        stack.extend(node.children(&mut node.walk()).map(|child| (child, scope, in_function)));
        stack[at..].reverse();
    }
    segments
}

/// Adds the rows that no node covers.
fn fill(lines: &Lines, segments: Vec<Segment>) -> Vec<Segment> {
    let (mut filled, mut next) = (Vec::new(), 0);
    let gap = |filled: &mut Vec<Segment>, next: usize, end: usize, scope| {
        if (next..end).any(|row| !lines.is_blank(row)) {
            let (first, last) = (next, end - 1);
            filled.push(Segment { first, last, scope, definition: None, is_comment: false, opens: None });
        }
    };
    for segment in segments {
        gap(&mut filled, next, segment.first, segment.scope);
        next = next.max(segment.last + 1);
        filled.push(segment);
    }
    gap(&mut filled, next, lines.len(), None);
    filled
}

/// Whether the text only ends what is before it.
fn is_closer(text: &str) -> bool {
    let rest = text.trim_start_matches(|c: char| c.is_whitespace() || "])};,>".contains(c));
    let word = ["end", "fi", "done", "esac"].iter().find_map(|word| rest.strip_prefix(word));
    word.unwrap_or(rest).chars().all(|c| c.is_whitespace() || c == ';')
}

/// Joins what belongs together at any size: segments on one line, closing brackets, comments with what they are about.
fn glue(lines: &Lines, segments: Vec<Segment>) -> Vec<Segment> {
    let mut glued: Vec<Segment> = Vec::new();
    for segment in segments {
        let Some(previous) = glued.last_mut() else {
            glued.push(segment);
            continue;
        };
        if segment.first <= previous.last {
            if segment.last > previous.last {
                previous.last = segment.last;
                if previous.definition.is_none() {
                    previous.scope = segment.scope;
                }
            }
            previous.definition = previous.definition.take().or(segment.definition);
            previous.opens = segment.opens.or(previous.opens);
            previous.is_comment &= segment.is_comment;
        } else if !segment.is_comment && is_closer(lines.text(segment.first, segment.last)) {
            previous.last = segment.last;
        } else if previous.is_comment
            && segment.first == previous.last + 1
            && 2 * lines.size(previous.first, segment.last) <= 3 * MAX.max(lines.size(segment.first, segment.last))
        {
            *previous = Segment { first: previous.first, ..segment };
        } else {
            glued.push(segment);
        }
    }
    glued
}

/// Joins small neighbours, and cuts what the tree could not split.
fn pack(lines: &Lines, segments: Vec<Segment>) -> Vec<Segment> {
    let mut packed: Vec<Segment> = Vec::new();
    for mut segment in segments {
        if 2 * lines.size(segment.first, segment.last) > 3 * MAX {
            segment.opens = None;
            for (first, last) in windows(lines, segment.first, segment.last, MAX) {
                let definition = segment.definition.take();
                packed.push(Segment { first, last, definition, ..segment.clone() });
            }
            continue;
        }
        if let Some(previous) = packed.last_mut() {
            // The first line of a definition takes the statements that follow it.
            let is_opened = previous.opens.is_some() && previous.opens == segment.scope;
            let is_plain = segment.definition.is_none() && (is_opened || previous.definition.is_none());
            if (previous.scope == segment.scope || is_opened)
                && segment.opens.is_none()
                && lines.size(previous.first, segment.last) <= if is_plain { MAX } else { PACK }
            {
                previous.last = segment.last;
                previous.definition = previous.definition.take().or(segment.definition);
                continue;
            }
        }
        packed.push(segment);
    }
    packed
}

/// Cuts the rows at line ends into pieces of at most `max` bytes, if no line is longer.
fn windows(lines: &Lines, first: usize, last: usize, max: usize) -> Vec<(usize, usize)> {
    let (mut pieces, mut start) = (Vec::new(), first);
    for row in first + 1..=last {
        if lines.size(start, row) > max {
            pieces.push((start, row - 1));
            start = row;
        }
    }
    pieces.push((start, last));
    pieces
}

/// Joins neighbouring blocks with the same header, cuts long ones, and leaves out the blank lines around them.
fn join_blocks(lines: &Lines, blocks: Vec<(usize, usize, String)>, max: usize) -> Vec<Chunk> {
    let mut chunks: Vec<Chunk> = Vec::new();
    for (first, last, header) in blocks {
        let is_long = 2 * lines.size(first, last) > 3 * max;
        for (first, last) in if is_long { windows(lines, first, last, max) } else { vec![(first, last)] } {
            match chunks.last_mut() {
                Some(chunk) if chunk.header == header && lines.size(chunk.first, last) <= max => chunk.last = last,
                _ => chunks.push(Chunk { first, last, header: header.clone() }),
            }
        }
    }
    for chunk in &mut chunks {
        while chunk.first < chunk.last && lines.is_blank(chunk.first) {
            chunk.first += 1;
        }
        while chunk.last > chunk.first && lines.is_blank(chunk.last) {
            chunk.last -= 1;
        }
    }
    chunks
}

/// One chunk per section. A long section is cut at blank lines.
fn markdown(lines: &Lines) -> Vec<Chunk> {
    let mut chunks = Vec::new();
    let mut add = |first, last, header| chunks.extend(join_blocks(lines, vec![(first, last, header)], MAX_MARKDOWN));
    let mut path: Vec<(usize, &str)> = Vec::new();
    let shown = |path: &[(usize, &str)]| path.iter().map(|(_, title)| *title).collect::<Vec<_>>().join(" > ");
    let (mut fence, mut start, mut header): (Option<&str>, _, _) = (None, 0, String::new());
    for row in 0..lines.len() {
        let line = lines.line(row);
        if let Some(mark) = fence_mark(line) {
            fence = match fence {
                Some(open) if mark.starts_with(open) => None,
                open => open.or(Some(mark)),
            };
        } else if fence.is_some() {
        } else if let Some((level, title)) = heading(line) {
            // A heading without text stays with the next section.
            if (start..row).any(|row| !lines.is_blank(row) && !lines.line(row).starts_with('#')) {
                add(start, row - 1, std::mem::take(&mut header));
                start = row;
            }
            path.retain(|(above, _)| *above < level);
            header = shown(&path);
            path.push((level, title));
        } else if row > 0 && line.trim().is_empty() && 10 * lines.size(start, row) > 6 * MAX_MARKDOWN {
            add(start, row, std::mem::take(&mut header));
            // The rest of the section does not have the heading itself.
            (start, header) = (row + 1, shown(&path));
        }
    }
    if start < lines.len() {
        add(start, lines.len() - 1, header);
    }
    chunks
}

fn fence_mark(line: &str) -> Option<&str> {
    let line = line.trim_start();
    ['`', '~'].into_iter().find_map(|mark| {
        let mark = &line[..line.len() - line.trim_start_matches(mark).len()];
        (mark.len() >= 3).then_some(mark)
    })
}

fn heading(line: &str) -> Option<(usize, &str)> {
    let title = line.trim_start_matches('#');
    let level = line.len() - title.len();
    ((1..=6).contains(&level) && title.starts_with(char::is_whitespace)).then(|| (level, title.trim()))
}

/// Data and text without a grammar: blocks that start at the lowest indent. A long block is opened one level deeper.
fn indented(lines: &Lines) -> Vec<Chunk> {
    let indent = |row| {
        let line: &str = lines.line(row);
        let text = line.trim_start();
        (!text.is_empty()).then(|| line[..line.len() - text.len()].chars().count())
    };
    let indents: Vec<Option<usize>> = (0..lines.len()).map(indent).collect();
    let mut blocks = Vec::new();
    if !open_block(lines, &indents, (0, lines.len() - 1), "", 0, &mut blocks) {
        blocks = windows(lines, 0, lines.len() - 1, MAX).into_iter().map(|(a, b)| (a, b, String::new())).collect();
    }
    join_blocks(lines, blocks, MAX)
}

/// Returns whether the text is not too deep.
fn open_block(
    lines: &Lines,
    indents: &[Option<usize>],
    (first, last): (usize, usize),
    header: &str,
    depth: usize,
    blocks: &mut Vec<(usize, usize, String)>,
) -> bool {
    let Some(low) = indents[first..=last].iter().flatten().min().copied() else { return true };
    let starts: Vec<usize> =
        (first..=last).filter(|&row| indents[row] == Some(low) && !is_closer(lines.line(row))).collect();
    if starts.is_empty() {
        blocks.push((first, last, header.to_owned()));
        return true;
    }
    for (i, &start) in starts.iter().enumerate() {
        // What is before the first one is a part of it.
        let from = if i == 0 { first } else { start };
        let to = starts.get(i + 1).map_or(last, |next| next - 1);
        let inner = (from + 1..=to).find(|&row| indents[row].is_some_and(|indent| indent > low));
        let Some(inner) = inner.filter(|_| lines.size(from, to) > MAX) else {
            blocks.push((from, to, header.to_owned()));
            continue;
        };
        let key = cut(lines.line(start).trim(), 120);
        blocks.push((from, inner - 1, header.to_owned()));
        let below =
            if key.chars().count() > 1 { format!("{header}\n{key}").trim().to_owned() } else { header.to_owned() };
        if depth == MAX_INDENTS || !open_block(lines, indents, (inner, to), &below, depth + 1, blocks) {
            return false;
        }
    }
    true
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The reference opens the first hundred levels, and runs out of stack a few hundred levels later.
    #[test]
    fn deeply_indented_text_is_cut_by_size() {
        let text = (0..5000).map(|level| format!("{}level\n", " ".repeat(level % 1000))).collect::<Vec<_>>().concat();
        let chunks = chunks(&Lines::new(&text), "txt", None);
        assert!(chunks.iter().all(|chunk| chunk.header.is_empty()));
        assert!(chunks.windows(2).all(|pair| pair[0].last + 1 == pair[1].first));
        assert_eq!((chunks[0].first, chunks.last().unwrap().last), (0, 4999));
    }
}
