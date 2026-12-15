//! Differential test against recipe.py, the reference of experiments/017-consolidation, stage by stage.
//! experiments/019-recipe-port/reference.py writes the expected values.

use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::Path;

use serde_json::{Value, json};
use tree_sitter::Parser;

use super::chunk::{self, Lines};
use super::lang;
use super::stem::stem;
use super::syntax::Syntax;
use super::walk::Rules;
use super::words::{exact_term, stems, terms};

const FIXTURE: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/tests/recipe");

fn read_json(path: &Path) -> Value {
    serde_json::from_slice(&fs::read(path).unwrap()).unwrap()
}

/// The chunks and the definitions of a file in the form of the reference.
fn file(path: &str, text: &str) -> (Vec<Value>, Vec<Value>) {
    let extension = lang::extension(path);
    let mut parser = Parser::new();
    let tree = lang::grammar(&extension).and_then(|language| {
        parser.set_language(&language).unwrap();
        parser.parse(text, None)
    });
    let chunks = chunk::chunks(&Lines::new(text), lang::name(&extension), tree.as_ref());
    let chunks = chunks.into_iter().map(|c| json!([c.first + 1, c.last + 1, c.header])).collect();
    let mut definitions = tree.map_or_default(|tree| Syntax::of(&tree, text).definitions);
    definitions.sort_by(|a, b| (&a.name, a.line).cmp(&(&b.name, b.line)));
    (chunks, definitions.into_iter().map(|d| json!([d.name, d.line])).collect())
}

/// Calls `differs` with the path, the stage and both values for every file that is not as in the reference.
fn compare_files(reference: &Value, root: &Path, mut differs: impl FnMut(&str, &str, &[Value], &[Value])) {
    for (path, expected) in reference["files"].as_object().unwrap() {
        let text =
            String::from_utf8_lossy(&fs::read(root.join(path)).unwrap()).replace("\r\n", "\n").replace('\r', "\n");
        let (chunks, definitions) = file(path, &text);
        for (stage, ours) in [("chunks", chunks), ("definitions", definitions)] {
            let expected = expected[stage].as_array().unwrap();
            if ours != *expected {
                differs(path, stage, &ours, expected);
            }
        }
    }
}

#[test]
fn chunks_and_definitions_match_the_reference() {
    let reference = read_json(&Path::new(FIXTURE).join("reference.json"));
    let mut different = Vec::new();
    compare_files(&reference, &Path::new(FIXTURE).join("repo"), |path, stage, ours, expected| {
        let pairs = ours.iter().zip(expected).find(|(a, b)| a != b);
        different.push(format!("{path}: {stage}: {pairs:?}, {} and {}", ours.len(), expected.len()));
    });
    assert!(different.is_empty(), "{different:#?}");
}

#[test]
fn terms_match_the_reference() {
    let golden = |name: &str| read_json(&Path::new("experiments").join(name).join("golden.json"))["terms"].take();
    let list = |values: &Value| values.as_array().unwrap().clone();
    for (word, expected) in golden("017-consolidation").as_object().unwrap() {
        let expected = [list(&expected["any field"]), list(&expected["name and stem fields"])].concat();
        let stems = stems(word);
        let exact = exact_term(&stems);
        assert_eq!(json!([terms(stems), vec![exact]].concat()), json!(expected), "{word}");
    }
    for (word, expected) in golden("008-lexical").as_object().unwrap() {
        // With the kind of every term before it.
        let expected: Vec<_> = list(expected).iter().map(|pair| pair[1].clone()).collect();
        let stems = stems(word);
        let exact = exact_term(&stems);
        assert_eq!(json!([terms(stems), vec![exact]].concat()), json!(expected), "{word}");
    }
}

/// After `reference.py bench`: `cargo test --release -- --ignored --nocapture benchmark_trees`.
#[test]
#[ignore = "needs the benchmark repositories"]
fn benchmark_trees() {
    let dir = Path::new("experiments/_cache/019");
    let stems = fs::read_to_string(dir.join("stems.txt")).unwrap();
    let wrong: Vec<_> = stems.lines().filter(|line| line.split_once(' ').is_none_or(|(a, b)| stem(a) != b)).collect();
    println!("stems: {} of {} differ: {:?}", wrong.len(), stems.lines().count(), &wrong[..wrong.len().min(20)]);

    // Per extension and stage: files, different files, rows of the reference, rows that we have too.
    let mut table: BTreeMap<(String, String), [usize; 3]> = BTreeMap::new();
    for entry in fs::read_dir(dir.join("reference")).unwrap() {
        let reference = read_json(&entry.unwrap().path());
        for (path, expected) in reference["files"].as_object().unwrap() {
            let count = expected["chunks"].as_array().unwrap().len();
            let row = table.entry(("chunks".into(), lang::extension(path))).or_default();
            (row[0], row[2]) = (row[0] + 1, row[2] + count);
        }
        let root = Path::new(reference["root"].as_str().unwrap()).canonicalize().unwrap();
        let found: BTreeSet<_> = Rules::new(&root, false).walk().unwrap().into_iter().map(|file| file.path).collect();
        let files: BTreeSet<_> = reference["files"].as_object().unwrap().keys().cloned().collect();
        files.difference(&found).for_each(|path| println!("SCOPE not searched {} {path}", root.display()));
        for path in found.difference(&files) {
            let data = fs::read(root.join(path)).unwrap();
            if data.len() <= 1_000_000 && !data.contains(&0) && !data.trim_ascii().is_empty() {
                println!("SCOPE not in the reference {} {path}", root.display());
            }
        }
        compare_files(&reference, &root, |path, stage, ours, expected| {
            let row = table.entry((stage.into(), lang::extension(path))).or_default();
            row[1] += 1;
            let pair = ours.iter().zip(expected).find(|(a, b)| a != b);
            println!(
                "{stage} {} {}: {} {} {pair:?}",
                lang::extension(path),
                root.join(path).display(),
                ours.len(),
                expected.len()
            );
        });
    }
    for ((stage, extension), [files, different, chunks]) in table.iter().filter(|(_, row)| row[1] > 0) {
        println!("TABLE {stage} .{extension}: {different} of {files} files differ, {chunks} chunks");
    }
}
