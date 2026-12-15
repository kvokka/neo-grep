//! Turns an ast-grep pattern or rule into a text condition that every matching file meets, so that the other files
//! need no parse. The soundness argument for each kind of literal is in experiments/013-structural-prefilter.

use std::collections::BTreeSet;

use ast_grep_config::SerializableRule;
use ast_grep_core::matcher::PatternNode;
use ast_grep_core::meta_var::MetaVariable;
use ast_grep_core::tree_sitter::TSLanguage;
use ast_grep_core::{MatchStrictness, Pattern};
use ast_grep_language::{Language, LanguageExt, SupportLang};
use serde_json::Value;

use crate::litquery::{self, LitQuery, fold};

/// Node kinds of JavaScript, TypeScript and TSX with a keyword that every production of the kind contains.
/// Computed from the grammars' `grammar.json` by experiments/013-structural-prefilter/kind_tokens.py.
const KIND_TOKENS: &[(&str, &[&str])] = &[
    ("abstract_class_declaration", &["abstract", "class"]),
    ("arrow_function", &["=>"]),
    ("await_expression", &["await"]),
    ("catch_clause", &["catch"]),
    ("class", &["class"]),
    ("class_declaration", &["class"]),
    ("do_statement", &["do", "while"]),
    ("enum_declaration", &["enum"]),
    ("export_statement", &["export"]),
    ("finally_clause", &["finally"]),
    ("for_in_statement", &["for"]),
    ("for_statement", &["for"]),
    ("function_declaration", &["function"]),
    ("function_expression", &["function"]),
    ("generator_function", &["function"]),
    ("generator_function_declaration", &["function"]),
    ("import_statement", &["import"]),
    ("interface_declaration", &["interface"]),
    ("new_expression", &["new"]),
    ("satisfies_expression", &["satisfies"]),
    ("switch_statement", &["switch"]),
    ("throw_statement", &["throw"]),
    ("try_statement", &["try"]),
    ("while_statement", &["while"]),
    ("yield_expression", &["yield"]),
];

/// The same condition in two forms; a file must meet both.
#[derive(Clone, Debug, PartialEq)]
pub struct Prefilter {
    /// Over the bytes of the file as they are: the sharper test, for a file in memory.
    pub exact: LitQuery,
    /// Over the folded content: for the index, and the only form for text that is known up to case.
    pub folded: LitQuery,
}

impl Prefilter {
    pub const ALL: Self = Self { exact: LitQuery::All, folded: LitQuery::All };

    pub fn admits(&self, content: &[u8]) -> bool {
        self.exact.matches(content) && (self.folded == LitQuery::All || self.folded.matches(&folded(content)))
    }

    pub fn literal(text: &str) -> Self {
        if text.is_empty() {
            return Self::ALL;
        }
        Self { exact: LitQuery::Lit(text.into()), folded: LitQuery::Lit(folded(text.as_bytes())) }
    }

    pub fn and(parts: Vec<Self>) -> Self {
        let (exact, folded) = parts.into_iter().map(|p| (p.exact, p.folded)).unzip();
        Self { exact: LitQuery::and(exact), folded: LitQuery::and(folded) }
    }

    pub fn or(parts: Vec<Self>) -> Self {
        let (exact, folded) = parts.into_iter().map(|p| (p.exact, p.folded)).unzip();
        Self { exact: LitQuery::or(exact), folded: LitQuery::or(folded) }
    }

    pub fn pattern(pattern: &Pattern, lang: SupportLang) -> Self {
        // These two compare the unnamed tokens of the pattern and let a match lack none of them.
        let all_tokens = matches!(pattern.strictness, MatchStrictness::Cst | MatchStrictness::Smart);
        let mut parts = Vec::new();
        // `signature` compares no text.
        if !matches!(pattern.strictness, MatchStrictness::Signature) {
            collect(&pattern.node, lang, all_tokens, &mut parts);
        }
        Self::and(parts)
    }

    pub fn rule(rule: &SerializableRule, lang: SupportLang) -> Self {
        // As JSON, because the crate does not export the types of the fields.
        serde_json::to_value(rule).map_or(Self::ALL, |rule| Self::rule_value(&rule, lang))
    }

