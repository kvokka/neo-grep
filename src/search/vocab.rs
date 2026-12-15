//! The hash table from word pieces to token ids. build.rs writes it, the tokenizer reads it in place from the binary.
//!
//! A slot is a `u64`: the high 48 bits of the piece's hash, then the token id in the low 16. The text of the pieces is
//! not stored: a false hit needs another string with the same 48 bits in the same probe run, about 1 in 10^14 lookups.

/// Hash state at the start of a word.
pub const WORD: u64 = 0xcbf2_9ce4_8422_2325;
/// Hash state inside a word: the `##` pieces live in the same table under their own seed.
pub const CONTINUATION: u64 = 0x9ae1_6a3b_2f90_404f;
/// No piece is longer than this many bytes.
pub const MAX_PIECE: usize = 80;
/// Never a piece: ids below `u16::MAX` with a zero hash do not occur.
pub const EMPTY: u64 = 0;

#[inline]
pub const fn step(state: u64, byte: u8) -> u64 {
    (state ^ byte as u64).wrapping_mul(0x0000_0100_0000_01b3)
}

#[inline]
pub const fn finish(state: u64) -> u64 {
    let mixed = (state ^ (state >> 32)).wrapping_mul(0x9e37_79b9_7f4a_7c15);
    mixed ^ (mixed >> 32)
}
