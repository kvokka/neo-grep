//! A searchable piece of the index, in one format for memory and disk: what the terms lead to, and an outline of every
//! file. A build makes many segments and joins them into the one of the store; what has changed since is one more.
//!
//! Terms are sorted and cut into blocks of about 4 KB, each with a checksum. The first term of every block is in memory.
//! Short lists are in the block; a long one is in a place of its own, with a checksum.

// A file is at most 1 MB, and 2^32 chunks are out of reach.
#![allow(clippy::cast_possible_truncation, clippy::cast_sign_loss)]

use std::cell::RefCell;
use std::collections::HashMap;
use std::fs::File;
use std::io;
use std::ops::Range;
use std::os::unix::fs::FileExt;
use std::sync::Arc;

use super::syntax::Definition;
use crate::index::{Reader, checksum, invalid, push_varint, read_varint};

const BLOCK: usize = 4096;
/// Longer lists are not in the block of their term.
const MAX_INLINE: usize = 64;

/// What a term leads to. Chunks are numbered in the segment, and a file stands for its first chunk.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Lists {
    /// Ascending, as the other lists.
    pub chunks: Vec<u32>,
    /// Per chunk, see `weight`.
    pub weights: Vec<u8>,
    /// Files with the term in their path, and its weight there.
    pub paths: Vec<(u32, f32)>,
    /// Files that define something with this stem in its name.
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

/// Where and what the lists of a term are.
struct Entry {
    term: Vec<u8>,
    counts: Counts,
    place: Place,
}

#[derive(Clone, Copy)]
struct Counts {
    chunks: usize,
    paths: usize,
    definers: usize,
}

enum Place {
    /// In the block.
    Inline(Range<usize>),
    Outside {
        at: u64,
        len: usize,
        sum: u64,
    },
}