    fn rule_value(rule: &Value, lang: SupportLang) -> Self {
        // As ast-grep builds a rule: every field that is present must hold. The fields that are not here (`not`,
        // `nthChild`, `range`, `matches`, `stopBy`) and constraints only narrow the matches.
        let fields = rule.as_object().into_iter().flatten().map(|(field, value)| match field.as_str() {
            "pattern" => build_pattern(value, lang).map_or(Self::ALL, |pattern| Self::pattern(&pattern, lang)),
            "kind" if is_ecma(lang) => {
                let known = KIND_TOKENS.iter().find(|(kind, _)| value == kind);
                Self::and(known.iter().flat_map(|(_, tokens)| *tokens).map(|token| Self::token(token, lang)).collect())
            }
            "regex" => value.as_str().and_then(|regex| regex_syntax::parse(regex).ok()).map_or(Self::ALL, |hir| {
                // Three bytes: the index is made of trigrams.
                Self { exact: LitQuery::All, folded: litquery::from_hir(&hir, 3) }
            }),
            "inside" | "has" | "precedes" | "follows" => Self::rule_value(value, lang),
            "all" => Self::and(Self::rule_values(value, lang)),
            "any" => Self::or(Self::rule_values(value, lang)),
            _ => Self::ALL,
        });
        Self::and(fields.collect())
    }

    fn rule_values(rules: &Value, lang: SupportLang) -> Vec<Self> {
        rules.as_array().into_iter().flatten().map(|rule| Self::rule_value(rule, lang)).collect()
    }

    /// An unnamed token. ast-grep compares only its kind, so the text in the file is known from the grammar alone.
    fn token(kind: &str, lang: SupportLang) -> Self {
        // Elsewhere the text can differ from the kind in more than case: `#  define` has the kind `#define`.
        let text_is_kind = kind.bytes().all(|b| b.is_ascii_alphabetic()) || is_ecma(lang) && !kind.contains(' ');
        if kind.len() < 2 || !text_is_kind || can_be_missing(&lang.get_ts_language(), kind) {
            return Self::ALL;
        }
        // The keywords of PHP are case-insensitive.
        Self { exact: LitQuery::All, ..Self::literal(kind) }
    }
}

fn folded(text: &[u8]) -> Vec<u8> {
    let mut out = Vec::new();
    fold(text, &mut out);
    out
}

fn is_ecma(lang: SupportLang) -> bool {
    matches!(lang, SupportLang::JavaScript | SupportLang::TypeScript | SupportLang::Tsx)
}

/// The pattern that ast-grep makes of a `pattern` field. `None` when it is invalid.
fn build_pattern(value: &Value, lang: SupportLang) -> Option<Pattern> {
    if let Some(text) = value.as_str() {
        return Pattern::try_new(text, lang).ok();
    }
    let context = value["context"].as_str()?;
    let pattern = match value["selector"].as_str() {
        Some(selector) => Pattern::contextual(context, selector, lang),
        None => Pattern::try_new(context, lang),
    };
    let strictness = value["strictness"].as_str().map_or(Ok(MatchStrictness::Smart), str::parse);
    Some(pattern.ok()?.with_strictness(strictness.ok()?))
}

fn collect(node: &PatternNode, lang: SupportLang, all_tokens: bool, out: &mut Vec<Prefilter>) {
    match node {
        PatternNode::MetaVar { .. } => {}
        PatternNode::Terminal { text, is_named: true, .. } => out.push(Prefilter::literal(text)),
        PatternNode::Terminal { kind_id, .. } => {
            if all_tokens && let Some(kind) = lang.get_ts_language().node_kind_for_id(*kind_id) {
                out.push(Prefilter::token(kind, lang));
            }
        }
        PatternNode::Internal { kind_id, children } => {
            if all_tokens && let Some(string) = string_literal(*kind_id, children, lang) {
                out.push(string);
                return;
            }
            // ast-grep drops the unnamed tokens that follow an ellipsis from the pattern.
            let mut after_ellipsis = false;
            for child in children {
                let ellipsis = matches!(
                    child,
                    PatternNode::MetaVar { meta_var: MetaVariable::Multiple | MetaVariable::MultiCapture(_) }
                );
                after_ellipsis = ellipsis || after_ellipsis && child.is_trivial();
                if !after_ellipsis {
                    collect(child, lang, all_tokens, out);
                }
            }
        }
    }
}

