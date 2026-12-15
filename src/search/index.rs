//! The searchable form of a directory: chunk table, sparse postings and dense matrix, all plain arrays.

// Files are at most 1 MB, so offsets and lines fit u32; a directory with 2^32 chunks or postings is out of reach.
#![allow(clippy::cast_possible_truncation)]

use std::cmp::Reverse;
use std::path::Path;
use std::sync::atomic::{AtomicUsize, Ordering};

use tree_sitter::Parser;

use super::model::{self, DIM, SPARSE_VOCAB_SIZE, SparseSums, Tokens};
use super::{chunk, walk};

pub struct Index {
    pub files: Vec<File>,
    pub chunks: Vec<Chunk>,
    /// One unit vector of `DIM` values per chunk.
    pub vectors: Vec<f32>,
    /// The postings of token `t` are `postings[offsets[t]..offsets[t + 1]]`, as (chunk, weight) in chunk order.
    pub offsets: Vec<u32>,
    pub postings: Vec<(u32, f32)>,
}

pub struct File {
    /// Relative to the searched directory, with `/`.
    pub path: String,
    pub text: String,
}

pub struct Chunk {
    pub file: u32,
    pub start: u32,
    pub end: u32,
    pub start_line: u32,
    pub end_line: u32,
}

impl Index {
    pub fn text(&self, chunk: &Chunk) -> &str {
        &self.files[chunk.file as usize].text[chunk.start as usize..chunk.end as usize]
    }
}

/// What one file adds to the index.
struct Part {
    file: File,
    spans: Vec<chunk::Span>,
    vectors: Vec<f32>,
    /// Per span, the (token, weight) pairs of its sparse vector.
    sparse: Vec<Vec<(u32, f32)>>,
}

pub fn build(root: &Path) -> std::io::Result<Index> {
    let files = walk::files(root)?;
    // Largest first, so that no thread is left alone with a big file at the end.
    let mut order: Vec<usize> = (0..files.len()).collect();
    order.sort_by_key(|&i| Reverse(files[i].1));
    let next = AtomicUsize::new(0);
    let work = || {
        let (mut parser, mut sums, mut parts) = (Parser::new(), SparseSums::new(), Vec::new());
        while let Some(&i) = order.get(next.fetch_add(1, Ordering::Relaxed)) {
            parts.extend(encode(&mut parser, &mut sums, root, &files[i].0).map(|part| (i, part)));
        }
        parts
    };
    let threads = std::thread::available_parallelism().map_or(1, std::num::NonZero::get).min(files.len());
    let mut parts: Vec<(usize, Part)> = std::thread::scope(|scope| {
        let workers: Vec<_> = (0..threads).map(|_| scope.spawn(work)).collect();
        workers.into_iter().flat_map(|worker| worker.join().expect("an index worker panicked")).collect()
    });
    parts.sort_unstable_by_key(|&(i, _)| i);
    Ok(assemble(parts.into_iter().map(|(_, part)| part).collect()))
}

/// None for a file that is gone or cannot be read.
fn encode(parser: &mut Parser, sums: &mut SparseSums, root: &Path, path: &Path) -> Option<Part> {
    let mut text = String::from_utf8_lossy(&std::fs::read(path).ok()?).into_owned();
    let path = path.strip_prefix(root).ok()?;
    if text.contains('\r') {
        text = text.replace("\r\n", "\n").replace('\r', "\n");
    }
    let spans = chunk::chunks(parser, path, &text);
    let path_tokens = Tokens::of(&path_text(path));
    let mut vectors = Vec::with_capacity(spans.len() * DIM);
    let mut sparse = Vec::with_capacity(spans.len());
    for span in &spans {
        let mut tokens = Tokens::of(&text[span.bytes.clone()]);
        vectors.extend(model::dense_vector(&tokens.dense));
        tokens.sparse.extend(&path_tokens.sparse);
        sparse.push(sums.document(&tokens.sparse));
    }
    Some(Part { file: File { path: path.to_string_lossy().into_owned(), text }, spans, vectors, sparse })
}

/// Names that every chunk of the file is also found by: the file stem three times, the last three directories once.
pub fn path_text(path: &Path) -> String {
    let stem = path.file_stem().unwrap_or_default().to_string_lossy();
    let dirs: Vec<_> = path.parent().into_iter().flatten().map(std::ffi::OsStr::to_string_lossy).collect();
    format!("{stem} {stem} {stem} {}", dirs[dirs.len().saturating_sub(3)..].join(" "))
}

fn assemble(parts: Vec<Part>) -> Index {
    let mut offsets = vec![0_u32; SPARSE_VOCAB_SIZE + 1];
    for &(token, _) in parts.iter().flat_map(|part| &part.sparse).flatten() {
        offsets[token as usize + 1] += 1;
    }
    for token in 0..SPARSE_VOCAB_SIZE {
        offsets[token + 1] += offsets[token];
    }
    let mut next = offsets.clone();
    let mut postings = vec![(0, 0.0); offsets[SPARSE_VOCAB_SIZE] as usize];
    let mut index = Index { files: Vec::new(), chunks: Vec::new(), vectors: Vec::new(), offsets, postings: Vec::new() };
    for part in parts {
        for (span, sparse) in part.spans.iter().zip(&part.sparse) {
            for &(token, weight) in sparse {
                let at = &mut next[token as usize];
                postings[*at as usize] = (index.chunks.len() as u32, weight);
                *at += 1;
            }
            index.chunks.push(Chunk {
                file: index.files.len() as u32,
                start: span.bytes.start as u32,
                end: span.bytes.end as u32,
                start_line: span.lines.0 as u32,
                end_line: span.lines.1 as u32,
            });
        }
        index.vectors.extend(part.vectors);
        index.files.push(part.file);
    }
    Index { postings, ..index }
}
