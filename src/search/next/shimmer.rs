//! Shimmer, a static sparse model: the sum of one row per token, read in place from tables in the binary (see
//! build.rs). It scores the text of the best chunks; experiments/001-semble has the formula.

// Token counts and ids are far below the 2^24 that f32 holds exactly.
#![allow(clippy::cast_precision_loss)]

use unicode_categories::UnicodeCategories;
use unicode_normalization_alignments::UnicodeNormalization;

use crate::search::vocab::{CONTINUATION, EMPTY, MAX_PIECE, WORD, finish, step};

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

/// Longer words are unknown, and the model leaves out the unknown token.
const MAX_WORD_CHARS: usize = 100;

const K1: f32 = 0.2;
const POOL_EXPONENT: f32 = 0.7;
const LENGTH_EXPONENT: f32 = 0.4;

/// The token ids of a text (BERT normalizer, BERT word split, `WordPiece`).
fn tokens(text: &str) -> Vec<u32> {
    let mut tokens = Vec::new();
    for text in text.split("[UNK]") {
        let text = normalize(text);
        let mut start = 0;
        for (i, c) in text.char_indices() {
            let space = c.is_whitespace();
            if space || c.is_ascii_punctuation() || (!c.is_ascii() && c.is_punctuation()) {
                add_word(&text[start..i], &mut tokens);
                start = i + c.len_utf8();
                if !space {
                    add_word(&text[i..start], &mut tokens);
                }
            }
        }
        add_word(&text[start..], &mut tokens);
    }
    tokens
}

/// Greedy longest match first; a word with an unmatched part yields nothing.
fn add_word(word: &str, out: &mut Vec<u32>) {
    if word.len() > MAX_WORD_CHARS && word.chars().count() > MAX_WORD_CHARS {
        return;
    }
    let before = out.len();
    let (mut seed, mut rest) = (WORD, word.as_bytes());
    while !rest.is_empty() {
        let Some((id, len)) = longest_piece(seed, rest) else {
            out.truncate(before);
            return;
        };
        out.push(id);
        (seed, rest) = (CONTINUATION, &rest[len..]);
    }
}

/// Id and length of the longest piece that `text` starts with.
fn longest_piece(seed: u64, text: &[u8]) -> Option<(u32, usize)> {
    let text = &text[..text.len().min(MAX_PIECE)];
    // Most words are a piece as a whole.
    if let Some(id) = lookup(finish(text.iter().copied().fold(seed, step))) {
        return Some((id, text.len()));
    }
    let mut state = seed;
    let mut longest = None;
    for (i, &byte) in text.iter().enumerate() {
        state = step(state, byte);
        longest = lookup(finish(state)).map(|id| (id, i + 1)).or(longest);
    }
    longest
}

// The mask and the low 16 bits are what the casts keep.
#[allow(clippy::cast_possible_truncation)]
fn lookup(hash: u64) -> Option<u32> {
    let mask = VOCAB.len() - 1;
    let mut slot = hash as usize & mask;
    loop {
        let entry = u64::from_le_bytes(VOCAB[slot]);
        if entry == EMPTY {
            return None;
        }
        if entry >> 16 == hash >> 16 {
            return Some(u32::from(entry as u16));
        }
        slot = (slot + 1) & mask;
    }
}

/// BERT normalizer: drop control characters, space out CJK, strip accents, lowercase.
fn normalize(text: &str) -> String {
    if text.bytes().all(|b| matches!(b, b' '..=b'~' | b'\t' | b'\n' | b'\r')) {
        return text.to_ascii_lowercase();
    }
    text.chars()
        .filter(|&c| matches!(c, '\t' | '\n' | '\r') || !(c == '\u{fffd}' || c.is_other()))
        .flat_map(|c| if is_cjk(c) { [Some(' '), Some(c), Some(' ')] } else { [Some(c), None, None] })
        .flatten()
        .nfd()
        .map(|(c, _)| c)
        .filter(|c| !c.is_mark_nonspacing())
        .flat_map(char::to_lowercase)
        .collect()
}

fn is_cjk(c: char) -> bool {
    // The fifth range starts at 2B920 in the reference too.
    matches!(u32::from(c), 0x4E00..=0x9FFF | 0x3400..=0x4DBF | 0x20000..=0x2A6DF | 0x2A700..=0x2B73F | 0x2B740..=0x2B81F
        | 0x2B920..=0x2CEAF | 0xF900..=0xFAFF | 0x2F800..=0x2FA1F)
}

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
        let mut tokens = tokens(text);
        tokens.sort_unstable();
        // A token of a query stands only for itself.
        let weigh = |same: &[u32]| (same[0], (same.len() as f32).sqrt() * u32_f32(TOKENS[same[0] as usize]).1);
        Self(tokens.chunk_by(PartialEq::eq).map(weigh).collect())
    }

    pub fn score(&self, text: &str) -> f32 {
        let (mut length, mut sums) = (0.0, vec![0.0; self.0.len()]);
        for token in tokens(text) {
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