/// `"text"` with its quotes, which is far rarer than `text` in a file that imports `text/a` and `text/b`.
fn string_literal(kind_id: u16, children: &[PatternNode], lang: SupportLang) -> Option<Prefilter> {
    let [
        PatternNode::Terminal { text: quote, .. },
        PatternNode::Terminal { text, is_named: true, .. },
        PatternNode::Terminal { text: end, .. },
    ] = children
    else {
        return None;
    };
    if !is_ecma(lang) || kind_id != lang.kind_to_id("string") || quote != end || !matches!(&**quote, "\"" | "'") {
        return None;
    }
    // The text runs up to the first byte that cannot be a part of it. In a broken string that is not the quote:
    // `"text` at the end of a line, with a quote on the next line, has the same tree. A NUL byte ends the text
    // because tree-sitter takes it for the end of the file.
    let ends = [quote.as_str(), "\\", "\r", "\n", "\0", "&"];
    Some(Prefilter::or(ends.iter().map(|end| Prefilter::literal(&format!("{quote}{text}{end}"))).collect()))
}

/// Whether the parser can repair a syntax error with this token: the tree then has a node for a token that the file
/// lacks. It inserts only a token after which it can reduce, so never one that a production cannot end with.
fn can_be_missing(lang: &TSLanguage, token: &str) -> bool {
    let states = || 0..u16::try_from(lang.parse_state_count()).unwrap_or(u16::MAX);
    let symbols = 0..u16::try_from(lang.node_kind_count()).unwrap_or(u16::MAX);
    // More than one symbol can have the name.
    let ids = symbols.filter(|&id| lang.node_kind_for_id(id) == Some(token) && !lang.node_kind_is_named(id));
    let after: BTreeSet<u16> = ids.flat_map(|id| states().map(move |state| lang.next_state(state, id))).collect();
    after.into_iter().filter(|&state| state != 0).any(|state| {
        // A valid symbol with no next state is one that reduces.
        lang.lookahead_iterator(state).is_none_or(|mut next| next.any(|id| lang.next_state(state, id) == 0))
    })
}

#[cfg(test)]
mod tests {
    use std::collections::HashMap;

    use super::*;
    use SupportLang::{C, Cpp, Css, JavaScript, Php, Python, Rust, Tsx, TypeScript};

    fn show(query: &LitQuery) -> String {
        let list = |parts: &[LitQuery], sep: &str| parts.iter().map(show).collect::<Vec<_>>().join(sep);
        match query {
            LitQuery::All => "*".into(),
            LitQuery::NonAscii => "NON_ASCII".into(),
            LitQuery::Lit(text) => String::from_utf8_lossy(text).into_owned(),
            LitQuery::And(parts) => list(parts, " "),
            LitQuery::Or(parts) => format!("({})", list(parts, " | ")),
        }
    }

    fn pattern(text: &str, lang: SupportLang) -> Prefilter {
        Prefilter::pattern(&Pattern::try_new(text, lang).expect(text), lang)
    }

    fn rule(yaml: &str) -> Prefilter {
        Prefilter::rule(&ast_grep_config::from_str(yaml).expect(yaml), TypeScript)
    }

    #[test]
    fn literals_of_a_pattern() {
        for (lang, text, exact, folded) in [
            (TypeScript, "Effect.runPromiseExit($$$)", "Effect runPromiseExit", "effect runpromiseexit"),
            (TypeScript, "Effect.fail(new $E($$$))", "Effect fail", "effect fail"), // `new` is an identifier too
            (TypeScript, "throw new Error($MSG)", "Error", "error throw"),
            (TypeScript, "yield* $X", "*", "*"), // `yield` is an expression of its own
            (TypeScript, "await $X", "*", "await"),
            (TypeScript, "$A === $A", "*", "==="),
            (TypeScript, "$A ?? $B", "*", "??"),
            (TypeScript, "$A", "*", "*"),
            (TypeScript, "$F($$$)", "*", "*"),
            (TypeScript, "$A.$B", "*", "*"),
            (TypeScript, "a?.b", "a b", "a b"),
            (TypeScript, "foo($$$, 3)", "3 foo", "3 foo"),
            (TypeScript, "class $C extends $B { $$$ }", "*", "class extends"),
            (TypeScript, "async ($$$) => { $$$ }", "*", "=>"), // `async` is an identifier too
            (TypeScript, "größe", "größe", "größe"),
            (TypeScript, "`KELVIN \u{212a}`", "KELVIN \u{212a}", "kelvin k"),
            (TypeScript, "`text ${$X}`", "text ", "${ text "),
            (TypeScript, "'x'", "('x\0 | 'x\n | 'x\r | 'x& | 'x' | 'x\\)", "('x\0 | 'x\n | 'x\r | 'x& | 'x' | 'x\\)"),
            (Tsx, "<Button $$$>$$$</Button>", "Button", "</ button"),
            (Tsx, "useEffect($FN, [])", "useEffect", "useeffect"),
            (JavaScript, "require($X)", "require", "require"),
            (Python, "raise $E($M) from $C", "*", "from"),
            (Python, "print('x')", "' print x", "' print x"),
            (Rust, "fn $N() -> Result<$T> { $$$B }", "Result", "result"),
            (Php, "throw new Error($M);", "Error", "error new throw"),
            (C, "#define WIDE 1", "1 WIDE", "1 wide"),
            (Css, ".button { color: red; }", "button color red", "button color red"),
        ] {
            let got = pattern(text, lang);
            assert_eq!((show(&got.exact).as_str(), show(&got.folded).as_str()), (exact, folded), "{text}");
        }
    }

