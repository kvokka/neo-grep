//! What a query runs on: the current files in name order. The chunks of a file come from the semantic index when the file
//! is unchanged, and are made in memory otherwise, which is the only source when there is no index.
//!
//! Chunks are numbered in the order of the files, so that ties resolve the same way wherever a chunk comes from.

// Files are at most 1 MB, so offsets and lines fit u32; a directory with 2^32 chunks or postings is out of reach.
#![allow(clippy::cast_possible_truncation)]

use std::cell::{Cell, OnceCell};
use std::cmp::Reverse;
use std::io;
use std::path::Path;
use std::sync::atomic::{AtomicU64, AtomicUsize, Ordering};
use std::time::Instant;

use tree_sitter::Parser;

use super::chunk;
use super::model::{self, Row, SPARSE_VOCAB_SIZE, SparseSums, Tokens};
use super::query::Query;
use super::store::{Scores, Store};
use super::walk::{Found, Rules, Tables};
use crate::index::{Stamp, find_root, now_ns, spawn_build};
use crate::scope::trace;

/// A larger file has no chunks.
const MAX_FILE_BYTES: u64 = 1_000_000;
/// More changed bytes than this are worth a rebuild: they are chunked again on every query.
const MAX_OVERLAY_BYTES: u64 = 256 << 10;
/// A rebuild for changed files waits until the index is this old: it writes the whole index.
const MIN_AGE_NS: u64 = 30_000_000_000;

pub struct Index {
    /// In name order.
    pub files: Vec<File>,
    /// The number of chunks.
    pub len: u32,
    /// The files that are not in the store.
    pub fresh: Fresh,
    pub store: Option<Store>,
    /// What the store says about the query that the index was loaded for.
    pub scores: Scores,
    /// The first failure to read a chunk. What was computed since is wrong.
    failure: Cell<Option<io::Error>>,
}

pub struct File {
    /// Relative to the searched directory, with `/`.
    pub path: String,
    /// The number of the first chunk.
    pub first: u32,
    pub count: u32,
    pub source: Source,
    chunks: OnceCell<Vec<Chunk>>,
    text: OnceCell<String>,
}

pub enum Source {
    /// The number of the first chunk among the fresh ones.
    Fresh(u32),
    /// The number of the record.
    Stored(usize),
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Chunk {
    pub start: u32,
    pub end: u32,
    pub start_line: u32,
    pub end_line: u32,
}

/// The scoring data of chunks in memory, numbered from 0.
#[derive(Default)]
pub struct Fresh {
    pub rows: Vec<Row>,
    /// The postings of token `t` are `postings[offsets[t]..offsets[t + 1]]`, as (chunk, weight) in chunk order.
    pub offsets: Vec<u32>,
    pub postings: Vec<(u32, f32)>,
}

/// What one file adds to an index.
#[derive(Default)]
pub struct Part {
    pub text: String,
    pub chunks: Vec<Chunk>,
    pub rows: Vec<Row>,
    /// Per chunk, the (token, weight) pairs of its sparse vector.
    pub sparse: Vec<Vec<(u32, f32)>>,
}

impl Index {
    /// Everything in memory.
    pub fn in_memory(rules: &Rules) -> io::Result<Self> {
        Ok(Self::new(rules, rules.walk()?, None))
    }

    /// From the semantic index, with the files that have changed since in memory. Good for this one query. `None` when
    /// there is no index.
    pub fn load(rules: &Rules, query: &Query) -> io::Result<Option<Self>> {
        // The freshness check waits for the kernel and needs nothing from the semantic index, so both run at once.
        let Some((mut store, scores, entered, tables)) = std::thread::scope(|scope| {
            let tables = scope.spawn(|| {
                // A damaged text index is the business of the rebuild below.
                let tables = Tables::open(rules).unwrap_or_default()?;
                let deltas = tables.changes();
                Some((tables, deltas))
            });
            let store = match Store::open(rules) {
                Ok(Some(store)) => store,
                Ok(None) => return Ok(None),
                Err(err) => return Err(err),
            };
            trace("open the semantic index");
            let (scores, entered) = std::thread::scope(|scope| {
                let entered = scope.spawn(|| rules.walk_below(store.entered.iter().map(String::as_str)));
                (store.score(query), entered.join().expect("the walk panicked"))
            });
            trace("read the semantic index");
            Ok(Some((store, scores?, entered, tables.join().expect("the freshness check panicked"))))
        })?
        else {
            return Ok(None);
        };
        trace("wait for the freshness check");
        // The paths move to the list and from there to the files.
        let known = store.records.iter_mut().map(|record| {
            let place = record.place?;
            Some((std::mem::take(&mut record.path), place))
        });
        // Without a text index, then and now, a rebuild changes nothing.
        let is_bound = tables.is_some() || store.tables.is_some();
        let tables = tables.filter(|(tables, _)| Some(tables.built()) == store.tables);
        let listed = tables.and_then(|(tables, deltas)| {
            let listed = tables.list(rules, deltas?, known, entered);
            // Freeing its small strings takes longer than making the list, and the process is about to end.
            std::mem::forget(tables);
            listed
        });
        let in_doubt = listed.is_none() && is_bound;
        let found = listed.map_or_else(
            || {
                trace("walk: the text index has no list");
                rules.walk()
            },
            Ok,
        )?;
        trace("list files");
        let built = store.built;
        let mut index = Self::new(rules, found, Some(store));
        index.scores = scores;
        let overlay: u64 = index.files.iter().map(|file| file.text.get().map_or(0, |text| text.len() as u64)).sum();
        if (in_doubt || overlay > MAX_OVERLAY_BYTES) && now_ns().saturating_sub(built) > MIN_AGE_NS {
            spawn_build(&find_root(&rules.root), Some(&rules.root));
        }
        trace(&format!("chunk {} files", index.files.iter().filter(|file| file.text.get().is_some()).count()));
        Ok(Some(index))
    }

