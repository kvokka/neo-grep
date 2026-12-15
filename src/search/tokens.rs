//! The tokenizer of both models: BERT normalizer, BERT word split, `WordPiece`. They differ only in the vocabulary.

use unicode_categories::UnicodeCategories;
use unicode_normalization_alignments::UnicodeNormalization;

use super::vocab::{CONTINUATION, EMPTY, MAX_PIECE, WORD, finish, step};

/// The table that build.rs makes, see vocab.rs.
type Vocab = [[u8; 8]];

/// Longer words are unknown, and the models leave out the unknown token.
const MAX_WORD_CHARS: usize = 100;

/// The token ids of a text.
// shortcut: special tokens of the dense model like `[PAD]` are read as text, match them when a file is about them.
pub fn tokens(vocab: &Vocab, text: &str) -> Vec<u32> {
    let mut tokens = Vec::new();
    for text in text.split("[UNK]") {
        let text = normalize(text);
        let mut start = 0;
        for (i, c) in text.char_indices() {
            let space = c.is_whitespace();
            if space || c.is_ascii_punctuation() || (!c.is_ascii() && c.is_punctuation()) {
                add_word(vocab, &text[start..i], &mut tokens);
                start = i + c.len_utf8();
                if !space {
                    add_word(vocab, &text[i..start], &mut tokens);
                }
            }
        }
        add_word(vocab, &text[start..], &mut tokens);
    }
    tokens
}

/// Greedy longest match first; a word with an unmatched part yields nothing.
fn add_word(vocab: &Vocab, word: &str, out: &mut Vec<u32>) {
    if word.len() > MAX_WORD_CHARS && word.chars().count() > MAX_WORD_CHARS {
        return;
    }
    let before = out.len();
    let (mut seed, mut rest) = (WORD, word.as_bytes());
    while !rest.is_empty() {
        let Some((id, len)) = longest_piece(vocab, seed, rest) else {
            out.truncate(before);
            return;
        };
        out.push(id);
        (seed, rest) = (CONTINUATION, &rest[len..]);
    }
}

/// Id and length of the longest piece that `text` starts with.
fn longest_piece(vocab: &Vocab, seed: u64, text: &[u8]) -> Option<(u32, usize)> {
    let text = &text[..text.len().min(MAX_PIECE)];
    // Most words are a piece as a whole.
    if let Some(id) = lookup(vocab, finish(text.iter().copied().fold(seed, step))) {
        return Some((id, text.len()));
    }
    let mut state = seed;
    let mut longest = None;
    for (i, &byte) in text.iter().enumerate() {
        state = step(state, byte);
        longest = lookup(vocab, finish(state)).map(|id| (id, i + 1)).or(longest);
    }
    longest
}

// The mask and the low 16 bits are what the casts keep.
#[allow(clippy::cast_possible_truncation)]
fn lookup(vocab: &Vocab, hash: u64) -> Option<u32> {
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
