//! The query stage: sparse and dense candidates, fused by rank.

// Chunk numbers fit u32 (see index.rs) and ranks are far below 2^52.
#![allow(clippy::cast_possible_truncation, clippy::cast_precision_loss)]

use std::collections::HashMap;
use std::io;

use super::index::{File, Index, Source};
use super::model::{self, DIM, Estimator, Tokens, unit};
use super::rank;
use crate::scope::{par_map, trace};

/// Candidates taken from each retriever per requested result.
const OVERFETCH: usize = 5;
const RRF_K: f64 = 60.0;
/// Weight of the dense ranking; the sparse one gets the rest.
const DENSE_WEIGHT: f64 = 0.5;
const DENSE_WEIGHT_SYMBOL: f64 = 0.3;

/// The stored chunks with the best estimates get an exact dense score. This many lose a chunk of the dense top 50 for one
/// query in 240 on 169k chunks, and none of the top 25 (experiments/016). `NG_EXACT` scores all of them.
const RESCORED: usize = 1024;

/// A query in the form that each retriever needs.
pub struct Query {
    text: String,
    dense: [f32; DIM],
    pub dense_estimator: Estimator,
    /// Tokens with their weights.
    pub sparse: Vec<(u32, f32)>,
}

impl Query {
    pub fn new(text: &str) -> Self {
        let tokens = Tokens::of(text.trim());
        let dense = unit(&model::dense_row(&tokens.dense));
        let sparse = model::sparse_query(&tokens.sparse);
        Self { text: text.trim().to_owned(), dense_estimator: Estimator::new(&dense), dense, sparse }
    }
}

/// A chunk number and its score.
pub type Hit = (u32, f64);

/// The `k` best chunks for the query, best first.
pub fn search(index: &Index, query: &Query, k: usize) -> io::Result<Vec<Hit>> {
    let dense = dense(index, query, k * OVERFETCH)?;
    let sparse = sparse(index, query, k * OVERFETCH);
    trace("score");
    let hits = fuse(index, &query.text, &dense, &sparse, k);
    trace("rank");
    Ok(hits)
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
    candidates.sort_unstable_by_key(|&(chunk, _)| (index.chunk(chunk).start_line, chunk));
    rank::rerank(index, query, candidates, k)
}

pub fn dense(index: &Index, query: &Query, count: usize) -> io::Result<Vec<(u32, f32)>> {
    let fresh = index.files.iter().flat_map(|file| {
        let rows =
            if let Source::Fresh(first) = file.source { first as usize..(first + file.count) as usize } else { 0..0 };
        (file.first..).zip(&index.fresh.rows[rows])
    });
    let mut scored: Vec<(u32, f32)> = fresh.map(|(chunk, row)| (chunk, model::dot(&unit(row), &query.dense))).collect();
    if let Some(store) = &index.store {
        let first_stored =
            |file: &File| if let Source::Stored(record) = file.source { store.records[record].first } else { 0 };
        let estimates = index.files.iter().flat_map(|file| {
            let count = if let Source::Stored(_) = file.source { file.count } else { 0 };
            (file.first..).zip(index.scores.dense[first_stored(file) as usize..][..count as usize].iter().copied())
        });
        let is_exact = std::env::var_os("NG_EXACT").is_some();
        let chunks = best(estimates, if is_exact { index.len as usize } else { RESCORED.max(2 * count) });
        let in_store = |(chunk, _)| {
            let file = &index.files[index.file_of(chunk)];
            (chunk, first_stored(file) + (chunk - file.first))
        };
        let chunks: Vec<(u32, u32)> = chunks.into_iter().map(in_store).collect();
        let rescore = |(): &mut (), &(chunk, stored): &(u32, u32)| {
            Some(store.row(stored).map(|row| (chunk, model::dot(&unit(&row), &query.dense))))
        };
        let threads = std::thread::available_parallelism().map_or(1, std::num::NonZero::get);
        for hit in par_map(threads, &chunks, |_| 1, || (), rescore) {
            scored.push(hit?);
        }
    }
    Ok(best(scored.into_iter(), count))
}

pub fn sparse(index: &Index, query: &Query, count: usize) -> Vec<(u32, f32)> {
    let mut fresh = vec![0.0; index.fresh.rows.len()];
    for &(token, weight) in &query.sparse {
        let range = index.fresh.offsets[token as usize] as usize..index.fresh.offsets[token as usize + 1] as usize;
        for &(chunk, posting) in &index.fresh.postings[range] {
            fresh[chunk as usize] += weight * posting;
        }
    }
    let scored = index.files.iter().flat_map(|file| {
        let (scores, first) = match (&file.source, &index.store) {
            (Source::Stored(record), Some(store)) => (&index.scores.sparse, store.records[*record].first),
            (Source::Fresh(first), _) => (&fresh, *first),
            (Source::Stored(_), None) => return (file.first..).zip([].iter().copied()),
        };
        let scores = &scores[first as usize..][..file.count as usize];
        (file.first..).zip(scores.iter().copied())
    });
    best(scored.filter(|&(_, score)| score > 0.0), count)
}

fn best(scored: impl Iterator<Item = (u32, f32)>, count: usize) -> Vec<(u32, f32)> {
    let order = |a: &(u32, f32), b: &(u32, f32)| b.1.total_cmp(&a.1).then(a.0.cmp(&b.0));
    let mut kept: Vec<(u32, f32)> = Vec::new();
    let cut = |kept: &mut Vec<(u32, f32)>| {
        if count < kept.len() {
            kept.select_nth_unstable_by(count, order);
            kept.truncate(count);
        }
    };
    let mut floor = f32::NEG_INFINITY;
    scored.for_each(|hit| {
        if hit.1 >= floor {
            kept.push(hit);
            // Cutting now and then keeps the list short and raises the floor, which stops almost everything.
            if kept.len() > 1024 + 2 * count {
                cut(&mut kept);
                floor = kept.iter().map(|hit| hit.1).fold(f32::INFINITY, f32::min);
            }
        }
    });
    cut(&mut kept);
    kept.sort_unstable_by(order);
    kept
}
