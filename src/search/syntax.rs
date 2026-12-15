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

/// What the kinds of nodes of one language mean, by their number: to look at a name takes longer than to parse the node.
/// Filled on first sight.
#[derive(Default)]
pub struct Kinds(Vec<u8>);

const SEEN: u8 = 1;
/// Can be a definition, at the top level or anywhere.
const IS_DEFINITION: u8 = 2;
const IS_VARIABLE: u8 = 4;
const IS_FUNCTION: u8 = 8;
const IS_HEADING: u8 = 16;
const IS_COMMENT: u8 = 32;
const IS_STRING: u8 = 64;

impl Kinds {
    fn of(&mut self, node: Node) -> u8 {
        let id = usize::from(node.kind_id());
        if id >= self.0.len() {
            self.0.resize(id + 1, 0);
        }
        if self.0[id] == 0 {
            let kind = node.kind();
            let defines = has(kind, DEFINES) && !has(kind, DEFINES_NOT) && !kind.ends_with("_type") && kind != "type";
            let flags = [
                (IS_DEFINITION, kind == "call" || defines),
                (IS_VARIABLE, has(kind, VARIABLE)),
                (IS_FUNCTION, has(kind, FUNCTION) && !kind.contains("type")),
                (IS_HEADING, kind.contains("heading")),
                (IS_COMMENT, kind.contains("comment") || kind.contains("haddock")),
                (IS_STRING, kind == "string"),
            ];
            self.0[id] = flags.iter().filter(|(_, is_set)| *is_set).fold(SEEN, |all, (flag, _)| all | flag);
        }
        self.0[id]
    }
}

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
    pub is_function: bool,
}

#[derive(Default)]
pub struct Syntax {
    pub definitions: Vec<Definition>,
    /// Byte ranges. A name inside a comment is a name.
    names: Vec<Range<usize>>,
    comments: Vec<Range<usize>>,
}

impl Syntax {
    pub fn of(tree: &Tree, source: &str, kinds: &mut Kinds) -> Self {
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
            let flags = kinds.of(node);
            if (flags == SEEN || syntax.visit(flags, &mut path, &mut named, source)) && cursor.goto_first_child() {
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
        flags: u8,
        path: &mut Vec<(Node<'_>, bool)>,
        named: &mut std::collections::HashSet<usize>,
        source: &str,
    ) -> bool {
        let Some(&(node, in_function)) = path.last() else { return false };
        if node.is_named() && node.child_count() > 0 {
            if flags & IS_DEFINITION != 0
                && !(in_function && flags & IS_VARIABLE != 0)
                && let Some(name) = defined_name(node, source)
            {
                self.names.push(name.byte_range());
                let kind = kind_of_definition(path, source);
                if !named.contains(&name.start_byte()) && matches!(kind, Kind::Function | Kind::Type) {
                    let text = source[name.byte_range()].trim_matches(['"', '\'']);
                    let text = text.rsplit(['.', ':', '\\']).next().unwrap_or(text);
                    if !text.is_empty() {
                        named.insert(name.start_byte());
                        let line = u32::try_from(node.start_position().row + 1).unwrap_or(u32::MAX);
                        let name = text.to_owned();
                        self.definitions.push(Definition { name, line, is_function: kind == Kind::Function });
                    }
                }
            }
            if flags & IS_FUNCTION != 0
                && let Some((_, in_function)) = path.last_mut()
            {
                *in_function = true;
            }
            if flags & IS_HEADING != 0 {
                self.names.push(node.byte_range());
                return false;
            }
        }
        if flags & IS_COMMENT != 0 || flags & IS_STRING != 0 && is_docstring(path, source) {
            self.comments.push(node.byte_range());
            return false;
        }
        true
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
fn defined_name<'a>(node: Node<'a>, source: &str) -> Option<Node<'a>> {
    if node.kind() == "call" {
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
    Function,
    Type,
    Value,
    /// A prototype, or a mere use.
    Other,
}

/// What the definition at the end of `path` is. Several nodes can have the same text, and the innermost one that is more
/// than a value tells.
fn kind_of_definition(path: &mut Vec<(Node<'_>, bool)>, source: &str) -> Kind {
    let depth = path.len();
    let Some(&(mut node, _)) = path.last() else { return Kind::Other };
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
    kind
}

fn value(pattern: &str) -> Regex {
    Regex::new(&format!(r"(?-u)=\s*{pattern}")).expect("a valid pattern")
}

fn kind_of(path: &[(Node, bool)], at: usize, source: &str) -> Kind {
    static FUNCTION_VALUE: LazyLock<Regex> =
        LazyLock::new(|| value(r"(async\s+)?(function\b|\([^()]*\)\s*(:[^=]+)?=>|\w+\s*=>)"));
    static TYPE_VALUE: LazyLock<Regex> =
        LazyLock::new(|| value(r"(extern |packed )?(struct|enum|union|class|opaque)\b"));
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
    let is_module =
        kind == "call" && ["defmodule", "defprotocol", "defimpl"].iter().any(|word| text.starts_with(word.as_bytes()));
    if is_module || has(kind, TYPE) && !kind.contains("variable") {
        Kind::Type
    } else if kind == "call" || has(kind, CALLABLE) || FUNCTION_VALUE.is_match(text) {
        Kind::Function
    } else if TYPE_VALUE.is_match(text) {
        Kind::Type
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
    use crate::search::{lang, words::words};

    fn parsed(extension: &str, source: &str) -> Syntax {
        let mut parser = tree_sitter::Parser::new();
        parser.set_language(&lang::grammar(extension).unwrap()).unwrap();
        Syntax::of(&parser.parse(source, None).unwrap(), source, &mut Kinds::default())
    }

    #[test]
    fn names_comments_and_docstrings_are_told_from_code() {
        let source = "# note\nclass Box:\n    \"\"\"Holds.\"\"\"\n    def open(self):\n        x = \"text\"\n";
        let syntax = parsed("py", source);
        let definition = |name: &str, line, is_function| Definition { name: name.to_owned(), line, is_function };
        assert_eq!(syntax.definitions, [definition("Box", 2, false), definition("open", 4, true)]);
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
        // With the grammar of C there would be none.
        let cpp = "namespace n {\ntemplate <typename T>\nclass Box final : public Base<T> {\n public:\n  T get() const { return x_; }\n};\n}";
        assert_eq!(names("h", cpp), ["n", "Box", "get"]);
    }
}
