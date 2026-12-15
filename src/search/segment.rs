//! A searchable piece of the index, in one format for memory and disk: what the terms lead to, and an outline of every
//! file. A build makes many segments and joins them into the one of the store; what has changed since is one more.
//!
//! Terms are sorted and cut into blocks of about 4 KB, each with a checksum. The first term of every block is in memory.
//! Short lists are in the block; a long one is in a place of its own, with a checksum.

// A file is at most 1 MB, and 2^32 chunks are out of reach.
#![allow(clippy::cast_possible_truncation, clippy::cast_sign_loss)]

use std::collections::HashMap;
use std::fs::File;
use std::io;
use std::ops::Range;
use std::os::unix::fs::FileExt;
use std::sync::{Arc, Mutex, MutexGuard, PoisonError};

use super::vector::DIM;
use crate::index::{Reader, checksum, invalid, push_varint, read_varint};

const BLOCK: usize = 4096;
/// Longer lists are not in the block of their term.
const MAX_INLINE: usize = 64;
/// About a megabyte.
const MAX_COUNTED: usize = 10_000;

/// What a term leads to. Chunks are numbered in the segment, and a file stands for its first chunk.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Lists {
    /// Ascending, as the other lists.
    pub chunks: Vec<u32>,
    /// Per chunk, see `weight`.
    pub weights: Vec<u8>,
    /// Files with the term in their path, and its weight there.
    pub paths: Vec<(u32, f32)>,
    /// Files that define something with this stem in its name, or the files of a `file_name_term`.
    pub definers: Vec<u32>,
}

/// One byte for the weight of a term in a chunk: an eighth of a power of two.
pub fn pack(weight: f64) -> u8 {
    ((weight.log2() + 4.0) * 8.0).round_ties_even().clamp(0.0, 255.0) as u8
}

pub fn unpack(weight: u8) -> f64 {
    (f64::from(weight) / 8.0 - 4.0).exp2()
}

/// Sections of a file, or all of it in memory.
pub enum Data {
    Memory(Vec<u8>),
    Disk { file: Arc<File>, range: Range<u64> },
}

impl Data {
    fn read(&self, at: u64, len: usize) -> io::Result<Vec<u8>> {
        let end = at.checked_add(len as u64).ok_or_else(|| invalid("a range outside of the index"))?;
        match self {
            Self::Memory(data) => {
                data.get(at as usize..end as usize).map(<[u8]>::to_vec).ok_or_else(|| invalid("no such range"))
            }
            Self::Disk { file, range } => {
                if end > range.end - range.start {
                    return Err(invalid("a range outside of its index section"));
                }
                let mut data = vec![0; len];
                file.read_exact_at(&mut data, range.start + at)?;
                Ok(data)
            }
        }
    }
}

struct Block {
    first: String,
    at: u64,
    len: u32,
    sum: u64,
}

#[derive(Clone, Copy, Default)]
struct Counts {
    chunks: usize,
    paths: usize,
    definers: usize,
}

pub struct Segment {
    blocks: Vec<Block>,
    terms: Data,
    lists: Data,
    pub outlines: Data,
    /// The number of chunks.
    pub len: u32,
    /// The lists that the query has asked for.
    known: Mutex<HashMap<String, Arc<Lists>>>,
    /// The results of `definers`, which every query asks for hundreds of names.
    counted: Mutex<HashMap<String, usize>>,
}

/// What a thread that panicked has left is whole: every change is one insert.
fn lock<T>(known: &Mutex<T>) -> MutexGuard<'_, T> {
    known.lock().unwrap_or_else(PoisonError::into_inner)
}

fn damaged() -> io::Error {
    invalid("damaged index of terms")
}

fn number(data: &[u8], at: &mut usize) -> io::Result<usize> {
    read_varint(data, at).map(|n| n as usize).ok_or_else(damaged)
}

fn bytes<'a>(data: &'a [u8], at: &mut usize, len: usize) -> io::Result<&'a [u8]> {
    let end = at.checked_add(len).ok_or_else(damaged)?;
    let bytes = data.get(*at..end).ok_or_else(damaged)?;
    *at = end;
    Ok(bytes)
}