    fn new(rules: &Rules, found: Vec<Found>, store: Option<Store>) -> Self {
        let reused = store.as_ref().map_or_else(|| vec![None; found.len()], |store| store.reusable(&found));
        let missing: Vec<&Found> =
            found.iter().zip(&reused).filter(|(_, r)| r.is_none()).map(|(file, _)| file).collect();
        let take = |parts: &mut Vec<_>, i, part: Option<Part>| parts.push((i, part.unwrap_or_default()));
        let parts = encode(&rules.root, &missing, Vec::new, take, |parts| parts);
        let mut parts: Vec<(usize, Part)> = parts.into_iter().flatten().collect();
        parts.sort_unstable_by_key(|&(i, _)| i);
        let mut parts: Vec<Part> = parts.into_iter().map(|(_, part)| part).collect();
        let fresh = Fresh::new(&mut parts);

        let (files, scores) = (Vec::with_capacity(found.len()), Scores::default());
        let mut index = Self { files, len: 0, fresh, store, scores, failure: Cell::new(None) };
        let (mut parts, mut fresh_first) = (parts.into_iter(), 0);
        for (file, record) in found.into_iter().zip(reused) {
            let path = file.path.into_os_string().into_string();
            let path = path.unwrap_or_else(|path| path.to_string_lossy().into_owned());
            let (source, count, chunks, text) = if let (Some(record), Some(store)) = (record, &index.store) {
                (Source::Stored(record), store.records[record].count, OnceCell::new(), OnceCell::new())
            } else {
                let part = parts.next().unwrap_or_default();
                let (source, count) = (Source::Fresh(fresh_first), part.chunks.len() as u32);
                fresh_first += count;
                (source, count, part.chunks.into(), part.text.into())
            };
            index.files.push(File { path, first: index.len, count, source, chunks, text });
            index.len += count;
        }
        index
    }

    /// The number of the file that `chunk` is in.
    pub fn file_of(&self, chunk: u32) -> usize {
        // Of files with the same first chunk, only the last one has chunks.
        self.files.partition_point(|file| file.first <= chunk) - 1
    }

    pub fn path(&self, chunk: u32) -> &str {
        &self.files[self.file_of(chunk)].path
    }

    pub fn chunk(&self, chunk: u32) -> Chunk {
        let file = &self.files[self.file_of(chunk)];
        let chunks = file.chunks.get_or_init(|| {
            let (Source::Stored(record), Some(store)) = (&file.source, &self.store) else { return Vec::new() };
            self.or_fail(store.chunks(*record))
        });
        chunks.get((chunk - file.first) as usize).copied().unwrap_or(Chunk {
            start: 0,
            end: 0,
            start_line: 1,
            end_line: 1,
        })
    }

    pub fn text(&self, chunk: u32) -> &str {
        let file = &self.files[self.file_of(chunk)];
        let text = file.text.get_or_init(|| {
            let (Source::Stored(record), Some(store)) = (&file.source, &self.store) else { return String::new() };
            self.or_fail(store.text(*record, &file.path))
        });
        let Chunk { start, end, .. } = self.chunk(chunk);
        text.get(start as usize..end as usize)
            .unwrap_or_else(|| self.or_fail(Err(crate::index::invalid("a chunk is outside of its file"))))
    }

    /// Ranking has many places that look at a chunk and none that could go on without it, so a failure is kept aside.
    fn or_fail<T: Default>(&self, result: io::Result<T>) -> T {
        result.unwrap_or_else(|err| {
            self.failure.set(Some(err));
            T::default()
        })
    }

