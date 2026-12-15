//! semble's reranking: file coherence, definition and file-name boosts, path penalties, one file not crowding out the
//! others. Constants are semble's.

// Counts of words and files are far below 2^52.
#![allow(clippy::cast_precision_loss)]

use std::collections::{HashMap, HashSet};
use std::path::Path;

use regex::Regex;

use super::index::{Chunk, Index};
use super::query::Hit;

/// Added to the best chunk of a file, for the file with the highest sum of scores.
const COHERENCE_BOOST: f64 = 0.3;
const DEFINITION_BOOST: f64 = 3.0;
/// A symbol inside a sentence may be incidental.
const EMBEDDED_SYMBOL_SCALE: f64 = 0.5;
const DEFINITION_IN_NAMED_FILE: f64 = 1.5;
const FILE_NAME_BOOST: f64 = 1.0;
const MIN_WORD_MATCH: f64 = 0.1;
/// Applied once per chunk already taken from the same file.
const SAME_FILE_DECAY: f64 = 0.3;
/// What introduces a definition. Case-sensitive, unlike SQL: "Class" is a common method name and word.
const KEYWORDS: &str = "class|module|defmodule|def|interface|struct|enum|trait|type|func|function|object|\
    abstract class|data class|fn|fun|package|namespace|protocol|record|typedef";
const STOPWORDS: &str = "a an and are as at be by do does for from has have how if in is it not of on or the to was \
    what when where which who why with";

/// `candidates` in the order that decides ties; the `k` best come out best first.
pub fn rerank(index: &Index, query: &str, mut candidates: Vec<Hit>, k: usize) -> Vec<Hit> {
    boost_coherent_files(index, &mut candidates);
    let unit = max_score(&candidates);
    if is_symbol(query) {
        let qualified = ["::", "\\", "->", "."].iter().find_map(|separator| query.rsplit_once(separator));
        let name = qualified.map_or(query, |(_, name)| name);
        let about_symbol = |stem: &str| names_symbol(stem, &name.to_lowercase());
        boost_definitions(index, &mut candidates, &HashSet::from([name, query]), DEFINITION_BOOST * unit, about_symbol);
    } else {
        boost_named_files(index, &mut candidates, query, FILE_NAME_BOOST * unit);
        let symbols = embedded_symbols(query);
        let lower: Vec<String> = symbols.iter().map(|symbol| symbol.to_lowercase()).collect();
        let about_symbol = |stem: &str| {
            let plain = stem.replace('_', "");
            lower.iter().any(|symbol| {
                [stem, &plain].iter().any(|s| symbol == s || (s.chars().count() >= 4 && symbol.starts_with(*s)))
            })
        };
        if !symbols.is_empty() {
            let boost = DEFINITION_BOOST * EMBEDDED_SYMBOL_SCALE * unit;
            boost_definitions(index, &mut candidates, &symbols, boost, about_symbol);
        }
    }
    for (chunk, score) in &mut candidates {
        *score *= path_penalty(path(index, *chunk));
    }
    select(index, candidates, k)
}

fn path(index: &Index, chunk: u32) -> &str {
    &index.files[index.chunks[chunk as usize].file as usize].path
}

fn max_score(candidates: &[Hit]) -> f64 {
    candidates.iter().map(|hit| hit.1).fold(0.0, f64::max)
}

/// A qualified name, or one identifier that is not a plain lowercase word.
pub fn is_symbol(query: &str) -> bool {
    let plain = query.replace("::", ".").replace("->", ".").replace('\\', ".");
    let identifier = |part: &str| {
        part.starts_with(|c: char| c.is_ascii_alphabetic() || c == '_')
            && part.chars().all(|c| c.is_ascii_alphanumeric() || c == '_')
    };
    plain.split('.').all(identifier) && plain.contains(|c: char| c == '.' || c == '_' || c.is_ascii_uppercase())
}