impl Lists {
    /// Adds the lists in `data`, which is from a segment of `chunks` chunks. `renumber` gives the new number of a chunk
    /// that stays. What is here must come before that.
    fn add(
        &mut self,
        data: &[u8],
        counts: Counts,
        chunks: u32,
        renumber: impl Fn(u32) -> Option<u32>,
    ) -> io::Result<()> {
        let (mut at, mut next) = (0, 0);
        let ascending = |at: &mut usize, next: &mut u32| {
            let number = next.checked_add(read_varint(data, at)?).filter(|number| *number < chunks)?;
            *next = number + 1;
            Some(number)
        };
        // Every number takes a byte at least.
        let (start, count) = (self.chunks.len(), counts.chunks.min(data.len()));
        self.chunks.reserve(count);
        for _ in 0..count {
            self.chunks.push(ascending(&mut at, &mut next).ok_or_else(damaged)?);
        }
        self.weights.extend(bytes(data, &mut at, counts.chunks)?);
        let mut end = start;
        for i in start..self.chunks.len() {
            if let Some(chunk) = renumber(self.chunks[i]) {
                (self.chunks[end], self.weights[end]) = (chunk, self.weights[i]);
                end += 1;
            }
        }
        self.chunks.truncate(end);
        self.weights.truncate(end);
        next = 0;
        for _ in 0..counts.paths {
            let file = renumber(ascending(&mut at, &mut next).ok_or_else(damaged)?);
            let weight = f32::from_bits(Reader(bytes(data, &mut at, 4)?).u32()?);
            self.paths.extend(file.map(|file| (file, weight)));
        }
        next = 0;
        for _ in 0..counts.definers {
            self.definers.extend(renumber(ascending(&mut at, &mut next).ok_or_else(damaged)?));
        }
        if at == data.len() { Ok(()) } else { Err(damaged()) }
    }

    fn write(&self, out: &mut Vec<u8>) {
        let mut next = 0;
        for &chunk in &self.chunks {
            push_varint(out, chunk - next);
            next = chunk + 1;
        }
        out.extend(&self.weights);
        next = 0;
        for &(file, weight) in &self.paths {
            push_varint(out, file - next);
            out.extend(weight.to_le_bytes());
            next = file + 1;
        }
        next = 0;
        for &file in &self.definers {
            push_varint(out, file - next);
            next = file + 1;
        }
    }

    pub fn clear(&mut self) {
        self.chunks.clear();
        self.weights.clear();
        self.paths.clear();
        self.definers.clear();
    }

    pub fn is_empty(&self) -> bool {
        self.chunks.is_empty() && self.paths.is_empty() && self.definers.is_empty()
    }
}

impl Segment {
    /// `top` is what `Writer::finish` gave for it.
    pub fn new(top: &[u8], terms: Data, lists: Data, outlines: Data, len: u32) -> io::Result<Self> {
        let (mut blocks, mut r, mut at) = (Vec::new(), Reader(top), 0);
        while !r.0.is_empty() {
            let (len, sum, name) = (r.u32()?, r.u64()?, r.u32()? as usize);
            let (first, rest) = r.0.split_at_checked(name).ok_or_else(damaged)?;
            let first = str::from_utf8(first).map_err(|_| damaged())?.to_owned();
            blocks.push(Block { first, at, len, sum });
            at += u64::from(len);
            r = Reader(rest);
        }
        Ok(Self { blocks, terms, lists, outlines, len, known: Mutex::default(), counted: Mutex::default() })
    }