    #[test]
    fn literals_of_a_rule() {
        for (yaml, exact, folded) in [
            ("{kind: interface_declaration}", "*", "interface"),
            ("{kind: call_expression}", "*", "*"),
            ("{kind: identifier, regex: '^Effect$'}", "*", "effect"),
            ("{kind: identifier, regex: '(?i)^(foo|bar)'}", "*", "(bar | foo)"),
            ("{kind: identifier, not: {regex: foo}}", "*", "*"),
            ("{pattern: foo($A), not: {pattern: foo(bar)}}", "foo", "foo"),
            ("{pattern: foo($A), inside: {pattern: 'bar($$$)', stopBy: end}}", "bar foo", "bar foo"),
            ("{pattern: foo($A), has: {regex: deep, stopBy: {pattern: wall}}}", "foo", "deep foo"),
            (
                "{pattern: foo($A), follows: {pattern: before}, precedes: {pattern: after}}",
                "after before foo",
                "after before foo",
            ),
            ("{any: [{pattern: foo($A)}, {pattern: bar($A)}]}", "(bar | foo)", "(bar | foo)"),
            ("{any: [{pattern: foo($A)}, {kind: number}]}", "*", "*"),
            ("{any: [{pattern: foo($A)}, {regex: bar}]}", "*", "(bar | foo)"),
            ("{all: [{pattern: foo($A)}, {has: {pattern: bar}}]}", "bar foo", "bar foo"),
            ("{matches: other}", "*", "*"),
            ("{pattern: {context: 'class A { b = 1 }', selector: public_field_definition}}", "1 b", "1 b"),
            ("{pattern: {context: foo('x'), strictness: relaxed}}", "foo x", "foo x"),
            ("{pattern: {context: foo('x'), strictness: signature}}", "*", "*"),
        ] {
            let got = rule(yaml);
            assert_eq!((show(&got.exact).as_str(), show(&got.folded).as_str()), (exact, folded), "{yaml}");
        }
    }

