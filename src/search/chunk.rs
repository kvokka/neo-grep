//! Cuts a file into chunks of about 750 bytes along its syntax tree, by semble's rules.

use std::ops::Range;
use std::path::Path;

use ast_grep_language::{LanguageExt, SupportLang};
use tree_sitter::{Language, Node, Parser};

use super::index::{PARSING, timed};

/// Bytes when cut along a syntax tree, characters when cut by lines.
const TARGET: usize = 750;
/// Nodes shorter than this are not split further.
const MIN_NODE: usize = 50;
const MAX_DEPTH: usize = 500;

#[derive(Clone, Debug, PartialEq)]
pub struct Span {
    /// Byte range in the source.
    pub bytes: Range<usize>,
    /// First and last line, counted from 1.
    pub lines: (usize, usize),
}

/// Code extensions without a bundled grammar: cut by lines.
// shortcut: semble has grammars for many of these languages (CMake, ERB, Vue, SQL, ...), add one when a user needs it.
const OTHER_CODE: &str = "4th ada adb ads agda al as asm astro awk axi axs bat bb bbappend bbclass bicep blade bq brs bsl c3 c3i c3t \
    caddyfile cairo cbl cedar cel cfc chatito circom ck cl clar clj cljc cljs cls cmake cmd cob cobol conf corn cr \
    cshtml cst cu cuda cue cylc d dhall dl dockerfile dot dsp eds eex el elm elv enforce eps erb erl f f03 f08 f90 \
    f95 fc fidl filter fir fish fnl fs fsd fsi fsx fth fun g gd gdshader gi gleam glsl gn gni gnuplot gotmpl gp gql \
    gradle graphql gren groovy gv hack hare hbs heex hlsl hoon hrl http hurl hx idr inc ino ispc j2 jai janet \
    jinja2 jl jq jsonnet just k lc lds lean leex less libsonnet liquid lisp ll luau m magik makefile matlab meson mk \
    ml mli mlir mll mojo move nasm ncl nginx nim nims ninja nqc nu nut odin p pas pkl pl plt pm pony pp prisma \
    pro promql prql ps ps1 psd1 psm1 pug purs ql qml r rasi razor rbs re rego res resi rkt robot roc s scad scm scss \
    shtml sig slang smali smk sml sp sparql sql squirrel st stan sv svelte svh sw tact tal tape tcl td \
    templ tera tl tla trigger tsconfig twig typoscript typst v vb verilog vhd vhdl vim vrl vue w wast wat \
    wgsl wl yuck ziggy";

fn extension(path: &Path) -> Option<String> {
    Some(path.extension()?.to_str()?.to_lowercase())
}

pub fn is_code(path: &Path) -> bool {
    extension(path).is_some_and(|ext| grammar(&ext).is_some() || OTHER_CODE.split(' ').any(|other| other == ext))
}

/// The grammars that `ng ast` brings: two versions of a grammar export the same C symbol, and the linker keeps one.
fn grammar(extension: &str) -> Option<Language> {
    let language = match extension {
        "bash" | "sh" | "zsh" => SupportLang::Bash,
        "c" | "h" => SupportLang::C,
        "cc" | "cpp" | "cxx" | "hpp" | "hxx" => SupportLang::Cpp,
        "cjs" | "js" | "jsx" | "mjs" => SupportLang::JavaScript,
        "cs" => SupportLang::CSharp,
        "css" => SupportLang::Css,
        "cts" | "mts" | "ts" => SupportLang::TypeScript,
        "dart" => SupportLang::Dart,
        "ex" | "exs" => SupportLang::Elixir,
        "go" => SupportLang::Go,
        "hcl" | "tf" | "tfvars" => SupportLang::Hcl,
        "hs" => SupportLang::Haskell,
        "java" => SupportLang::Java,
        "kt" | "kts" => SupportLang::Kotlin,
        "lua" => SupportLang::Lua,
        "nix" => SupportLang::Nix,
        "php" => SupportLang::Php,
        // Starlark is a subset of Python.
        "bzl" | "py" | "pyi" | "pyw" | "star" => SupportLang::Python,
        "rb" => SupportLang::Ruby,
        "rs" => SupportLang::Rust,
        "scala" => SupportLang::Scala,
        "sol" => SupportLang::Solidity,
        "swift" => SupportLang::Swift,
        "tsx" => SupportLang::Tsx,
        "zig" => SupportLang::Zig,
        _ => return None,
    };
    Some(language.get_ts_language())
}

