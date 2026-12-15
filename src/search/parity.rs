//! Differential test against semble itself, stage by stage, on the small repo in tests/search.
//! experiments/011-rust-semble-port/dump_semble.py writes the expected values.

use std::fs;
use std::path::Path;

use serde_json::{Value, json};

use super::index::{self, Index};
use super::model::Tokens;
use super::query;

const FIXTURE: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/tests/search");
/// Rounding differs: numpy adds and raises to powers in another order and width.
const ROUNDING: f64 = 1e-5;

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
        let tokens = Tokens::of(text);
        for (stage, ours) in
            [("sparse", query::sparse(index, &tokens, 50)), ("dense", query::dense(index, &tokens, 50))]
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
        let ours = query::search(index, text, 10);
        assert!(same_scores(&ours, &expected, 1e-12), "{text}: search\n{ours:?}\n{expected:?}");
    }
}

#[test]
fn every_stage_matches_semble_on_the_fixture() {
    let index = index::build(&Path::new(FIXTURE).join("repo").canonicalize().unwrap()).unwrap();
    let expected = read_json(&Path::new(FIXTURE).join("semble.json"));
    let chunks: Vec<Value> = index
        .chunks
        .iter()
        .map(|c| json!([index.files[c.file as usize].path, c.start_line, c.end_line, c.end - c.start]))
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
