//! The query stage: sparse and dense candidates, fused by rank.

// Chunk numbers fit u32 (see index.rs) and ranks are far below 2^52.
#![allow(clippy::cast_possible_truncation, clippy::cast_precision_loss)]

use std::collections::HashMap;

use super::index::Index;
use super::model::{self, DIM, Tokens};
use super::rank;

/// Candidates taken from each retriever per requested result.
const OVERFETCH: usize = 5;
const RRF_K: f64 = 60.0;
/// Weight of the dense ranking; the sparse one gets the rest.
const DENSE_WEIGHT: f64 = 0.5;
const DENSE_WEIGHT_SYMBOL: f64 = 0.3;

/// A chunk number and its score.
pub type Hit = (u32, f64);

/// The `k` best chunks for the query, best first.
pub fn search(index: &Index, query: &str, k: usize) -> Vec<Hit> {
    let query = query.trim();
    let tokens = Tokens::of(query);
    let (dense, sparse) = (dense(index, &tokens, k * OVERFETCH), sparse(index, &tokens, k * OVERFETCH));
    fuse(index, query, &dense, &sparse, k)
}

/// Joins the two rankings by rank alone, then reranks.
pub fn fuse(index: &Index, query: &str, dense: &[(u32, f32)], sparse: &[(u32, f32)], k: usize) -> Vec<Hit> {
    let dense_weight = if rank::is_symbol(query) { DENSE_WEIGHT_SYMBOL } else { DENSE_WEIGHT };
    let mut fused: HashMap<u32, f64> = HashMap::new();
    for (ranking, weight) in [(dense, dense_weight), (sparse, 1.0 - dense_weight)] {
        for (i, &(chunk, _)) in ranking.iter().enumerate() {
            *fused.entry(chunk).or_default() += weight * (1.0 / (RRF_K + (i + 1) as f64));
        }
    }
    let mut candidates: Vec<Hit> = fused.into_iter().collect();
    // Later steps resolve ties by this order.
    candidates.sort_unstable_by_key(|&(chunk, _)| (index.chunks[chunk as usize].start_line, chunk));
    rank::rerank(index, query, candidates, k)
}

pub fn dense(index: &Index, tokens: &Tokens, count: usize) -> Vec<(u32, f32)> {
    let query = model::dense_vector(&tokens.dense);
    let scores = index.vectors.as_chunks::<DIM>().0.iter().map(|vector| model::dot(vector, &query));
    best((0..).zip(scores).collect(), count)
}

pub fn sparse(index: &Index, tokens: &Tokens, count: usize) -> Vec<(u32, f32)> {
    let mut scores = vec![0.0; index.chunks.len()];
    for (token, weight) in model::sparse_query(&tokens.sparse) {
        let range = index.offsets[token as usize] as usize..index.offsets[token as usize + 1] as usize;
        for &(chunk, posting) in &index.postings[range] {
            scores[chunk as usize] += weight * posting;
        }
    }
    best((0..).zip(scores).filter(|&(_, score)| score > 0.0).collect(), count)
}

fn best(mut scored: Vec<(u32, f32)>, count: usize) -> Vec<(u32, f32)> {
    let order = |a: &(u32, f32), b: &(u32, f32)| b.1.total_cmp(&a.1).then(a.0.cmp(&b.0));
    if count < scored.len() {
        scored.select_nth_unstable_by(count, order);
        scored.truncate(count);
    }
    scored.sort_unstable_by(order);
    scored
}
