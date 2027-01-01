//! Differential test against the reference in Python, stage by stage. The reference of chunks and definitions is recipe.py
//! of experiments/017-consolidation (expected values: experiments/019-recipe-port/reference.py), that of a query is
//! recipe.py of experiments/024-one-recipe (experiments/028-recipe-024-port/reference.py) with the vectors of
//! experiments/037-tune-otp-juju, the names of experiments/040-symbol-repair and what final043.py of
//! experiments/043-tune-gravitino-velox adds. That of its results is final043.py too.

use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::path::Path;

use serde_json::{Value, json};
use tree_sitter::Parser;

use super::chunk::{self, Lines};
use super::index::Index;
use super::lang;
use super::rank::{Query, Search};
use super::stem::stem;
use super::syntax::{Kinds, Syntax};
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
    let mut definitions = tree.map_or_default(|tree| Syntax::of(&tree, text, &mut Kinds::default()).definitions);
    definitions.sort_by(|a, b| (&a.name, a.line).cmp(&(&b.name, b.line)));
    (chunks, definitions.into_iter().map(|d| json!([d.name, d.line])).collect())
}

/// Calls `differs` with the path, the stage and both values for every file that is not as in the reference.
fn compare_files(reference: &Value, root: &Path, mut differs: impl FnMut(&str, &str, &[Value], &[Value])) {
    let files = reference["files"].as_object().unwrap();
    assert!(!files.is_empty(), "no reference files");
    for (path, expected) in files {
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
    let golden = |name: &str| {
        let terms = read_json(&Path::new("experiments").join(name).join("golden.json"))["terms"].take();
        assert!(!terms.as_object().unwrap().is_empty(), "no reference terms in {name}");
        terms
    };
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

// Per stage and extension: files, different files, rows of the reference.
type Table = BTreeMap<(String, String), [usize; 3]>;

fn count_reference(table: &mut Table, reference: &Value) {
    for (path, expected) in reference["files"].as_object().unwrap() {
        for stage in ["chunks", "definitions"] {
            let count = expected[stage].as_array().unwrap().len();
            let row = table.entry((stage.into(), lang::extension(path))).or_default();
            row[0] += 1;
            row[2] += count;
        }
    }
}

#[test]
fn reference_counts_include_files_without_definitions() {
    let mut table = Table::new();
    count_reference(
        &mut table,
        &json!({"files": {
            "a.h": {"chunks": [1, 2], "definitions": ["a"]},
            "b.h": {"chunks": [3], "definitions": []}
        }}),
    );
    assert_eq!(table[&("chunks".into(), "h".into())], [2, 0, 3]);
    assert_eq!(table[&("definitions".into(), "h".into())], [2, 0, 1]);
}

/// After `reference.py bench`: `cargo test --release -- --ignored --nocapture benchmark_trees`.
#[test]
#[ignore = "needs the benchmark repositories"]
fn benchmark_trees() {
    let dir = Path::new("experiments/_cache/019");
    let stems = fs::read_to_string(dir.join("stems.txt")).unwrap();
    let wrong: Vec<_> = stems.lines().filter(|line| line.split_once(' ').is_none_or(|(a, b)| stem(a) != b)).collect();
    println!("stems: {} of {} differ: {:?}", wrong.len(), stems.lines().count(), &wrong[..wrong.len().min(20)]);

    let mut table = Table::new();
    for entry in fs::read_dir(dir.join("reference")).unwrap() {
        let reference = read_json(&entry.unwrap().path());
        count_reference(&mut table, &reference);
        let root = Path::new(reference["root"].as_str().unwrap()).canonicalize().unwrap();
        let found = Rules::new(&root, false).walk().unwrap().into_iter();
        let found: BTreeSet<_> = found.map(|file| file.path.into_owned()).collect();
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
    for ((stage, extension), [files, different, rows]) in table.iter().filter(|(_, row)| row[1] > 0) {
        println!("TABLE {stage} .{extension}: {different} of {files} files differ, {rows} {stage}");
    }
}

/// Every stage of a query in the form of the reference.
fn stages(index: &Index, text: &str) -> Value {
    let query = Query::new(text);
    let search = Search::new(index, &query);
    let candidates = search.candidates().unwrap();
    let path = |file: usize| index.files[file].path.as_str();
    let best = candidates.pool.iter().take(10).map(|&((file, chunk), score)| {
        let chunk = &index.outline(file).unwrap().chunks[chunk];
        json!([path(file), chunk.start_line, chunk.end_line, score])
    });
    let best: Vec<Value> = best.collect();
    let features = candidates.files.iter().zip(&candidates.features).map(|(&file, f)| {
        let old = [f.bm, f.dens, f.shimmer, f.file_vec, f.def_name, f.lang, f.is_test];
        let new = [f.ex_func, f.extra_frac, f.depth_frac, f.n_lines, f.path_vec, f.doc75, f.quoted];
        (path(file).to_owned(), json!([old.as_slice(), new.as_slice()].concat()))
    });
    let features: serde_json::Map<_, _> = features.collect();
    let (terms, gate) = (json!(candidates.terms), candidates.gate);
    let hits = search.rank(candidates, 10).into_iter();
    let hits: Vec<_> = hits.map(|h| json!([path(h.file), h.chunk.start_line, h.chunk.end_line, h.score])).collect();
    json!({"query": text, "terms": terms, "gate": gate, "bm25f": best, "files": features, "hits": hits})
}

/// Whether two values are the same but for the last digits of numbers.
fn is_close(a: &Value, b: &Value) -> bool {
    match (a, b) {
        (Value::Number(a), Value::Number(b)) => (a.as_f64().unwrap() - b.as_f64().unwrap()).abs() < 1e-4,
        (Value::Array(a), Value::Array(b)) => a.len() == b.len() && a.iter().zip(b).all(|(a, b)| is_close(a, b)),
        (Value::Object(a), Value::Object(b)) => {
            a.len() == b.len() && a.iter().all(|(key, a)| b.get(key).is_some_and(|b| is_close(a, b)))
        }
        _ => a == b,
    }
}

#[test]
fn every_stage_of_a_query_matches_the_reference() {
    let root = Path::new(FIXTURE).join("repo").canonicalize().unwrap();
    let index = Index::in_memory(&Rules::new(&root, false)).unwrap();
    let reference = read_json(&Path::new(FIXTURE).join("reference-043.json"));
    let queries = reference["queries"].as_array().unwrap();
    assert!(!queries.is_empty(), "no reference queries");
    for expected in queries {
        let ours = stages(&index, expected["query"].as_str().unwrap());
        for stage in ["terms", "gate", "bm25f", "files"] {
            let (ours, expected_stage) = (&ours[stage], &expected[stage]);
            assert!(is_close(ours, expected_stage), "{}: {stage}\n{ours}\n{expected_stage}", expected["query"]);
        }
    }
}

/// The last step, against final043.py of experiments/043-tune-gravitino-velox.
#[test]
fn the_results_match_the_prototype() {
    let root = Path::new(FIXTURE).join("repo").canonicalize().unwrap();
    let index = Index::in_memory(&Rules::new(&root, false)).unwrap();
    let reference = read_json(&Path::new(FIXTURE).join("results-043.json"));
    let results = reference.as_object().unwrap();
    assert!(!results.is_empty(), "no reference results");
    for (text, expected) in results {
        let hits = super::rank::search(&index, &Query::new(text), 10).unwrap().into_iter();
        let hits = hits.map(|hit| json!([index.files[hit.file].path, hit.chunk.start_line, hit.chunk.end_line]));
        assert_eq!(hits.collect::<Vec<_>>(), *expected.as_array().unwrap(), "{text}");
    }
}

/// Writes the stages of all benchmark queries for compare.py: `cargo test --release -- --ignored benchmark_queries`.
#[test]
#[ignore = "needs the benchmark repositories"]
fn benchmark_queries() {
    let dir = Path::new("experiments/_cache/019");
    for (scope, hidden) in [("ours", false), ("ours-hidden", true)] {
        fs::create_dir_all(dir.join(scope)).unwrap();
        for entry in fs::read_dir(dir.join("reference")).unwrap() {
            let path = entry.unwrap().path();
            let reference = read_json(&path);
            let root = Path::new(reference["root"].as_str().unwrap()).canonicalize().unwrap();
            let index = Index::in_memory(&Rules::new(&root, hidden)).unwrap();
            let queries = reference["queries"].as_array().unwrap().iter();
            let queries: Vec<_> = queries.map(|query| stages(&index, query["query"].as_str().unwrap())).collect();
            fs::write(dir.join(scope).join(path.file_name().unwrap()), json!(queries).to_string()).unwrap();
        }
    }
}