pub fn chunks(parser: &mut Parser, path: &Path, source: &str) -> Vec<Span> {
    if source.trim().is_empty() {
        return Vec::new();
    }
    let tree = extension(path)
        .and_then(|ext| grammar(&ext))
        .filter(|language| parser.set_language(language).is_ok())
        .and_then(|_| timed(&PARSING, || parser.parse(source, None)));
    let ranges = if let Some(tree) = tree {
        let mut groups = Vec::new();
        split(tree.root_node(), 0, &mut groups);
        merge(groups.into_iter().map(|group| (group.len(), group)))
    } else {
        merge(lines(source))
    };
    let newlines: Vec<usize> = source.bytes().enumerate().filter(|(_, b)| *b == b'\n').map(|(i, _)| i).collect();
    let line_at = |at: usize| newlines.partition_point(|&newline| newline < at) + 1;
    ranges
        .into_iter()
        .map(|Range { start, end }| {
            // An empty node still shows the character it stands at.
            let end = end.max(source.ceil_char_boundary(start + 1));
            Span { bytes: start..end, lines: (line_at(start), line_at(end.saturating_sub(1).max(start))) }
        })
        .collect()
}

/// Groups of neighbouring nodes that fit the target; a node that does not fit is split into its children.
fn split(node: Node, depth: usize, groups: &mut Vec<Range<usize>>) {
    if node.child_count() == 0 || node.byte_range().len() < MIN_NODE || depth > MAX_DEPTH {
        groups.push(node.byte_range());
        return;
    }
    let mut cursor = node.walk();
    let mut children = node.children(&mut cursor).peekable();
    while let Some(child) = children.next() {
        let mut group = child.byte_range();
        // Without the gaps between the nodes.
        let mut len = group.len();
        if len > TARGET {
            split(child, depth + 1, groups);
            continue;
        }
        while let Some(next) = children.next_if(|next| len + next.byte_range().len() <= TARGET) {
            len += next.byte_range().len();
            group.end = next.end_byte();
        }
        groups.push(group);
    }
}

/// Joins consecutive groups, given with their lengths, while the sum of the lengths fits the target.
fn merge(groups: impl Iterator<Item = (usize, Range<usize>)>) -> Vec<Range<usize>> {
    let mut merged: Vec<Range<usize>> = Vec::new();
    let mut total = 0;
    for (len, group) in groups {
        match merged.last_mut() {
            Some(last) if total + len <= TARGET => {
                last.end = group.end;
                total += len;
            }
            _ => {
                merged.push(group);
                total = len;
            }
        }
    }
    merged
}

/// Every line with its length in characters. The line ends are those of Python's `str.splitlines`.
fn lines(source: &str) -> impl Iterator<Item = (usize, Range<usize>)> {
    let mut start = 0;
    let ends = ['\n', '\x0b', '\x0c', '\x1c', '\x1d', '\x1e', '\u{85}', '\u{2028}', '\u{2029}'];
    source.split_inclusive(ends).map(move |line| {
        let range = start..start + line.len();
        start = range.end;
        (line.chars().count(), range)
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn texts<'a>(path: &str, source: &'a str) -> Vec<(&'a str, (usize, usize))> {
        let spans = chunks(&mut Parser::new(), Path::new(path), source);
        spans.into_iter().map(|span| (&source[span.bytes], span.lines)).collect()
    }

    #[test]
    fn whole_nodes_stay_together_up_to_the_target() {
        let function = |name: &str| format!("fn {name}() {{\n    {}\n}}\n", "call();".repeat(50));
        let source = format!("\n\n{}\n{}{}", function("a"), function("b"), function("c"));
        // 365 bytes each, so two fit; the blank lines around the nodes are not part of a chunk.
        let found = texts("x.rs", &source);
        assert_eq!(found.iter().map(|chunk| chunk.1).collect::<Vec<_>>(), [(3, 9), (10, 12)]);
        assert!(found[0].0.starts_with("fn a()") && found[0].0.ends_with(";\n}"));
    }

    #[test]
    fn a_node_over_the_target_is_split_into_its_children() {
        let source = format!("fn a() {{\n{}}}\n", "    let value = compute(1, 2, 3);\n".repeat(60));
        let found = texts("x.rs", &source);
        assert!(found.len() > 2 && found.iter().all(|chunk| chunk.0.len() < 1000));
        assert_eq!((found[0].1.0, found.last().unwrap().1.1), (1, 62));
    }

    #[test]
    fn without_a_grammar_lines_are_counted_in_characters() {
        let source = format!("{}\n", "ж".repeat(249)).repeat(4);
        let found = texts("x.sql", &source);
        assert_eq!(found.iter().map(|chunk| chunk.1).collect::<Vec<_>>(), [(1, 3), (4, 4)]);
        assert_eq!(found[0].0.chars().count(), 750);
        assert_eq!(texts("x.sql", " \n\t\n"), []);
    }

    #[test]
    fn extensions_select_what_is_code() {
        assert!(["a.rs", "a.PY", "a.sql", "a.vue", "a.cmake", "a.erb"].iter().all(|path| is_code(Path::new(path))));
        assert!(!["a.md", "a.json", "a.toml", "Makefile", ".rs", "a.txt"].iter().any(|path| is_code(Path::new(path))));
    }
}
