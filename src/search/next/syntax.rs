//! What a syntax tree says about the words of a file: which are names of definitions, which are comments. The rules go
//! by the names that grammars give to their nodes, not by language (experiments/008-lexical/prep.py and
//! experiments/017-consolidation/syntax.py).

use std::ops::Range;
use std::sync::LazyLock;

use regex::bytes::Regex;
use tree_sitter::{Node, Tree};

/// A node of such a kind defines what it names.
const DEFINES: &str = "function method class struct union enum trait interface type_alias type_spec type_decl type_def \
    type_item type_syn module mod_item namespace macro protocol object_d record constructor extension const_item \
    static_item preproc_def data_type newtype subroutine property_d const_spec signature variable_decl \
    assignment_statement lexical test_decl container";
const DEFINES_NOT: &str = "param argument call expression access reference import body modifier list comment pattern \
    literal invocation using";
/// Inside a function these are details.
const VARIABLE: &str = "variable property assignment lexical const_spec";
const FUNCTION: &str = "function method constructor";
const TYPE: &str = "class struct enum union interface trait type module mod_ namespace object protocol record data \
    newtype impl extension";
const CALLABLE: &str = "func method macro constructor fn def signature";
const ELIXIR: [&str; 9] =
    ["def", "defp", "defmodule", "defmacro", "defmacrop", "defstruct", "defprotocol", "defimpl", "defguard"];
/// A longer name is a mistake of the parser.
const MAX_NAME: usize = 120;
/// How far to look for the value of a variable.
const VALUE_BYTES: usize = 300;

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Field {
    Name,
    Comment,
    Code,
}

/// A function or a type.
#[derive(Debug, PartialEq)]
pub struct Definition {
    pub name: String,
    /// Counted from 1.
    pub line: u32,
}

#[derive(Default)]
pub struct Syntax {
    pub definitions: Vec<Definition>,
    /// Byte ranges. A name inside a comment is a name.
    names: Vec<Range<usize>>,
    comments: Vec<Range<usize>>,
}

impl Syntax {
    pub fn of(tree: &Tree, source: &str) -> Self {
        let mut syntax = Self::default();
        let mut cursor = tree.walk();
        // The nodes around the current one, and whether they are in a function.
        let mut path: Vec<(Node, bool)> = Vec::new();
        // Where the names of the definitions start.
        let mut named = std::collections::HashSet::new();
        loop {
            let node = cursor.node();
            let in_function = path.last().is_some_and(|(_, in_function)| *in_function);
            path.push((node, in_function));
            if syntax.visit(&mut path, &mut named, source) && cursor.goto_first_child() {
                continue;
            }
            path.pop();
            while !cursor.goto_next_sibling() {
                if !cursor.goto_parent() {
                    syntax.names.sort_unstable_by_key(|range| range.start);
                    syntax.comments.sort_unstable_by_key(|range| range.start);
                    return syntax;
                }
                path.pop();
            }
        }
    }

    /// Looks at the last node of `path`. Returns whether to look at its children.
    fn visit(
        &mut self,
        path: &mut Vec<(Node<'_>, bool)>,
        named: &mut std::collections::HashSet<usize>,
        source: &str,
    ) -> bool {
        let Some(&(node, in_function)) = path.last() else { return false };
        let kind = node.kind();
        let has_children = node.child_count() > 0;
        if node.is_named() && has_children {
            if let Some(name) = defined_name(node, in_function, source) {
                self.names.push(name.byte_range());
                if !named.contains(&name.start_byte()) && defines_function_or_type(path, source) {
                    let text = source[name.byte_range()].trim_matches(['"', '\'']);
                    let text = text.rsplit(['.', ':', '\\']).next().unwrap_or(text);
                    if !text.is_empty() {
                        named.insert(name.start_byte());
                        let line = u32::try_from(node.start_position().row + 1).unwrap_or(u32::MAX);
                        self.definitions.push(Definition { name: text.to_owned(), line });
                    }
                }
            }
            if has(kind, FUNCTION)
                && !kind.contains("type")
                && let Some((_, in_function)) = path.last_mut()
            {
                *in_function = true;
            }
            if kind.contains("heading") {
                self.names.push(node.byte_range());
                return false;
            }
        }
        if kind.contains("comment") || kind.contains("haddock") || kind == "string" && is_docstring(path, source) {
            self.comments.push(node.byte_range());
            return false;
        }
        has_children
    }

    /// A function that gives the field of a byte. It must be asked in ascending order.
    pub fn fields(&self) -> impl FnMut(usize) -> Field + '_ {
        let mut within = [(&self.names, 0, 0), (&self.comments, 0, 0)];
        move |at| {
            for ((ranges, next, end), field) in within.iter_mut().zip([Field::Name, Field::Comment]) {
                while let Some(range) = ranges.get(*next).filter(|range| range.start <= at) {
                    *end = range.end.max(*end);
                    *next += 1;
                }
                if at < *end {
                    return field;
                }
            }
            Field::Code
        }
    }
}

/// Whether one of `words` is in the name of the node kind.
fn has(kind: &str, words: &str) -> bool {
    words.split(' ').any(|word| kind.contains(word))
}