    const SOURCES: &[(SupportLang, &str)] = &[
        (TypeScript, include_str!("../tests/fixtures/ast/tree/src/strings.ts")),
        (TypeScript, include_str!("../tests/fixtures/ast/tree/src/broken.ts")),
        (TypeScript, include_str!("../tests/fixtures/ast/tree/src/calls.ts")),
        (TypeScript, include_str!("../tests/fixtures/ast/tree/src/decls.ts")),
        (TypeScript, include_str!("../tests/fixtures/ast/tree/src/flow.ts")),
        (Tsx, include_str!("../tests/fixtures/ast/tree/web/app.tsx")),
        (JavaScript, include_str!("../tests/fixtures/ast/tree/web/legacy.js")),
        (Python, include_str!("../tests/fixtures/ast/tree/other/app.py")),
        (Rust, include_str!("../tests/fixtures/ast/tree/other/lib.rs")),
        (Php, include_str!("../tests/fixtures/ast/tree/other/app.php")),
        (SupportLang::Go, include_str!("../tests/fixtures/ast/tree/other/main.go")),
        (Cpp, include_str!("../tests/fixtures/ast/tree/other/app.cpp")),
        (C, include_str!("../tests/fixtures/ast/tree/other/app.h")),
    ];
    /// Patterns to look for in the damaged sources; the ones that a language cannot parse are left out.
    const PATTERNS: &[&str] = &[
        "\"effect\"",
        "'effect'",
        "\"fs\"",
        "'fs'",
        "await $X",
        "throw $X",
        "new $X($$$)",
        "throw new Error($$$)",
        "import { $$$ } from \"effect\"",
        "Effect.fail(new $E($$$))",
        "function $F($$$) { $$$ }",
        "$A === $B",
        "<Text title=\"effect\">$$$</Text>",
        "fn $N($$$) { $$$ }",
        "raise $E from $C",
        "async ($$$) => $B",
        "return $X->size();",
        "if ($X == nullptr) { $$$ }",
        "for (auto $I = 0; $I < $N; ++$I) { $$$ }",
        "template <typename T> struct $N { $$$ };",
        "dynamic_cast<$T*>($X)",
        "[this]($$$) { $$$ }",
        "namespace $N { $$$ }",
        "#define $N($$$) $V",
        "#include \"effect/app.h\"",
        "#ifdef NARROW\n$$$\n#endif",
        "TEST_F($A, $B) { $$$ }",
        "co_await $X",
        "try { $$$ } catch (const $E& $N) { $$$ }",
    ];
    /// Separated by `~`.
    const INSERTS: &str = "\"~'~`~\n~\r~\\~&~/*~*/~//~{~}~(~)~[~]~<~>~/>~;~,~.~=~=>~@~#~$~${~ ~\u{a0}~\0~new ~await ~async ~\
        import ~from ~catch ~class ~function ~throw ~x~1~effect~ERROR~->~::~#define ~#endif~template <~co_await ~nullptr";

    /// A damaged source is where the tree and the text part ways: the parser repairs it.
    #[test]
    fn matches_in_damaged_sources_meet_the_condition() {
        let patterns = |lang| {
            let build = |text: &&str| {
                let pattern = Pattern::try_new(text, lang).ok()?;
                Some((Prefilter::pattern(&pattern, lang), pattern))
            };
            PATTERNS.iter().filter_map(build).collect::<Vec<_>>()
        };
        let prepare = |&(lang, source): &(SupportLang, &'static str)| {
            (lang, patterns(lang), source.split_inclusive('\n').collect::<Vec<_>>())
        };
        let sources: Vec<_> = SOURCES.iter().map(prepare).collect();
        let inserts: Vec<_> = INSERTS.split('~').collect();

        let mut seed = 0x9e37_79b9_7f4a_7c15_u64;
        let mut random = |below: usize| {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            usize::try_from(seed >> 33).expect("31 bits") % below
        };
        let rounds = std::env::var("NG_FUZZ_ROUNDS").map_or(5_000, |n| n.parse().expect("a number"));
        let mut tokens: HashMap<(SupportLang, String), Prefilter> = HashMap::new();
        let (mut matches, mut repaired) = (0, 0);
        for _ in 0..rounds {
            let (lang, patterns, lines) = &sources[random(sources.len())];
            let first = random(lines.len());
            let mut source = lines[first..(first + 1 + random(4)).min(lines.len())].concat();
            for _ in 0..=random(4) {
                let mut cut = [random(source.len() + 1), random(source.len() + 1)];
                cut.sort_unstable();
                // Most cuts are short: the rest of the line must still look like code.
                let end = if random(4) == 0 { cut[1] } else { (cut[0] + random(3)).min(source.len()) };
                let [start, end] = [cut[0], end].map(|at| source.floor_char_boundary(at));
                source.replace_range(start..end, if random(3) == 0 { "" } else { inserts[random(inserts.len())] });
            }
            let root = lang.ast_grep(&source);
            for (prefilter, pattern) in patterns {
                if root.root().find(pattern).is_some() {
                    matches += 1;
                    assert!(prefilter.admits(source.as_bytes()), "{lang} {pattern:?} {prefilter:?} in {source:?}");
                }
            }
            for node in root.root().dfs() {
                repaired += usize::from(node.is_missing());
                let kind = node.kind().into_owned();
                let proof = tokens.entry((*lang, kind.clone())).or_insert_with(|| {
                    if node.is_named() {
                        Prefilter::rule_value(&serde_json::json!({ "kind": kind }), *lang)
                    } else {
                        Prefilter::token(&kind, *lang)
                    }
                });
                assert!(proof.admits(source.as_bytes()), "{lang} {kind} in {source:?}");
            }
        }
        assert!(matches > rounds / 10 && repaired > rounds / 100, "{matches} matches, {repaired} missing nodes");
    }
}
