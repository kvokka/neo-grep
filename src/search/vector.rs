//! blink-code-16M-int8, a static dense model: the direction of a text is the mean of one row per token, read in place
//! from tables in the binary (see build.rs).

use num_traits::ToPrimitive;

use super::tokens::tokens;

pub const DIM: usize = 256;

static ROWS: &[[u8; DIM]] = include_bytes!(concat!(env!("OUT_DIR"), "/dense.rows")).as_chunks::<DIM>().0;
static VOCAB: &[[u8; 8]] = include_bytes!(concat!(env!("OUT_DIR"), "/dense.vocab")).as_chunks::<8>().0;

/// The direction of a text, at length one. Zeros when it has no known token.
pub fn direction(text: &str) -> [f32; DIM] {
    let mut sums = [0_i32; DIM];
    for token in tokens(VOCAB, text) {
        for (sum, &value) in sums.iter_mut().zip(&ROWS[token as usize]) {
            *sum += i32::from(value.cast_signed());
        }
    }
    let vector = sums.map(|sum| sum.to_f32().unwrap());
    let norm = length(vector.iter().copied());
    vector.map(|x| x / norm)
}

fn length(vector: impl Iterator<Item = f32>) -> f32 {
    vector.map(|x| x * x).sum::<f32>().sqrt().max(1e-9)
}

/// The direction of a file as the index keeps it: the largest value is 127. A token counts with the root of how often the
/// file has it, or the few that are everywhere would decide.
pub fn of_file(text: &str) -> Vec<i8> {
    let mut tokens = tokens(VOCAB, text);
    tokens.sort_unstable();
    let mut sums = [0.0_f32; DIM];
    for same in tokens.chunk_by(PartialEq::eq) {
        let weight = same.len().to_f32().unwrap().sqrt();
        for (sum, &value) in sums.iter_mut().zip(&ROWS[same[0] as usize]) {
            *sum += weight * f32::from(value.cast_signed());
        }
    }
    let max = sums.iter().fold(1e-9, |max: f32, x| max.max(x.abs()));
    sums.iter().map(|x| (x * 127.0 / max).round_ties_even().to_i8().expect("normalized to ±127")).collect()
}

/// The cosine of two directions.
pub fn product(a: &[f32; DIM], b: &[f32; DIM]) -> f64 {
    f64::from(a.iter().zip(b).map(|(a, b)| a * b).sum::<f32>())
}

/// `query` is a direction.
pub fn cosine(query: &[f32; DIM], file: &[i8]) -> f64 {
    let product: f32 = query.iter().zip(file).map(|(a, b)| a * f32::from(*b)).sum();
    f64::from(product / length(file.iter().map(|x| f32::from(*x))))
}