/// The node that a definition is named by.
fn defined_name<'a>(node: Node<'a>, in_function: bool, source: &str) -> Option<Node<'a>> {
    let kind = node.kind();
    if kind == "call" {
        let (word, mut name) = (node.child(0)?, node.child(1)?);
        if word.kind() != "identifier" || !ELIXIR.contains(&&source[word.byte_range()]) {
            return None;
        }
        while name.kind() != "alias"
            && let Some(inner) = name.named_child(0)
        {
            name = inner;
        }
        return Some(name);
    }
    if !has(kind, DEFINES)
        || has(kind, DEFINES_NOT)
        || kind.ends_with("_type")
        || kind == "type"
        || in_function && has(kind, VARIABLE)
    {
        return None;
    }
    let name = node.child_by_field_name("name").or_else(|| {
        // In C the name is at the end of a chain.
        std::iter::successors(node.child_by_field_name("declarator"), |inner| inner.child_by_field_name("declarator"))
            .last()
    });
    let is_identifier = |node: &Node| {
        node.kind().ends_with("identifier")
            || matches!(node.kind(), "constant" | "name" | "word" | "variable" | "alias")
    };
    name.or_else(|| node.named_children(&mut node.walk()).take(4).find(is_identifier))
        .filter(|name| name.byte_range().len() <= MAX_NAME)
}

#[derive(PartialEq)]
enum Kind {
    FunctionOrType,
    Value,
    /// A prototype, or a mere use.
    Other,
}

/// Whether the definition at the end of `path` is a function or a type. Several nodes can have the same text, and the
/// innermost one that is more than a value tells.
fn defines_function_or_type(path: &mut Vec<(Node<'_>, bool)>, source: &str) -> bool {
    let depth = path.len();
    let Some(&(mut node, _)) = path.last() else { return false };
    let range = node.byte_range();
    while let Some(child) = node.children(&mut node.walk()).find(|child| child.end_byte() > range.start)
        && child.byte_range() == range
    {
        path.push((child, false));
        node = child;
    }
    let mut at = path.len() - 1;
    let kind = loop {
        let kind = kind_of(path, at, source);
        if kind == Kind::Value && at > 0 && path[at - 1].0.byte_range() == range {
            at -= 1;
        } else {
            break kind;
        }
    };
    path.truncate(depth);
    kind == Kind::FunctionOrType
}

fn kind_of(path: &[(Node, bool)], at: usize, source: &str) -> Kind {
    static VALUES: LazyLock<Regex> = LazyLock::new(|| {
        let function = r"(async\s+)?(function\b|\([^()]*\)\s*(:[^=]+)?=>|\w+\s*=>)";
        let type_ = r"(extern |packed )?(struct|enum|union|class|opaque)\b";
        Regex::new(&format!(r"(?-u)=\s*({function}|{type_})")).expect("a valid pattern")
    });
    let node = path[at].0;
    let kind = node.kind();
    let is_use = matches!(kind, "struct_specifier" | "union_specifier" | "enum_specifier" | "class_specifier")
        && node.child_by_field_name("body").is_none();
    let is_prototype = || {
        let outer = path[..at].iter().rev().map(|(node, _)| node.kind()).find(|kind| !kind.ends_with("declarator"));
        outer != Some("function_definition")
    };
    if is_use || kind == "function_declarator" && is_prototype() {
        return Kind::Other;
    }
    let text = &source.as_bytes()[node.start_byte()..source.len().min(node.start_byte() + VALUE_BYTES)];
    if kind == "call" || has(kind, TYPE) && !kind.contains("variable") || has(kind, CALLABLE) || VALUES.is_match(text) {
        Kind::FunctionOrType
    } else {
        Kind::Value
    }
}

/// The first expression of a block or a module in Python, or the argument of `@doc` in Elixir.
fn is_docstring(path: &[(Node, bool)], source: &str) -> bool {
    let outer = |n: usize| path.len().checked_sub(n + 1).map(|at| path[at].0);
    let Some(parent) = outer(1) else { return false };
    match parent.kind() {
        "expression_statement" => outer(2).and_then(|block| block.named_child(0)).is_none_or(|first| first == parent),
        "arguments" => {
            let is_doc = |call: Node| {
                let word = call.child(0).map_or("", |word| &source[word.byte_range()]);
                call.kind() == "call" && matches!(word, "doc" | "moduledoc" | "typedoc")
            };
            outer(2).is_some_and(is_doc) && outer(3).is_some_and(|operator| operator.kind() == "unary_operator")
        }
        _ => false,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::search::next::{lang, words::words};

    fn parsed(extension: &str, source: &str) -> Syntax {
        let mut parser = tree_sitter::Parser::new();
        parser.set_language(&lang::grammar(extension).unwrap()).unwrap();
        Syntax::of(&parser.parse(source, None).unwrap(), source)
    }

    #[test]
    fn names_comments_and_docstrings_are_told_from_code() {
        let source = "# note\nclass Box:\n    \"\"\"Holds.\"\"\"\n    def open(self):\n        x = \"text\"\n";
        let syntax = parsed("py", source);
        let definition = |name: &str, line| Definition { name: name.to_owned(), line };
        assert_eq!(syntax.definitions, [definition("Box", 2), definition("open", 4)]);
        let mut field = syntax.fields();
        let fields: Vec<_> = words(source).map(|(at, word)| (word, field(at))).filter(|f| f.1 != Field::Code).collect();
        let expected =
            [("note", Field::Comment), ("Box", Field::Name), ("Holds", Field::Comment), ("open", Field::Name)];
        assert_eq!(fields, expected);
    }

    #[test]
    fn values_that_are_functions_or_types_are_definitions() {
        let names = |extension, source| -> Vec<String> {
            parsed(extension, source).definitions.into_iter().map(|definition| definition.name).collect()
        };
        assert_eq!(names("ts", "export const add = (a, b) => a + b;\nconst LIMIT = 5;\nfunction f() {}"), ["add", "f"]);
        assert_eq!(names("zig", "const Box = struct { x: u8 };\nconst y = 1;"), ["Box"]);
        let c = "struct a { int x; };\nint f(void);\nint g(void) { struct a *b; return 0; }";
        assert_eq!(names("c", c), ["a", "g"]);
    }
}
