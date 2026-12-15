//! Differential test against semble itself, stage by stage, on the small repo in tests/search.
//! experiments/011-rust-semble-port/dump_semble.py writes the expected values.

use std::fs;
use std::path::Path;

use serde_json::{Value, json};

use super::index::Index;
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

/// Checks the scores of both retrievers, and the final scores that our fusion gives to semble's own candidates: equal
/// chunks have equal scores, and their order is an accident of numpy's sort that we do not reproduce.
fn check_rankings(index: &Index, expected: &Value) {
    let hits = |list: &Value| -> Vec<(u32, f64)> {
        let chunk = |hit: &Value| u32::try_from(hit[0].as_u64().unwrap()).unwrap();
        list.as_array().unwrap().iter().map(|hit| (chunk(hit), hit[1].as_f64().unwrap())).collect()
    };
    let same_scores = |ours: &[(u32, f64)], expected: &[(u32, f64)], tolerance: f64| {
        ours.len() == expected.len() && ours.iter().zip(expected).all(|(a, b)| (a.1 - b.1).abs() <= tolerance)
    };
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
        // The fixture has no such ties.
        let ours = query::search(index, &query, 10).unwrap();
        assert!(same_scores(&ours, &expected, 1e-12), "{text}: search\n{ours:?}\n{expected:?}");
    }
}

#[test]
fn every_stage_matches_semble_on_the_fixture() {
    let index = in_memory(&Path::new(FIXTURE).join("repo").canonicalize().unwrap());
    let expected = read_json(&Path::new(FIXTURE).join("semble.json"));
    let chunks: Vec<Value> = (0..index.len)
        .map(|chunk| (index.path(chunk), index.chunk(chunk)))
        .map(|(path, c)| json!([path, c.start_line, c.end_line, c.end - c.start]))
        .collect();
    assert_eq!(json!(chunks), expected["chunks"]);
    check_rankings(&index, &expected);
}

#[test]
fn tokens_match_the_reference_tokenizer() {
    for case in read_json(&Path::new(FIXTURE).join("tokenizer.json")).as_array().unwrap() {
        let tokens = Tokens::of(case["text"].as_str().unwrap());
        assert_eq!(json!(tokens.dense), case["dense"], "{}", case["text"]);
        assert_eq!(json!(tokens.sparse), case["sparse"], "{}", case["text"]);
    }
}