    /// A cursor before the first term of a block.
    pub fn cursor(&self, block: usize) -> Cursor<'_> {
        Cursor { segment: self, next_block: block, data: Vec::new(), at: 0, counts: Counts::default(), body: 0..0 }
    }

    /// The number of the block that has `term`, if any has.
    fn block_of(&self, term: &str) -> usize {
        self.blocks.partition_point(|block| block.first.as_str() <= term).saturating_sub(1)
    }

    /// What `term` leads to. Nothing when no chunk has it.
    pub fn lists(&self, term: &str) -> io::Result<Arc<Lists>> {
        if let Some(lists) = lock(&self.known).get(term) {
            return Ok(Arc::clone(lists));
        }
        let (mut found, mut cursor, mut at) = (Lists::default(), self.cursor(self.block_of(term)), Vec::new());
        while cursor.next(&mut at)? && at.as_slice() <= term.as_bytes() {
            if at == term.as_bytes() {
                cursor.add_to(&at, &mut found, Some)?;
                break;
            }
        }
        let found = Arc::new(found);
        lock(&self.known).insert(term.to_owned(), Arc::clone(&found));
        Ok(found)
    }

    /// Between two queries: forgets the lists, and the counts when they are many.
    pub fn forget(&self) {
        lock(&self.known).clear();
        let mut counted = lock(&self.counted);
        if counted.len() > MAX_COUNTED {
            counted.clear();
        }
    }

    /// How many files there are in `Lists::definers`.
    pub fn definers(&self, stem: &str) -> io::Result<usize> {
        if let Some(count) = lock(&self.counted).get(stem) {
            return Ok(*count);
        }
        let count = self.counts(stem)?.definers;
        // A query can be megabytes of letters, and ten thousand of those would stay.
        if stem.len() <= 64 {
            lock(&self.counted).insert(stem.to_owned(), count);
        }
        Ok(count)
    }

    /// The length of `Lists::chunks`.
    pub fn count(&self, term: &str) -> io::Result<usize> {
        Ok(self.counts(term)?.chunks)
    }

    fn counts(&self, term: &str) -> io::Result<Counts> {
        let (mut cursor, mut at) = (self.cursor(self.block_of(term)), Vec::new());
        while cursor.next(&mut at)? && at.as_slice() <= term.as_bytes() {
            if at == term.as_bytes() {
                return Ok(cursor.counts);
            }
        }
        Ok(Counts::default())
    }

    /// Calls `visit` with every term that starts with `start`.
    pub fn terms_with(&self, start: &str, mut visit: impl FnMut(&str)) -> io::Result<()> {
        let (mut cursor, mut at) = (self.cursor(self.block_of(start)), Vec::new());
        while cursor.next(&mut at)? {
            if at.starts_with(start.as_bytes()) {
                visit(str::from_utf8(&at).map_err(|_| damaged())?);
            } else if at.as_slice() > start.as_bytes() {
                break;
            }
        }
        Ok(())
    }

    pub fn outline(&self, place: &Outlined) -> io::Result<Outline> {
        Outline::read(&self.outline_bytes(place)?)
    }

    pub fn outline_bytes(&self, place: &Outlined) -> io::Result<Vec<u8>> {
        let data = self.outlines.read(place.at, place.len as usize)?;
        if checksum(0, &data) == place.sum { Ok(data) } else { Err(invalid("damaged outline of a file")) }
    }
}

/// Goes through the terms in order.
pub struct Cursor<'a> {
    segment: &'a Segment,
    next_block: usize,
    /// The block of the current term, and the end of its entry there.
    data: Vec<u8>,
    at: usize,
    counts: Counts,
    /// The lists of the current term, or where they are.
    body: Range<usize>,
}

impl Cursor<'_> {
    /// Turns `term`, which must be the last one, into the next one. `false` when there is none.
    pub fn next(&mut self, term: &mut Vec<u8>) -> io::Result<bool> {
        if self.at == self.data.len() {
            let Some(Block { at, len, sum, .. }) = self.segment.blocks.get(self.next_block) else { return Ok(false) };
            self.data = self.segment.terms.read(*at, *len as usize)?;
            if checksum(self.next_block as u64, &self.data) != *sum {
                return Err(damaged());
            }
            (self.next_block, self.at) = (self.next_block + 1, 0);
            term.clear();
        }
        let (data, at) = (&self.data, &mut self.at);
        let (shared, len) = (number(data, at)?, number(data, at)?);
        term.truncate(shared);
        term.extend(bytes(data, at, len)?);
        let chunks = number(data, at)?;
        let (paths, definers) = if chunks % 2 == 1 { (number(data, at)?, number(data, at)?) } else { (0, 0) };
        self.counts = Counts { chunks: chunks / 2, paths, definers };
        let len = number(data, at)?;
        self.body = *at..*at + len;
        bytes(data, at, if len > MAX_INLINE { 16 } else { len })?;
        Ok(true)
    }

    /// Adds the lists of the current term to `lists`, see `Lists::add`.
    pub fn add_to(&self, term: &[u8], lists: &mut Lists, renumber: impl Fn(u32) -> Option<u32>) -> io::Result<()> {
        let (counts, chunks) = (self.counts, self.segment.len);
        if self.body.len() <= MAX_INLINE {
            return lists.add(&self.data[self.body.clone()], counts, chunks, renumber);
        }
        let mut place = Reader(&self.data[self.body.start..]);
        let (at, sum) = (place.u64()?, place.u64()?);
        let data = self.segment.lists.read(at, self.body.len())?;
        // The sum binds the lists to the term too.
        if checksum(checksum(0, term), &data) != sum {
            return Err(damaged());
        }
        lists.add(&data, counts, chunks, renumber)
    }
}