    /// Call this after the last use: an error means that a chunk could not be read and that the results are wrong.
    pub fn check(&self) -> io::Result<()> {
        self.failure.take().map_or(Ok(()), Err)
    }
}

impl Fresh {
    /// Takes the vectors out of `parts`.
    pub fn new(parts: &mut [Part]) -> Self {
        let mut offsets = vec![0_u32; SPARSE_VOCAB_SIZE + 1];
        for &(token, _) in parts.iter().flat_map(|part| &part.sparse).flatten() {
            offsets[token as usize + 1] += 1;
        }
        for token in 0..SPARSE_VOCAB_SIZE {
            offsets[token + 1] += offsets[token];
        }
        let mut next = offsets.clone();
        let mut postings = vec![(0, 0.0); offsets[SPARSE_VOCAB_SIZE] as usize];
        let mut rows = Vec::with_capacity(parts.iter().map(|part| part.rows.len()).sum());
        for part in parts {
            for (row, sparse) in part.rows.drain(..).zip(part.sparse.drain(..)) {
                for (token, weight) in sparse {
                    let at = &mut next[token as usize];
                    postings[*at as usize] = (rows.len() as u32, weight);
                    *at += 1;
                }
                rows.push(row);
            }
        }
        Self { rows, offsets, postings }
    }
}

/// Where the threads of a build spend their time, in nanoseconds. Cutting includes parsing, encoding tokenizing.
pub static PARSING: AtomicU64 = AtomicU64::new(0);
pub static CUTTING: AtomicU64 = AtomicU64::new(0);
pub static TOKENIZING: AtomicU64 = AtomicU64::new(0);
pub static ENCODING: AtomicU64 = AtomicU64::new(0);

/// Runs `work` and adds its time to `counter`.
pub fn timed<T>(counter: &AtomicU64, work: impl FnOnce() -> T) -> T {
    let started = Instant::now();
    let result = work();
    counter.fetch_add(started.elapsed().as_nanos() as u64, Ordering::Relaxed);
    result
}

/// Chunks and encodes `files` in parallel. Every thread has a state from `init`, gives it every part, with the position
/// of the file, in `take`, and turns it into its result with `finish`.
pub fn encode<S, T: Send>(
    root: &Path,
    files: &[&Found],
    init: impl Fn() -> S + Sync,
    take: impl Fn(&mut S, usize, Option<Part>) + Sync,
    finish: impl Fn(S) -> T + Sync,
) -> Vec<T> {
    // Largest first, so that no thread is left alone with a big file at the end.
    let mut order: Vec<usize> = (0..files.len()).collect();
    order.sort_by_key(|&i| Reverse(files[i].stamp.size));
    let next = AtomicUsize::new(0);
    let work = || {
        let (mut parser, mut sums, mut state) = (Parser::new(), SparseSums::new(), init());
        while let Some(&i) = order.get(next.fetch_add(1, Ordering::Relaxed)) {
            take(&mut state, i, encode_file(&mut parser, &mut sums, root, files[i]));
        }
        finish(state)
    };
    let threads = std::thread::available_parallelism().map_or(1, std::num::NonZero::get).min(files.len());
    std::thread::scope(|scope| {
        let workers: Vec<_> = (0..threads).map(|_| scope.spawn(work)).collect();
        workers.into_iter().map(|worker| worker.join().expect("an index worker panicked")).collect()
    })
}

/// The text of a file as it is searched, and the stamp it had then.
pub fn read_text(path: &Path) -> io::Result<(String, Stamp)> {
    let mut file = std::fs::File::open(path)?;
    let stamp = Stamp::new(file.metadata())?;
    let mut bytes = Vec::with_capacity(stamp.size as usize + 1);
    io::Read::read_to_end(&mut file, &mut bytes)?;
    let mut text = String::from_utf8(bytes).unwrap_or_else(|err| String::from_utf8_lossy(err.as_bytes()).into_owned());
    if text.contains('\r') {
        text = text.replace("\r\n", "\n").replace('\r', "\n");
    }
    Ok((text, stamp))
}

/// `None` for a file that is gone or cannot be read.
fn encode_file(parser: &mut Parser, sums: &mut SparseSums, root: &Path, file: &Found) -> Option<Part> {
    if file.stamp.size > MAX_FILE_BYTES {
        return Some(Part::default());
    }
    let (text, _) = read_text(&root.join(&file.path)).ok()?;
    let spans = timed(&CUTTING, || chunk::chunks(parser, &file.path, &text));
    let (rows, sparse) = timed(&ENCODING, || {
        let path_tokens = Tokens::of(&path_text(&file.path));
        let vectors = spans.iter().map(|span| {
            let mut tokens = timed(&TOKENIZING, || Tokens::of(&text[span.bytes.clone()]));
            let row = model::dense_row(&tokens.dense);
            tokens.sparse.extend(&path_tokens.sparse);
            (row, sums.document(&tokens.sparse))
        });
        vectors.unzip()
    });
    let chunk = |span: &chunk::Span| Chunk {
        start: span.bytes.start as u32,
        end: span.bytes.end as u32,
        start_line: span.lines.0 as u32,
        end_line: span.lines.1 as u32,
    };
    Some(Part { chunks: spans.iter().map(chunk).collect(), text, rows, sparse })
}

/// Names that every chunk of the file is also found by: the file stem three times, the last three directories once.
pub fn path_text(path: &Path) -> String {
    let stem = path.file_stem().unwrap_or_default().to_string_lossy();
    let dirs: Vec<_> = path.parent().into_iter().flatten().map(std::ffi::OsStr::to_string_lossy).collect();
    format!("{stem} {stem} {stem} {}", dirs[dirs.len().saturating_sub(3)..].join(" "))
}
