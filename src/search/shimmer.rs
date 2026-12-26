//! Shimmer, a static sparse model: the sum of one row per token, read in place from tables in the binary (see
//! build.rs). It scores the text of the best chunks; experiments/001-semble has the formula.

// Token counts and ids are far below the 2^24 that f32 holds exactly.
#![allow(clippy::cast_precision_loss)]

use super::tokens::tokens;

macro_rules! table {
    ($name:literal) => {
        include_bytes!(concat!(env!("OUT_DIR"), "/", $name)).as_chunks::<8>().0
    };
}

static VOCAB: &[[u8; 8]] = table!("sparse.vocab");
/// Per token: index of its first code (u32), its own value among them (f32). One more entry closes the last row.
static TOKENS: &[[u8; 8]] = table!("sparse.tokens");
/// Codes: token (u32), value (f32).
static CODES: &[[u8; 8]] = table!("sparse.codes");

const K1: f32 = 0.2;
const POOL_EXPONENT: f32 = 0.7;
const LENGTH_EXPONENT: f32 = 0.4;

// The casts take the two halves.
#[allow(clippy::cast_possible_truncation)]
fn u32_f32(record: [u8; 8]) -> (u32, f32) {
    let bits = u64::from_le_bytes(record);
    (bits as u32, f32::from_bits((bits >> 32) as u32))
}

/// The different tokens of a query, sorted, with their weights.
pub struct Query(Vec<(u32, f32)>);

impl Query {
    pub fn new(text: &str) -> Self {
        let mut tokens = tokens(VOCAB, text);
        tokens.sort_unstable();
        // A token of a query stands only for itself.
        let weigh = |same: &[u32]| (same[0], (same.len() as f32).sqrt() * u32_f32(TOKENS[same[0] as usize]).1);
        Self(tokens.chunk_by(PartialEq::eq).map(weigh).collect())
    }

    /// Adds the tokens of another query, which count by `share`.
    pub fn add(&mut self, other: &Self, share: f32) {
        for &(token, weight) in &other.0 {
            match self.0.binary_search_by_key(&token, |(token, _)| *token) {
                Ok(at) => self.0[at].1 += share * weight,
                Err(at) => self.0.insert(at, (token, share * weight)),
            }
        }
    }

    pub fn score(&self, text: &str) -> f32 {
        let (mut length, mut sums) = (0.0, vec![0.0; self.0.len()]);
        for token in tokens(VOCAB, text) {
            let (start, own) = u32_f32(TOKENS[token as usize]);
            let (end, _) = u32_f32(TOKENS[token as usize + 1]);
            length += own;
            for &code in &CODES[start as usize..end as usize] {
                let (related, value) = u32_f32(code);
                if let Ok(at) = self.0.binary_search_by_key(&related, |(token, _)| *token) {
                    sums[at] += value;
                }
            }
        }
        let length_norm = length.max(1.0).powf(-LENGTH_EXPONENT);
        let score = |(sum, (_, weight)): (f32, &(u32, f32))| {
            let found = sum.powf(POOL_EXPONENT) * length_norm;
            weight * found * (K1 + 1.0) / (found + K1)
        };
        sums.into_iter().zip(&self.0).map(score).sum()
    }
}