/// Writes terms, which must come in order.
#[derive(Default)]
pub struct Writer {
    /// For `Segment::new`.
    pub top: Vec<u8>,
    pub terms: Vec<u8>,
    pub lists: Vec<u8>,
    /// Where the current block starts, the number of it, and its first and last term.
    block: (usize, u64, Vec<u8>, Vec<u8>),
    body: Vec<u8>,
}

impl Writer {
    pub fn add(&mut self, term: &[u8], lists: &Lists) {
        self.body.clear();
        lists.write(&mut self.body);
        if self.terms.len() - self.block.0 >= BLOCK {
            self.end_block();
        }
        let is_first = self.terms.len() == self.block.0;
        let last = &self.block.3;
        let shared = if is_first { 0 } else { last.iter().zip(term).take_while(|(a, b)| a == b).count() };
        let out = &mut self.terms;
        push_varint(out, shared as u32);
        push_varint(out, (term.len() - shared) as u32);
        out.extend(&term[shared..]);
        let of_files = !lists.paths.is_empty() || !lists.definers.is_empty();
        push_varint(out, lists.chunks.len() as u32 * 2 + u32::from(of_files));
        if of_files {
            push_varint(out, lists.paths.len() as u32);
            push_varint(out, lists.definers.len() as u32);
        }
        push_varint(out, self.body.len() as u32);
        if self.body.len() <= MAX_INLINE {
            out.extend(&self.body);
        } else {
            out.extend((self.lists.len() as u64).to_le_bytes());
            out.extend(checksum(checksum(0, term), &self.body).to_le_bytes());
            self.lists.extend(&self.body);
        }
        if is_first {
            term.clone_into(&mut self.block.2);
        }
        term.clone_into(&mut self.block.3);
    }

    fn end_block(&mut self) {
        let (start, number, first, _) = &mut self.block;
        let block = &self.terms[*start..];
        if !block.is_empty() {
            self.top.extend((block.len() as u32).to_le_bytes());
            self.top.extend(checksum(*number, block).to_le_bytes());
            self.top.extend((first.len() as u32).to_le_bytes());
            self.top.extend(&*first);
            (*start, *number) = (self.terms.len(), *number + 1);
        }
    }