/// camelCase and `PascalCase` words of a sentence.
fn embedded_symbols(query: &str) -> HashSet<&str> {
    let is_symbol = |word: &&str| {
        let bytes = word.as_bytes();
        let upper_in =
            |from: usize, to: usize| bytes.get(from..to).is_some_and(|b| b.iter().any(u8::is_ascii_uppercase));
        bytes.iter().all(u8::is_ascii_alphanumeric)
            && match bytes {
                [b'A'..=b'Z', b'a'..=b'z', ..] => upper_in(2, bytes.len()),
                [b'a'..=b'z', _, ..] => upper_in(1, bytes.len() - 1),
                _ => false,
            }
    };
    query.split(|c: char| !c.is_alphanumeric() && c != '_').filter(is_symbol).collect()
}

fn boost_coherent_files(index: &Index, candidates: &mut [Hit]) {
    // Per file: the sum of its scores, and the position of its best chunk.
    let mut files: HashMap<u32, (f64, usize)> = HashMap::new();
    for (i, &(chunk, score)) in candidates.iter().enumerate() {
        let (sum, best) = files.entry(index.chunks[chunk as usize].file).or_insert((0.0, i));
        *sum += score;
        if score > candidates[*best].1 {
            *best = i;
        }
    }
    let unit = max_score(candidates) * COHERENCE_BOOST;
    let max_sum = files.values().map(|file| file.0).fold(0.0, f64::max);
    for (sum, best) in files.into_values() {
        candidates[best].1 += unit * sum / max_sum;
    }
}

/// Boost the chunks that define one of `names`: the candidates, and any other chunk in a file whose stem
/// `about_symbol` accepts.
fn boost_definitions(
    index: &Index,
    candidates: &mut Vec<Hit>,
    names: &HashSet<&str>,
    boost: f64,
    about_symbol: impl Fn(&str) -> bool,
) {
    let definition = definition_of(names);
    let stems: Vec<String> = index.files.iter().map(|file| stem(&file.path).to_lowercase()).collect();
    let boost_of = |chunk: &Chunk| {
        let stem = &stems[chunk.file as usize];
        let in_named_file = || names.iter().any(|name| names_symbol(stem, &name.to_lowercase()));
        definition
            .is_match(index.text(chunk))
            .then(|| if in_named_file() { boost * DEFINITION_IN_NAMED_FILE } else { boost })
    };
    for (chunk, score) in candidates.iter_mut() {
        *score += boost_of(&index.chunks[*chunk as usize]).unwrap_or(0.0);
    }
    let known: HashSet<u32> = candidates.iter().map(|hit| hit.0).collect();
    let scanned: Vec<bool> = stems.iter().map(|stem| about_symbol(stem)).collect();
    let others = (0..).zip(&index.chunks).filter(|(i, chunk)| scanned[chunk.file as usize] && !known.contains(i));
    candidates.extend(others.filter_map(|(i, chunk)| Some((i, boost_of(chunk)?))));
}

fn definition_of(names: &HashSet<&str>) -> Regex {
    let names: Vec<String> = names.iter().map(|name| regex::escape(name)).collect();
    let name = format!(r"\s+(?:[A-Za-z_][A-Za-z0-9_]*(?:\.|::))*(?:{})(?:\s|[<({{:\[;]|$)", names.join("|"));
    let pattern = format!(r"(?m)(?:^|\s)(?:(?:{KEYWORDS}){name}|(?i:CREATE (?:TABLE|VIEW|PROCEDURE|FUNCTION){name}))");
    Regex::new(&pattern).expect("the names are escaped")
}

/// Whether a file called `stem` is about the symbol; both lowercase.
fn names_symbol(stem: &str, symbol: &str) -> bool {
    let plain = stem.replace('_', "");
    [stem, &plain].iter().any(|s| *s == symbol || s.trim_end_matches('s') == symbol)
}

fn stem(path: &str) -> &str {
    Path::new(path).file_stem().and_then(|stem| stem.to_str()).unwrap_or_default()
}

