//! Differential tests against semble itself, stage by stage: on the small repo in tests/search, and on the benchmark
//! repos if there is a dump of them. experiments/011-rust-semble-port/dump_semble.py writes the expected values.

use std::fs;
use std::path::Path;
use std::time::Instant;

use serde_json::{Value, json};

use super::index::{self, Index};
use super::model::Tokens;
use super::query::{self, Query};
use super::walk::Rules;

const FIXTURE: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/tests/search");
/// Rounding differs: numpy adds and raises to powers in another order and width.
const ROUNDING: f64 = 1e-5;

fn in_memory(root: &Path) -> Index {
    Index::in_memory(&Rules::new(root, root)).unwrap()
}

fn read_json(path: &Path) -> Value {
    serde_json::from_slice(&fs::read(path).unwrap()).unwrap()
}

/// Whether the chunk tables are equal; prints the first differences.
fn same_chunks(index: &Index, expected: &Value) -> bool {
    let expected = expected["chunks"].as_array().unwrap();
    let ours: Vec<Value> = (0..index.len)
        .map(|chunk| (index.path(chunk), index.chunk(chunk)))
        .map(|(path, c)| json!([path, c.start_line, c.end_line, c.end - c.start]))
        .collect();
    ours.iter().zip(expected).filter(|(a, b)| a != b).take(3).for_each(|(a, b)| println!("  ours {a}, semble {b}"));
    ours == *expected
}

/// Checks the scores of both retrievers, and the final scores that our fusion gives to semble's own candidates: equal
/// chunks have equal scores, and their order is an accident of numpy's sort that we do not reproduce. Returns the number
/// of queries where that accident changes our final ranking.
fn check_rankings(index: &Index, expected: &Value) -> usize {
    let hits = |list: &Value| -> Vec<(u32, f64)> {
        let chunk = |hit: &Value| u32::try_from(hit[0].as_u64().unwrap()).unwrap();
        list.as_array().unwrap().iter().map(|hit| (chunk(hit), hit[1].as_f64().unwrap())).collect()
    };
    let same_scores = |ours: &[(u32, f64)], expected: &[(u32, f64)], tolerance: f64| {
        ours.len() == expected.len() && ours.iter().zip(expected).all(|(a, b)| (a.1 - b.1).abs() <= tolerance)
    };
    let mut changed = 0;
    for q in expected["queries"].as_array().unwrap() {
        let text = q["query"].as_str().unwrap();
        let query = Query::new(text);
        for (stage, ours) in
            [("sparse", query::sparse(index, &query, 50)), ("dense", query::dense(index, &query, 50).unwrap())]
        {
            let ours: Vec<_> = ours.into_iter().map(|(chunk, score)| (chunk, f64::from(score))).collect();
            let expected = hits(&q[stage]);
            assert!(same_scores(&ours, &expected, ROUNDING), "{text}: {stage}\n{ours:?}\n{expected:?}");
        }
        let candidates = |stage: &str| hits(&q[stage]).into_iter().map(|(chunk, _)| (chunk, 0.0)).collect::<Vec<_>>();
        let (fused, expected) =
            (query::fuse(index, text, &candidates("dense"), &candidates("sparse"), 10), hits(&q["final"]));
        assert!(same_scores(&fused, &expected, 1e-12), "{text}: final\n{fused:?}\n{expected:?}");
        changed += usize::from(!same_scores(&query::search(index, &query, 10).unwrap(), &expected, 1e-12));
    }
    changed
}

#[test]
fn every_stage_matches_semble_on_the_fixture() {
    let index = in_memory(&Path::new(FIXTURE).join("repo").canonicalize().unwrap());
    let expected = read_json(&Path::new(FIXTURE).join("semble.json"));
    assert!(same_chunks(&index, &expected));
    assert_eq!(check_rankings(&index, &expected), 0);
}

#[test]
fn tokens_match_the_reference_tokenizer() {
    for case in read_json(&Path::new(FIXTURE).join("tokenizer.json")).as_array().unwrap() {
        let tokens = Tokens::of(case["text"].as_str().unwrap());
        assert_eq!(json!(tokens.dense), case["dense"], "{}", case["text"]);
        assert_eq!(json!(tokens.sparse), case["sparse"], "{}", case["text"]);
    }
}

/// `SEMBLE_DUMP=DIR cargo test --release benchmark_repos -- --ignored --nocapture`
#[test]
#[ignore = "needs a dump of semble's results on the benchmark repos"]
fn every_stage_matches_semble_on_the_benchmark_repos() {
    let dump = std::env::var("SEMBLE_DUMP").expect("SEMBLE_DUMP");
    let mut names: Vec<_> = fs::read_dir(&dump).unwrap().map(|entry| entry.unwrap().path()).collect();
    names.retain(|path| path.extension().is_some_and(|extension| extension == "json"));
    names.sort();
    let mut other_chunks = Vec::new();
    for path in names {
        let name = path.file_stem().unwrap().to_str().unwrap().to_owned();
        let expected = read_json(&path);
        let started = Instant::now();
        let index = in_memory(Path::new(expected["root"].as_str().unwrap()));
        let build = started.elapsed();
        if !same_chunks(&index, &expected) {
            println!("{name}: other chunks");
            other_chunks.push(name);
            continue;
        }
        check_tokens(&index, &path);
        let queries = expected["queries"].as_array().unwrap();
        let started = Instant::now();
        for q in queries {
            query::search(&index, &Query::new(q["query"].as_str().unwrap()), 10).unwrap();
        }
        let mean = started.elapsed() / u32::try_from(queries.len()).unwrap();
        let changed = check_rankings(&index, &expected);
        println!(
            "{name}: {} chunks, ties change {changed} of {} queries, build {build:.1?}, query {mean:.2?}",
            index.len,
            queries.len()
        );
    }
    // One .bat and one .pl file: we have no grammar for them and cut them by lines.
    assert_eq!(other_chunks, ["bash-it", "curl"]);
}

fn check_tokens(index: &Index, dump: &Path) {
    let ids = |extension: &str| {
        let bytes = fs::read(dump.with_extension(extension)).unwrap();
        let ids: Vec<u32> = bytes.as_chunks::<4>().0.iter().map(|b| u32::from_le_bytes(*b)).collect();
        ids.into_iter()
    };
    let (mut dense, mut sparse) = (ids("dense.ids"), ids("sparse.ids"));
    let next = |ids: &mut std::vec::IntoIter<u32>| -> Vec<u32> {
        let count = ids.next().unwrap() as usize;
        ids.take(count).collect()
    };
    for chunk in 0..index.len {
        let mut tokens = Tokens::of(index.text(chunk));
        assert_eq!(tokens.dense, next(&mut dense));
        tokens.add(&index::path_text(Path::new(index.path(chunk))));
        assert_eq!(tokens.sparse, next(&mut sparse));
    }
}
