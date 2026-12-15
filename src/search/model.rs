//! The two static models semble uses, read in place from tables bundled into the binary (see build.rs):
//! blink-code-16M-int8, the mean of one dense row per token, and Shimmer, the sum of one sparse row per token.
//! Both tokenize alike (BERT normalizer, BERT word split, `WordPiece`) and differ only in their vocabulary.

// Token counts and ids are far below the 2^24 that f32 holds exactly.
#![allow(clippy::cast_precision_loss)]

use unicode_categories::UnicodeCategories;
use unicode_normalization_alignments::UnicodeNormalization;

use super::vocab::{CONTINUATION, EMPTY, MAX_PIECE, WORD, finish, step};

macro_rules! table {
    ($name:literal, $record:literal) => {
        include_bytes!(concat!(env!("OUT_DIR"), "/", $name)).as_chunks::<$record>().0
    };
}

pub const DIM: usize = 256;
static DENSE_ROWS: &[[u8; DIM]] = table!("dense.rows", 256);
static DENSE_VOCAB: &[[u8; 8]] = table!("dense.vocab", 8);
static SPARSE_VOCAB: &[[u8; 8]] = table!("sparse.vocab", 8);
/// Per token: index of its first code (u32), its own value among them (f32). One more entry closes the last row.
static SPARSE_TOKENS: &[[u8; 8]] = table!("sparse.tokens", 8);
/// Codes: token (u32), value (f32).
static SPARSE_CODES: &[[u8; 8]] = table!("sparse.codes", 8);
pub const SPARSE_VOCAB_SIZE: usize = 30_000;

/// Longer words are unknown, and both models leave out the unknown token.
const MAX_WORD_CHARS: usize = 100;
/// Tokens that match the raw text as a whole, with their id in the dense vocabulary; Shimmer knows only `[UNK]`.
const SPECIAL: [(&str, Option<u32>); 4] = [("PAD", Some(0)), ("UNK", None), ("CLS", Some(2)), ("SEP", Some(3))];

const K1: f32 = 0.2;
const POOL_EXPONENT: f32 = 0.7;
const LENGTH_EXPONENT: f32 = 0.4;

/// Token ids of one text under each vocabulary.
#[derive(Default)]
pub struct Tokens {
    pub dense: Vec<u32>,
    pub sparse: Vec<u32>,
}

impl Tokens {
    pub fn of(text: &str) -> Self {
        let mut tokens = Self::default();
        tokens.add(text);
        tokens
    }

    pub fn add(&mut self, text: &str) {
        let mut rest = text;
        let mut from = 0;
        while let Some(open) = rest[from..].find('[').map(|i| from + i) {
            let special = SPECIAL
                .iter()
                .find(|(name, _)| rest[open + 1..].strip_prefix(name).is_some_and(|tail| tail.starts_with(']')));
            from = open + 1;
            if let Some((name, dense)) = special {
                self.add_plain(&rest[..open]);
                if let Some(id) = dense {
                    self.dense.push(*id);
                    for word in ["[", &name.to_ascii_lowercase(), "]"] {
                        self.add_word(word, false);
                    }
                }
                rest = &rest[open + name.len() + 2..];
                from = 0;
            }
        }
        self.add_plain(rest);
    }

    fn add_plain(&mut self, text: &str) {
        let text = normalize(text);
        let mut start = 0;
        for (i, c) in text.char_indices() {
            let space = c.is_whitespace();
            if space || c.is_ascii_punctuation() || (!c.is_ascii() && c.is_punctuation()) {
                self.add_word(&text[start..i], true);
                start = i + c.len_utf8();
                if !space {
                    self.add_word(&text[i..start], true);
                }
            }
        }
        self.add_word(&text[start..], true);
    }

    fn add_word(&mut self, word: &str, dense: bool) {
        if word.is_empty() || (word.len() > MAX_WORD_CHARS && word.chars().count() > MAX_WORD_CHARS) {
            return;
        }
        let word = word.as_bytes();
        let prefixes = Prefixes::new(WORD, word);
        if dense {
            add_pieces(DENSE_VOCAB, word, &prefixes, &mut self.dense);
        }
        add_pieces(SPARSE_VOCAB, word, &prefixes, &mut self.sparse);
    }
}

/// The hash of every prefix of a word that can be a piece.
struct Prefixes {
    hashes: [u64; MAX_PIECE],
    len: usize,
}

impl Prefixes {
    fn new(seed: u64, text: &[u8]) -> Self {
        let mut hashes = [0; MAX_PIECE];
        let mut state = seed;
        for (hash, &byte) in hashes.iter_mut().zip(text) {
            state = step(state, byte);
            *hash = finish(state);
        }
        Self { hashes, len: text.len().min(MAX_PIECE) }
    }

