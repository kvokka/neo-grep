//! What could be skipped at best, per query: run in the corpus, `measure-013 ts|tsx`.
//!
//! For each query, the share of the bytes of the language that has to be parsed when files are selected by
//!   kinds  a stored per-file set of node kinds (the kinds that the query needs)
//!   ideal  an oracle: only the files with at least one match
//!   stmts  an oracle for a finer unit: only the top-level statements with at least one match
//! and the cost of computing the sets: one parse and one walk over every file.

use std::collections::{HashMap, HashSet};
use std::time::Instant;

use ast_grep_config::{GlobalRules, RuleConfig, from_yaml_string};
use ast_grep_core::{Matcher, Pattern};
use ast_grep_language::{LanguageExt, SupportLang};

const QUERIES: &[(&str, &str, &str, &[&str])] = &[
    ("sg01", "ts", "Effect.runPromiseExit($$$)", &["call_expression", "member_expression"]),
    ("sg03", "tsx", "useEffect($FN, [])", &["call_expression", "array"]),
    ("sg04", "ts", "yield* $X", &["yield_expression"]),
    ("sg05", "ts", "$X.pipe($$$)", &["call_expression", "member_expression"]),
    ("sg06", "ts", "throw new Error($MSG)", &["throw_statement", "new_expression"]),
    ("sg07", "ts", "Effect.fail(new $E($$$))", &["call_expression", "member_expression", "new_expression"]),
    ("sg08", "ts", "import { $$$ } from \"effect\"", &["import_statement", "named_imports", "string"]),
    ("sg09", "ts", "async ($$$) => { $$$ }", &["arrow_function", "statement_block"]),
    ("sg10", "ts", "$X as unknown as $T", &["as_expression"]),
    ("sg11", "tsx", "<Button $$$>$$$</Button>", &["jsx_element"]),
    ("sg12", "ts", "$A === $A", &["binary_expression"]),
    ("sg13", "ts", "{kind: interface_declaration}", &["interface_declaration"]),
    ("sg14", "ts", "{kind: catch_clause, has: {field: body, regex: \"^[{][[:space:]]*[}]$\"}}", &["catch_clause"]),
    (
        "sg15",
        "ts",
        "{kind: function_declaration, has: {pattern: \"await $X\", stopBy: end}}",
        &["function_declaration", "await_expression"],
    ),
    (
        "sg16",
        "tsx",
        "{kind: arrow_function, inside: {pattern: \"useEffect($$$)\", stopBy: end}, has: {pattern: \"setTimeout($$$)\", stopBy: end}}",
        &["arrow_function", "call_expression"],
    ),
    (
        "sg17",
        "ts",
        "{kind: call_expression, has: {field: function, regex: \"^console[.](log|debug)$\"}, inside: {kind: class_declaration, stopBy: end}}",
        &["call_expression", "class_declaration"],
    ),
    ("extra", "ts", "{kind: enum_declaration}", &["enum_declaration"]),
    ("extra", "ts", "{kind: generator_function_declaration}", &["generator_function_declaration"]),
];

#[derive(Default)]
struct Share {
    files: usize,
    bytes: usize,
}

impl Share {
    fn add(&mut self, bytes: usize) {
        self.files += 1;
        self.bytes += bytes;
    }
}

fn main() {
    let name = std::env::args().nth(1).expect("ts or tsx");
    let lang: SupportLang = name.parse().expect("a language");
    let rules: Vec<_> = QUERIES
        .iter()
        .filter(|q| q.1 == name)
        .map(|(id, _, text, kinds)| {
            let matcher: Box<dyn Fn(&ast_grep_core::Node<_>) -> Vec<usize>> = if text.starts_with('{') {
                let yaml = format!("{{id: r, language: {name}, rule: {text}}}");
                let rule: RuleConfig<SupportLang> =
                    from_yaml_string(&yaml, &GlobalRules::default()).expect("a rule").remove(0);
                Box::new(move |root| starts(root, &rule.matcher))
            } else {
                let pattern = Pattern::new(text, lang);
                Box::new(move |root| starts(root, &pattern))
            };
            (id, *text, *kinds, matcher)
        })
        .collect();
    let mut shares: Vec<[Share; 3]> = rules.iter().map(|_| Default::default()).collect();
    let mut total = Share::default();
    let (mut parse, mut walk) = (0.0, 0.0);
    let mut sets: HashMap<Vec<u8>, usize> = HashMap::new();
    let mut statements = 0;
    for entry in ignore::Walk::new("./").filter_map(Result::ok) {
        if !lang.file_types().matched(entry.path(), false).is_whitelist() {
            continue;
        }
        let Ok(content) = std::fs::read_to_string(entry.path()) else { continue };
        total.add(content.len());
        let start = Instant::now();
        let tree = lang.ast_grep(&content);
        parse += start.elapsed().as_secs_f64();
        let start = Instant::now();
        let mut kinds = HashSet::new();
        let mut bits = vec![0u8; lang.get_ts_language().node_kind_count() / 8 + 1];
        for node in tree.root().dfs() {
            let id = node.kind_id();
            if id < u16::MAX - 1 && bits[usize::from(id) / 8] & 1 << (id % 8) == 0 {
                bits[usize::from(id) / 8] |= 1 << (id % 8);
                kinds.insert(node.kind().into_owned());
            }
        }
        walk += start.elapsed().as_secs_f64();
        *sets.entry(bits).or_default() += 1;
        let tops: Vec<_> = tree.root().children().map(|node| node.range()).collect();
        statements += tops.len();
        for ((_, _, needed, matcher), share) in rules.iter().zip(&mut shares) {
            if needed.iter().all(|kind| kinds.contains(*kind)) {
                share[0].add(content.len());
            }
            let found = matcher(&tree.root());
            if !found.is_empty() {
                share[1].add(content.len());
                let hit = tops.iter().filter(|top| found.iter().any(|at| top.contains(at)));
                share[2].add(hit.map(|top| top.len()).sum());
            }
        }
    }
    println!(
        "{name}: {} files, {:.1} MB, {statements} top-level statements; parse {parse:.2} s, walk for the kinds {walk:.2} s, {} distinct sets",
        total.files,
        total.bytes as f64 / 1e6,
        sets.len()
    );
    println!("| id | query | kinds: files | % bytes | ideal: files | % bytes | stmts: % bytes |");
    println!("| --- | --- | ---: | ---: | ---: | ---: | ---: |");
    let percent = |share: &Share| share.bytes as f64 * 100.0 / total.bytes as f64;
    for ((id, text, ..), [kinds, ideal, stmts]) in rules.iter().zip(&shares) {
        println!(
            "| {id} | `{text}` | {} | {:.1} | {} | {:.1} | {:.1} |",
            kinds.files,
            percent(kinds),
            ideal.files,
            percent(ideal),
            percent(stmts)
        );
    }
}

fn starts<L: LanguageExt>(
    root: &ast_grep_core::Node<ast_grep_core::tree_sitter::StrDoc<L>>,
    matcher: &impl Matcher,
) -> Vec<usize> {
    root.find_all(matcher).map(|found| found.range().start).collect()
}