pub struct Segment {
    blocks: Vec<Block>,
    terms: Data,
    lists: Data,
    pub outlines: Data,
    /// The number of chunks.
    pub len: u32,
    /// The lists that the query has asked for.
    known: RefCell<HashMap<String, Arc<Lists>>>,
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

/// Reads the entry at `at`, after one with the term `last`.
fn entry(block: &[u8], at: &mut usize, last: &[u8]) -> io::Result<Entry> {
    let (shared, len) = (number(block, at)?, number(block, at)?);
    let term = [last.get(..shared).ok_or_else(damaged)?, bytes(block, at, len)?].concat();
    let chunks = number(block, at)?;
    let (paths, definers) = if chunks % 2 == 1 { (number(block, at)?, number(block, at)?) } else { (0, 0) };
    let len = number(block, at)?;
    let place = if len <= MAX_INLINE {
        bytes(block, at, len)?;
        Place::Inline(*at - len..*at)
    } else {
        let mut rest = Reader(bytes(block, at, 16)?);
        Place::Outside { at: rest.u64()?, len, sum: rest.u64()? }
    };
    Ok(Entry { term, counts: Counts { chunks: chunks / 2, paths, definers }, place })
}

impl Lists {
    fn read(data: &[u8], counts: Counts, chunks: u32) -> io::Result<Self> {
        // Every number takes a byte, so a wrong count cannot ask for much memory.
        if counts.chunks.saturating_add(counts.paths).saturating_add(counts.definers) > data.len() {
            return Err(damaged());
        }
        let mut at = 0;
        let ascending = |at: &mut usize, next: &mut u32| {
            let gap = read_varint(data, at).ok_or_else(damaged)?;
            let number = next.checked_add(gap).filter(|number| *number < chunks).ok_or_else(damaged)?;
            *next = number + 1;
            Ok::<u32, io::Error>(number)
        };
        let mut lists = Self::default();
        let mut next = 0;
        lists.chunks = (0..counts.chunks).map(|_| ascending(&mut at, &mut next)).collect::<io::Result<_>>()?;
        lists.weights = bytes(data, &mut at, counts.chunks)?.to_vec();
        next = 0;
        for _ in 0..counts.paths {
            let file = ascending(&mut at, &mut next)?;
            lists.paths.push((file, f32::from_bits(Reader(bytes(data, &mut at, 4)?).u32()?)));
        }
        next = 0;
        lists.definers = (0..counts.definers).map(|_| ascending(&mut at, &mut next)).collect::<io::Result<_>>()?;
        if at == data.len() { Ok(lists) } else { Err(damaged()) }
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

    /// Adds lists of chunks that come after the ones in here.
    pub fn append(&mut self, more: &Self, renumber: impl Fn(u32) -> Option<u32>) {
        for (&chunk, &weight) in more.chunks.iter().zip(&more.weights) {
            if let Some(chunk) = renumber(chunk) {
                self.chunks.push(chunk);
                self.weights.push(weight);
            }
        }
        self.paths.extend(more.paths.iter().filter_map(|&(file, weight)| Some((renumber(file)?, weight))));
        self.definers.extend(more.definers.iter().filter_map(|&file| renumber(file)));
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
        Ok(Self { blocks, terms, lists, outlines, len, known: RefCell::default() })
    }

    fn block(&self, number: usize) -> io::Result<Vec<u8>> {
        let Block { at, len, sum, .. } = self.blocks[number];
        let block = self.terms.read(at, len as usize)?;
        if checksum(number as u64, &block) == sum { Ok(block) } else { Err(damaged()) }
    }

    fn lists_at(&self, block: &[u8], entry: &Entry) -> io::Result<Lists> {
        match &entry.place {
            Place::Inline(range) => Lists::read(&block[range.clone()], entry.counts, self.len),
            Place::Outside { at, len, sum } => {
                let data = self.lists.read(*at, *len)?;
                // The sum binds the lists to the term too.
                if checksum(checksum(0, &entry.term), &data) != *sum {
                    return Err(damaged());
                }
                Lists::read(&data, entry.counts, self.len)
            }
        }
    }

    /// What `term` leads to. Nothing when no chunk has it.
    pub fn lists(&self, term: &str) -> io::Result<Arc<Lists>> {
        if let Some(lists) = self.known.borrow().get(term) {
            return Ok(Arc::clone(lists));
        }
        let mut found = Lists::default();
        if let Some(number) = self.blocks.partition_point(|block| block.first.as_str() <= term).checked_sub(1) {
            let (block, mut at, mut last) = (self.block(number)?, 0, Vec::new());
            while at < block.len() && last.as_slice() < term.as_bytes() {
                let entry = entry(&block, &mut at, &last)?;
                if entry.term == term.as_bytes() {
                    found = self.lists_at(&block, &entry)?;
                }
                last = entry.term;
            }
        }
        let found = Arc::new(found);
        self.known.borrow_mut().insert(term.to_owned(), Arc::clone(&found));
        Ok(found)
    }

    /// Calls `visit` with every term that starts with `start`.
    pub fn terms_with(&self, start: &str, mut visit: impl FnMut(&str)) -> io::Result<()> {
        let from = self.blocks.partition_point(|block| block.first.as_str() <= start).saturating_sub(1);
        for number in from..self.blocks.len() {
            let first = self.blocks[number].first.as_str();
            if first > start && !first.starts_with(start) {
                break;
            }
            let (block, mut at, mut last) = (self.block(number)?, 0, Vec::new());
            while at < block.len() {
                last = entry(&block, &mut at, &last)?.term;
                if last.starts_with(start.as_bytes()) {
                    visit(str::from_utf8(&last).map_err(|_| damaged())?);
                }
            }
        }
        Ok(())
    }

    /// All terms in order, with their lists.
    pub fn iter(&self) -> impl Iterator<Item = io::Result<(String, Lists)>> {
        let read = |number| {
            let (block, mut at, mut last) = (self.block(number)?, 0, Vec::new());
            let mut entries = Vec::new();
            while at < block.len() {
                let entry = entry(&block, &mut at, &last)?;
                let term = String::from_utf8(entry.term.clone()).map_err(|_| damaged())?;
                entries.push((term, self.lists_at(&block, &entry)?));
                last = entry.term;
            }
            Ok(entries)
        };
        (0..self.blocks.len()).flat_map(move |number| match read(number) {
            Ok(entries) => entries.into_iter().map(Ok).collect::<Vec<_>>(),
            Err(err) => vec![Err(err)],
        })
    }

    pub fn outline(&self, place: &Outlined) -> io::Result<Outline> {
        Outline::read(&self.outline_bytes(place)?)
    }

    pub fn outline_bytes(&self, place: &Outlined) -> io::Result<Vec<u8>> {
        let data = self.outlines.read(place.at, place.len as usize)?;
        if checksum(0, &data) == place.sum { Ok(data) } else { Err(invalid("damaged outline of a file")) }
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
    block: (usize, u64, String, String),
    body: Vec<u8>,
}

impl Writer {
    pub fn add(&mut self, term: &str, lists: &Lists) {
        self.body.clear();
        lists.write(&mut self.body);
        if self.terms.len() - self.block.0 >= BLOCK {
            self.end_block();
        }
        let is_first = self.terms.len() == self.block.0;
        let last = &self.block.3;
        let shared = if is_first { 0 } else { last.bytes().zip(term.bytes()).take_while(|(a, b)| a == b).count() };
        let out = &mut self.terms;
        push_varint(out, shared as u32);
        push_varint(out, (term.len() - shared) as u32);
        out.extend(&term.as_bytes()[shared..]);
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
            out.extend(checksum(checksum(0, term.as_bytes()), &self.body).to_le_bytes());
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
            self.top.extend(first.as_bytes());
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
    /// The number of words, with the parts of a name counted one by one.
    pub words: u32,
    pub chunks: Vec<Chunk>,
    pub definitions: Vec<Definition>,
}

#[derive(Debug, Default, PartialEq)]
pub struct Chunk {
    /// Bytes of the file, up to where the next chunk starts.
    pub start: u32,
    pub end: u32,
    pub start_line: u32,
    pub end_line: u32,
    pub header: String,
}

impl Outline {
    fn read(data: &[u8]) -> io::Result<Self> {
        let mut at = 0;
        let words = number(data, &mut at)? as u32;
        let (count, mut start, mut line) = (number(data, &mut at)?, number(data, &mut at)? as u32, 1);
        let mut outline = Self { words, ..Self::default() };
        let mut header = Vec::new();
        for _ in 0..count {
            let mut next = || number(data, &mut at).map(|n| n as u32);
            let sum = |a: u32, b: u32| a.checked_add(b).ok_or_else(damaged);
            let start_line = sum(line, next()?)?;
            let (end_line, end) = (sum(start_line, next()?)?, sum(start, next()?)?);
            let (shared, len) = (number(data, &mut at)?, number(data, &mut at)?);
            header = [header.get(..shared).ok_or_else(damaged)?, bytes(data, &mut at, len)?].concat();
            let text = String::from_utf8(header.clone()).map_err(|_| damaged())?;
            outline.chunks.push(Chunk { start, end, start_line, end_line, header: text });
            (start, line) = (end, sum(end_line, 1)?);
        }
        while at < data.len() {
            let (line, len) = (number(data, &mut at)? as u32, number(data, &mut at)?);
            let name = str::from_utf8(bytes(data, &mut at, len)?).map_err(|_| damaged())?.to_owned();
            outline.definitions.push(Definition { name, line });
        }
        Ok(outline)
    }

    pub fn write(&self, out: &mut Vec<u8>) {
        let start = self.chunks.first().map_or(0, |chunk| chunk.start);
        for n in [self.words, self.chunks.len() as u32, start] {
            push_varint(out, n);
        }
        let (mut line, mut last) = (1, "");
        for Chunk { start, end, start_line, end_line, header } in &self.chunks {
            let shared = last.bytes().zip(header.bytes()).take_while(|(a, b)| a == b).count();
            for n in [start_line - line, end_line - start_line, end - start, shared as u32] {
                push_varint(out, n);
            }
            push_varint(out, (header.len() - shared) as u32);
            out.extend(&header.as_bytes()[shared..]);
            (line, last) = (end_line + 1, header);
        }
        for Definition { name, line } in &self.definitions {
            push_varint(out, *line);
            push_varint(out, name.len() as u32);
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
            writer.add(term, lists);
        }
        writer.finish();
        let memory = Data::Memory;
        let segment =
            Segment::new(&writer.top, memory(writer.terms), memory(writer.lists), memory(Vec::new()), 1000).unwrap();
        assert!(segment.blocks.len() > 5);
        assert_eq!(segment.iter().collect::<io::Result<Vec<_>>>().unwrap(), terms);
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
        let chunk = |start, end, start_line, end_line, header: &str| Chunk {
            start,
            end,
            start_line,
            end_line,
            header: header.to_owned(),
        };
        let outline = Outline {
            words: 300,
            chunks: vec![
                chunk(7, 200, 3, 9, ""),
                chunk(200, 900, 10, 12, "class Ä {"),
                chunk(900, 901, 15, 15, "class Ö {"),
            ],
            definitions: vec![Definition { name: "Ä".to_owned(), line: 10 }],
        };
        let mut data = Vec::new();
        outline.write(&mut data);
        assert_eq!(Outline::read(&data).unwrap(), outline);
        assert!((0..data.len()).all(|len| Outline::read(&data[..len]).is_err() || len > data.len() - 6));
    }
}
