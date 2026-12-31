use std::io;
use std::ops::Range;

use super::{bytes, count_with_flag, damaged, number, size};
use crate::index::{push_varint, read_varint};
use crate::search::vector::DIM;

/// Where the outline of a file is among the ones of its segment.
#[derive(Clone, Copy, Debug)]
pub struct Outlined {
    pub at: u64,
    pub len: u32,
    pub sum: u64,
}

/// What a file has, apart from its words.
#[derive(Debug, Default, PartialEq)]
pub struct Outline {
    pub lines: u32,
    pub chunks: Vec<Chunk>,
    /// Name and line of every function and type, and whether it is a function.
    pub(super) definitions: Vec<(Range<usize>, u32, bool)>,
    /// The headers and names, one after the other.
    pub(super) text: String,
    /// See vector.rs. Empty when there is no chunk.
    pub vector: Vec<i8>,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Chunk {
    /// Bytes of the file, up to where the next chunk starts.
    pub start: u32,
    pub end: u32,
    pub start_line: u32,
    pub end_line: u32,
    /// Set by `add_chunk`, read by `header`.
    pub header: Range<usize>,
}

impl Outline {
    pub fn header(&self, chunk: &Chunk) -> &str {
        &self.text[chunk.header.clone()]
    }

    pub fn definitions(&self) -> impl Iterator<Item = (&str, u32, bool)> {
        self.definitions.iter().map(|(name, line, is_function)| (&self.text[name.clone()], *line, *is_function))
    }

    pub fn defines(&self, names: &[&str]) -> bool {
        self.definitions().any(|(name, ..)| names.contains(&name))
    }

    pub fn add_chunk(&mut self, mut chunk: Chunk, header: &str) {
        let start = self.text.len();
        self.text.push_str(header);
        chunk.header = start..self.text.len();
        self.chunks.push(chunk);
    }

    pub fn add_definition(&mut self, name: &str, line: u32, is_function: bool) {
        let start = self.text.len();
        self.text.push_str(name);
        self.definitions.push((start..self.text.len(), line, is_function));
    }

    pub(super) fn read(data: &[u8]) -> io::Result<Self> {
        let mut at = 0;
        let value = |at: &mut usize| read_varint(data, at).ok_or_else(damaged);
        let lines = value(&mut at)?;
        let (count, mut start, mut line) = (number(data, &mut at)?, value(&mut at)?, 1);
        // A chunk takes 5 bytes at least, and a definition most often more than 16.
        let mut chunks: Vec<Chunk> = Vec::with_capacity(count.min(data.len() / 5));
        let mut definitions = Vec::with_capacity(data.len() / 16);
        // Checked as a whole: a file has a hundred small pieces.
        let mut text = Vec::with_capacity(2 * data.len());
        let mut last = 0..0;
        for _ in 0..count {
            let mut next = || value(&mut at);
            let sum = |a: u32, b: u32| a.checked_add(b).ok_or_else(damaged);
            let start_line = sum(line, next()?)?;
            let (end_line, end) = (sum(start_line, next()?)?, sum(start, next()?)?);
            let (shared, len) = (number(data, &mut at)?, number(data, &mut at)?);
            let header = text.len();
            text.extend_from_within(last.start..last.start + shared.min(last.len()));
            text.extend(bytes(data, &mut at, len)?);
            last = header..text.len();
            chunks.push(Chunk { start, end, start_line, end_line, header: last.clone() });
            (start, line) = (end, sum(end_line, 1)?);
        }
        let mut vector = Vec::new();
        if count > 0 {
            vector.extend(bytes(data, &mut at, DIM)?.iter().map(|b| b.cast_signed()));
        }
        while at < data.len() {
            let (line, len) = (value(&mut at)?, number(data, &mut at)?);
            let name = text.len();
            text.extend(bytes(data, &mut at, len / 2)?);
            definitions.push((name..text.len(), line, len % 2 == 1));
        }
        let text = String::from_utf8(text).map_err(|_| damaged())?;
        let mut starts = chunks.iter().map(|chunk| &chunk.header).chain(definitions.iter().map(|(name, ..)| name));
        if !starts.all(|piece| text.is_char_boundary(piece.start)) {
            return Err(damaged());
        }
        Ok(Self { lines, chunks, definitions, text, vector })
    }

    pub fn write(&self, out: &mut Vec<u8>) -> io::Result<()> {
        let start = self.chunks.first().map_or(0, |chunk| chunk.start);
        for n in [self.lines, size(self.chunks.len())?, start] {
            push_varint(out, n);
        }
        let (mut line, mut last) = (1, "");
        for chunk in &self.chunks {
            let Chunk { start, end, start_line, end_line, .. } = chunk;
            let header = self.header(chunk);
            let shared = last.bytes().zip(header.bytes()).take_while(|(a, b)| a == b).count();
            for n in [start_line - line, end_line - start_line, end - start, size(shared)?] {
                push_varint(out, n);
            }
            push_varint(out, size(header.len() - shared)?);
            out.extend(&header.as_bytes()[shared..]);
            (line, last) = (end_line + 1, header);
        }
        out.extend(self.vector.iter().map(|x| x.cast_unsigned()));
        for (name, line, is_function) in self.definitions() {
            push_varint(out, line);
            push_varint(out, count_with_flag(name.len(), is_function)?);
            out.extend(name.as_bytes());
        }
        Ok(())
    }
}