    pub fn finish(&mut self) {
        self.end_block();
    }
}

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
    definitions: Vec<(Range<usize>, u32, bool)>,
    /// The headers and names, one after the other.
    text: String,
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

    fn read(data: &[u8]) -> io::Result<Self> {
        let mut at = 0;
        let lines = number(data, &mut at)? as u32;
        let (count, mut start, mut line) = (number(data, &mut at)?, number(data, &mut at)? as u32, 1);
        // A chunk takes 5 bytes at least, and a definition most often more than 16.
        let mut chunks: Vec<Chunk> = Vec::with_capacity(count.min(data.len() / 5));
        let mut definitions = Vec::with_capacity(data.len() / 16);
        // Checked as a whole: a file has a hundred small pieces.
        let mut text = Vec::with_capacity(2 * data.len());
        let mut last = 0..0;
        for _ in 0..count {
            let mut next = || number(data, &mut at).map(|n| n as u32);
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
            let (line, len) = (number(data, &mut at)? as u32, number(data, &mut at)?);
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

    pub fn write(&self, out: &mut Vec<u8>) {
        let start = self.chunks.first().map_or(0, |chunk| chunk.start);
        for n in [self.lines, self.chunks.len() as u32, start] {
            push_varint(out, n);
        }
        let (mut line, mut last) = (1, "");
        for chunk in &self.chunks {
            let Chunk { start, end, start_line, end_line, .. } = chunk;
            let header = self.header(chunk);
            let shared = last.bytes().zip(header.bytes()).take_while(|(a, b)| a == b).count();
            for n in [start_line - line, end_line - start_line, end - start, shared as u32] {
                push_varint(out, n);
            }
            push_varint(out, (header.len() - shared) as u32);
            out.extend(&header.as_bytes()[shared..]);
            (line, last) = (end_line + 1, header);
        }
        out.extend(self.vector.iter().map(|x| x.cast_unsigned()));
        for (name, line, is_function) in self.definitions() {
            push_varint(out, line);
            push_varint(out, name.len() as u32 * 2 + u32::from(is_function));
            out.extend(name.as_bytes());
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn weights_take_one_byte() {
        assert_eq!((pack(1.0), pack(0.0001), pack(1e9)), (32, 0, 255));
        assert!((unpack(32) - 1.0).abs() < 1e-12 && (unpack(pack(5.0)) / 5.0 - 1.0).abs() < 0.05);
    }

    #[test]
    fn a_segment_gives_back_what_was_written() {
        let list = |n: u32| Lists {
            chunks: (0..n).map(|i| i * 3).collect(),
            weights: (0..n).map(|i| i as u8).collect(),
            paths: (0..n / 50).map(|i| (i, 1.5)).collect(),
            definers: (0..n / 20).collect(),
        };
        let mut terms: Vec<(String, Lists)> =
            (0..3000).map(|n| (format!("t{}", n * 7919 % 10_007), list(n % 130))).collect();
        terms.push(("é".to_owned(), list(1)));
        terms.sort_by(|a, b| a.0.cmp(&b.0));
        let mut writer = Writer::default();
        for (term, lists) in &terms {
            writer.add(term.as_bytes(), lists);
        }
        writer.finish();
        let memory = Data::Memory;
        let segment =
            Segment::new(&writer.top, memory(writer.terms), memory(writer.lists), memory(Vec::new()), 1000).unwrap();
        assert!(segment.blocks.len() > 5);
        let (mut cursor, mut at, mut all) = (segment.cursor(0), Vec::new(), Vec::new());
        while cursor.next(&mut at).unwrap() {
            let mut lists = Lists::default();
            cursor.add_to(&at, &mut lists, Some).unwrap();
            all.push((String::from_utf8(at.clone()).unwrap(), lists));
        }
        assert_eq!(all, terms);
        for (term, lists) in &terms {
            assert_eq!(*segment.lists(term).unwrap(), *lists);
        }
        assert!(["", "t", "t99999", "zz", "ё"].iter().all(|term| segment.lists(term).unwrap().is_empty()));
        for start in ["t1", "t99", "é", "x", "t"] {
            let mut found = Vec::new();
            segment.terms_with(start, |term| found.push(term.to_owned())).unwrap();
            let expected: Vec<_> = terms.iter().map(|t| t.0.clone()).filter(|term| term.starts_with(start)).collect();
            assert_eq!(found, expected, "{start}");
        }
    }

    #[test]
    fn an_outline_gives_back_what_was_written() {
        let mut outline = Outline { lines: 300, vector: vec![-1; DIM], ..Outline::default() };
        for (start, end, start_line, end_line, header) in
            [(7, 200, 3, 9, ""), (200, 900, 10, 12, "class Ä {"), (900, 901, 15, 15, "class Ö {")]
        {
            outline.add_chunk(Chunk { start, end, start_line, end_line, header: 0..0 }, header);
        }
        outline.add_definition("Ä", 10, true);
        let mut data = Vec::new();
        outline.write(&mut data);
        assert_eq!(Outline::read(&data).unwrap(), outline);
        assert!((0..data.len()).all(|len| Outline::read(&data[..len]).is_err() || len > data.len() - 6));
    }
}