    /// Id and length of the longest prefix in the vocabulary.
    fn longest(&self, vocab: &[[u8; 8]]) -> Option<(u32, usize)> {
        self.hashes[..self.len].iter().enumerate().rev().find_map(|(i, &hash)| Some((lookup(vocab, hash)?, i + 1)))
    }
}

/// Greedy longest match first; a word with an unmatched part yields nothing.
fn add_pieces(vocab: &[[u8; 8]], word: &[u8], prefixes: &Prefixes, out: &mut Vec<u32>) {
    let before = out.len();
    let mut found = prefixes.longest(vocab);
    let mut start = 0;
    while let Some((id, len)) = found {
        out.push(id);
        start += len;
        if start == word.len() {
            return;
        }
        found = Prefixes::new(CONTINUATION, &word[start..]).longest(vocab);
    }
    out.truncate(before);
}

// The mask and the low 16 bits are what the casts keep.
#[allow(clippy::cast_possible_truncation)]
fn lookup(vocab: &[[u8; 8]], hash: u64) -> Option<u32> {
    let mask = vocab.len() - 1;
    let mut slot = hash as usize & mask;
    loop {
        let entry = u64::from_le_bytes(vocab[slot]);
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

/// The unit-length mean of the tokens' rows; zeros without tokens.
pub fn dense_vector(tokens: &[u32]) -> [f32; DIM] {
    let mut sums = [0_i32; DIM];
    for &token in tokens {
        for (sum, &value) in sums.iter_mut().zip(&DENSE_ROWS[token as usize]) {
            *sum += i32::from(value.cast_signed());
        }
    }
    let mut vector = sums.map(|sum| sum as f32);
    let norm = vector.iter().map(|x| x * x).sum::<f32>().sqrt();
    if norm > 0.0 {
        for x in &mut vector {
            *x /= norm;
        }
    }
    vector
}

pub fn dot(a: &[f32], b: &[f32]) -> f32 {
    // Sixteen sums the compiler can keep in vector registers; a plain `sum` must add in order.
    let mut lanes = [0.0; 16];
    for (a, b) in a.as_chunks::<16>().0.iter().zip(b.as_chunks::<16>().0) {
        for ((lane, a), b) in lanes.iter_mut().zip(a).zip(b) {
            *lane += a * b;
        }
    }
    lanes.iter().sum()
}

// The casts take the two halves.
#[allow(clippy::cast_possible_truncation)]
fn u32_f32(record: [u8; 8]) -> (u32, f32) {
    let bits = u64::from_le_bytes(record);
    (bits as u32, f32::from_bits((bits >> 32) as u32))
}

/// Reusable per-thread sums, one per token of the vocabulary.
pub struct SparseSums {
    sums: Vec<f32>,
    touched: Vec<u32>,
}

impl SparseSums {
    pub fn new() -> Self {
        Self { sums: vec![0.0; SPARSE_VOCAB_SIZE], touched: Vec::new() }
    }

    /// The document vector of the tokens as (token, weight).
    pub fn document(&mut self, tokens: &[u32]) -> Vec<(u32, f32)> {
        let mut length = 0.0;
        for &token in tokens {
            let (start, own) = u32_f32(SPARSE_TOKENS[token as usize]);
            let (end, _) = u32_f32(SPARSE_TOKENS[token as usize + 1]);
            length += own;
            for &code in &SPARSE_CODES[start as usize..end as usize] {
                let (related, value) = u32_f32(code);
                let sum = &mut self.sums[related as usize];
                if *sum == 0.0 {
                    self.touched.push(related);
                }
                *sum += value;
            }
        }
        let length_norm = length.max(1.0).powf(-LENGTH_EXPONENT);
        let weigh = |token| {
            let weight = std::mem::take(&mut self.sums[token as usize]).powf(POOL_EXPONENT) * length_norm;
            (token, weight * (K1 + 1.0) / (weight + K1))
        };
        self.touched.drain(..).map(weigh).collect()
    }
}

/// The query vector as (token, weight): a token stands only for itself.
pub fn sparse_query(tokens: &[u32]) -> Vec<(u32, f32)> {
    let mut tokens = tokens.to_vec();
    tokens.sort_unstable();
    tokens
        .chunk_by(PartialEq::eq)
        .map(|same| (same[0], (same.len() as f32).sqrt() * u32_f32(SPARSE_TOKENS[same[0] as usize]).1))
        .collect()
}