/// Boost chunks whose file or directory is called like the words of the query.
fn boost_named_files(index: &Index, candidates: &mut [Hit], query: &str, boost: f64) {
    let words: HashSet<String> = query
        .split(|c: char| !c.is_ascii_alphanumeric() && c != '_')
        .map(|word| word.trim_start_matches(|c: char| c.is_ascii_digit()))
        .filter(|word| word.len() > 2)
        .map(str::to_lowercase)
        .filter(|word| !STOPWORDS.split(' ').any(|stopword| stopword == word))
        .collect();
    if words.is_empty() {
        return;
    }
    for (chunk, score) in candidates {
        let path = Path::new(path(index, *chunk));
        let dir = path.parent().and_then(Path::file_name).and_then(|dir| dir.to_str()).unwrap_or_default();
        let stem = path.file_stem().and_then(|stem| stem.to_str()).unwrap_or_default();
        let parts: Vec<String> = [stem, dir].into_iter().filter(|name| !name.is_empty()).flat_map(name_parts).collect();
        let matches = |word: &&String| {
            parts.iter().any(|part| {
                let (short, long) = if word.len() <= part.len() { (*word, part) } else { (part, *word) };
                short == long || (short.chars().count() >= 3 && long.starts_with(short.as_str()))
            })
        };
        let ratio = words.iter().filter(matches).count() as f64 / words.len() as f64;
        if ratio >= MIN_WORD_MATCH {
            *score += boost * ratio;
        }
    }
}

/// The lowercase name and, if it has several, its parts: `HandlerStack` gives `handlerstack`, `handler`, `stack`.
fn name_parts(name: &str) -> Vec<String> {
    let mut parts: Vec<String> = if name.contains('_') {
        name.split('_').filter(|part| !part.is_empty()).map(str::to_lowercase).collect()
    } else {
        camel_parts(name)
    };
    if parts.len() < 2 {
        parts.clear();
    }
    parts.push(name.to_lowercase());
    parts
}

/// `getHTTPResponse2` gives `get`, `http`, `response`, `2`.
fn camel_parts(name: &str) -> Vec<String> {
    let bytes = name.as_bytes();
    let run = |from: usize, class: fn(&u8) -> bool| bytes[from..].iter().take_while(|b| class(b)).count();
    let mut parts = Vec::new();
    let mut at = 0;
    while at < bytes.len() {
        let upper = run(at, u8::is_ascii_uppercase);
        let lower = run(at + upper, u8::is_ascii_lowercase);
        let len = match (upper, lower) {
            (0, 0) => run(at, u8::is_ascii_digit),
            (0 | 1, _) | (_, 0) => upper + lower,
            // The last capital starts the next part.
            _ => upper - 1,
        };
        if len > 0 {
            parts.push(name[at..at + len].to_ascii_lowercase());
        }
        at += len.max(1);
    }
    parts
}

fn path_penalty(path: &str) -> f64 {
    let in_dir = |names: &[&str]| path.split('/').any(|part| names.contains(&part));
    let name = path.rsplit('/').next().unwrap_or(path);
    let mut penalty = 1.0;
    if is_test_file(name) || in_dir(&["test", "tests", "__tests__", "spec", "testing"]) {
        penalty *= 0.3;
    }
    if matches!(name, "__init__.py" | "package-info.java") {
        penalty *= 0.5;
    }
    if in_dir(&["compat", "_compat", "legacy"]) {
        penalty *= 0.3;
    }
    if in_dir(&["example", "examples", "_example", "_examples", "doc_src", "docs_src"]) {
        penalty *= 0.3;
    }
    if name.ends_with(".d.ts") {
        penalty *= 0.7;
    }
    penalty
}

fn is_test_file(name: &str) -> bool {
    let Some((stem, extension)) = name.rsplit_once('.') else { return false };
    let (prefix, suffixes): (&str, &[&str]) = match extension {
        "py" | "cpp" | "c" | "dart" => ("test_", &["_test"]),
        "go" => ("", &["_test"]),
        "java" | "cs" => ("", &["Test", "Tests"]),
        "php" => ("", &["Test"]),
        "rb" => ("", &["_spec", "_test"]),
        "js" | "jsx" | "ts" | "tsx" => ("", &[".test", ".spec"]),
        "kt" | "swift" => ("", &["Test", "Tests", "Spec"]),
        "scala" => ("", &["Spec", "Suite", "Test"]),
        "lua" => ("test_", &["_spec", "_test"]),
        _ => ("", &[]),
    };
    let helper = stem.starts_with("test_helper")
        && !extension.is_empty()
        && extension.chars().all(|c| c.is_alphanumeric() || c == '_');
    helper || (!prefix.is_empty() && stem.starts_with(prefix)) || suffixes.iter().any(|suffix| stem.ends_with(suffix))
}

/// Take the best chunks in order; each further chunk of the same file counts for less.
fn select(index: &Index, mut candidates: Vec<Hit>, k: usize) -> Vec<Hit> {
    candidates.sort_by(|a, b| b.1.total_cmp(&a.1));
    let mut taken: HashMap<u32, i32> = HashMap::new();
    let mut selected: Vec<Hit> = Vec::new();
    for (chunk, score) in candidates {
        if selected.len() >= k && selected.iter().all(|hit| score <= hit.1) {
            break;
        }
        let before = taken.entry(index.chunks[chunk as usize].file).or_default();
        selected.push((chunk, score * SAME_FILE_DECAY.powi(*before)));
        *before += 1;
    }
    selected.sort_by(|a, b| b.1.total_cmp(&a.1));
    selected.truncate(k);
    selected
}

// Expected values are semble's own answers to the same inputs.
#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn symbols_are_told_from_words() {
        for symbol in ["Session", "get_user", "getUser", "HTTP", "_x", "foo_", "A::B", "a.b", "a->b.c", "A\\B"] {
            assert!(is_symbol(symbol), "{symbol}");
        }
        for words in ["session", "foo2", "a:::b", "a.", "2fa", "a-b", "how x", "é_x", "a.b()"] {
            assert!(!is_symbol(words), "{words}");
        }
        let sentence =
            "does StateManager use getUser or HTTPServer and parseX iOS my_fooBar Foo fooBarB aB éFooBar fB2";
        assert_eq!(embedded_symbols(sentence), HashSet::from(["StateManager", "getUser", "iOS", "fooBarB", "fB2"]));
    }

    #[test]
    fn names_split_into_parts() {
        assert_eq!(name_parts("HandlerStack"), ["handler", "stack", "handlerstack"]);
        assert_eq!(name_parts("getHTTPResponse2"), ["get", "http", "response", "2", "gethttpresponse2"]);
        assert_eq!(name_parts("my_func"), ["my", "func", "my_func"]);
        assert_eq!(name_parts("HTTPs"), ["htt", "ps", "https"]);
        assert_eq!(name_parts("a-bC"), ["a", "b", "c", "a-bc"]);
        for single in ["simple", "__init__", "_x", "éfoo"] {
            assert_eq!(name_parts(single), [single]);
        }
    }

    #[test]
    fn definitions_are_recognised() {
        let defines = |text: &str, name: &str| definition_of(&HashSet::from([name])).is_match(text);
        assert!(defines("  pub struct Foo<T> {", "Foo"));
        assert!(defines("defmodule Phoenix.Router do", "Router"));
        assert!(defines("function a.b::foo;", "foo"));
        assert!(defines("class\nFoo", "Foo"));
        assert!(defines("Create Table Users (", "users"));
        assert!(defines("create view app.users as", "users"));
        assert!(!defines("subclass Foo", "Foo"));
        assert!(!defines("class Foobar", "Foo"));
        assert!(!defines("Class Foo", "Foo"));
        assert!(!defines("(class Foo", "Foo"));
        assert!(!defines("CREATE  TABLE users", "users"));
    }

    #[test]
    fn unlikely_paths_are_penalised() {
        let test = "test_a.py src/a_test.go a/FooTests.java x/foo.test.tsx FooSpec.kt BarSuite.scala test_helpers_x.go \
            tests/a.rs pkg/testing/a.rs Test.php foo_spec.lua test_x.cpp examples/a.ts docs_src/a.py";
        let plain = "src/a.py latest/a.py contest.py test.py a/test.c test_x.rb docs/a.py test_helper";
        for (paths, penalty) in [(test, 0.3), (plain, 1.0), ("a/__init__.py package-info.java", 0.5), ("x.d.ts", 0.7)] {
            for path in paths.split(' ') {
                assert!((path_penalty(path) - penalty).abs() < 1e-12, "{path}");
            }
        }
        assert!((path_penalty("legacy/tests/x.d.ts") - 0.3 * 0.3 * 0.7).abs() < 1e-12);
    }
}
