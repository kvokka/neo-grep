//! From a query to ranked chunks: BM25F over the fields of every chunk finds the files, a few features order them, and
//! BM25F picks the chunks of each. The specification is experiments/017-consolidation/README.md, sections 7 to 10, with
//! what experiments/020-semble-gap/recipe.py, experiments/024-one-recipe/README.md, experiments/031-accuracy-ties,
//! experiments/037-tune-otp-juju, experiments/040-symbol-repair and experiments/043-tune-gravitino-velox add.

// Counts are far below 2^52, and chunks and files far below 2^32.
#![allow(clippy::cast_precision_loss, clippy::cast_possible_truncation)]

mod candidates;
mod query;

use std::collections::HashMap;
use std::io;
use std::ops::Range;

use memchr::memmem;

use super::encode::path_names;
use super::index::Index;
use super::recipe::{CONTEXT, DEFINES, Features, GAP, NAMED, WEIGHTS};
use super::segment::{Chunk, Outline};
use super::shimmer;
use crate::scope::trace;
use candidates::depth;

pub struct Query {
    text: String,
    /// With their stems.
    words: Vec<(String, Vec<String>)>,
    /// The parts of all words, one for every stem.
    parts: Vec<String>,
    /// See `symbol_of`.
    symbol: Option<String>,
    /// See `members_of`.
    members: Vec<String>,
    /// The joints of neighbours that have at most one character between them.
    joints: Vec<String>,
    shimmer: shimmer::Query,
    /// The terms of the guessed names with their counts.
    guessed: Vec<(String, f64)>,
    /// The text with these names, for the vectors.
    meaning: String,
}

/// For a stem that no file has: the closest one that exists, and how close it is.
pub type Corrections = HashMap<String, (String, f64)>;

/// A file and a chunk in it, by number.
type Place = (u32, u32);

pub struct Hit {
    pub file: usize,
    pub chunk: Chunk,
    pub score: f64,
}

impl Features {
    fn score(&self, weights: &Self) -> f64 {
        self.bm * weights.bm
            + self.dens * weights.dens
            + self.shimmer * weights.shimmer
            + self.file_vec * weights.file_vec
            + self.def_name * weights.def_name
            + self.lang * weights.lang
            + self.is_test * weights.is_test
            + self.ex_func * weights.ex_func
            + self.extra_frac * weights.extra_frac
            + self.depth_frac * weights.depth_frac
            + self.n_lines * weights.n_lines
            + self.path_vec * weights.path_vec
            + self.doc75 * weights.doc75
            + self.quoted * weights.quoted
    }
}

/// A segment without the files that are no longer as it says.
struct Live {
    /// First chunk, number of chunks and number of every file, in the order of the chunks.
    files: Vec<(u32, u32, usize)>,
    /// Chunks of the others.
    gaps: Vec<Range<u32>>,
}

impl Live {
    /// The place in `files` of the file with this first chunk.
    fn file(&self, first: u32) -> Option<&(u32, u32, usize)> {
        self.files.binary_search_by_key(&first, |file| file.0).ok().map(|at| &self.files[at])
    }

    fn count(&self, chunks: &[u32]) -> usize {
        chunks.len() - self.gaps.iter().map(|gap| within(chunks, gap.clone()).len()).sum::<usize>()
    }
}

/// The positions of the items of `chunks`, which is sorted, that are in `range`.
fn within(chunks: &[u32], range: Range<u32>) -> Range<usize> {
    let start = chunks.partition_point(|&chunk| chunk < range.start);
    start..start + chunks[start..].partition_point(|&chunk| chunk < range.end)
}

/// A part of a word of the query.
struct Part<'a> {
    text: &'a str,
    finder: memmem::Finder<'a>,
    /// How rare its stem is.
    weight: f64,
}

impl<'a> Part<'a> {
    fn new(text: &'a str, weight: f64) -> Self {
        Self { text, finder: memmem::Finder::new(text), weight }
    }
}

/// What every query needs to know about all files of an index.
pub struct Totals {
    live: Vec<Live>,
    /// Of the files that can be found: their number, and what they have together.
    files: f64,
    chunks: f64,
    words: f64,
    depth: f64,
}

/// One query on one index.
pub struct Search<'a> {
    index: &'a Index,
    query: &'a Query,
    totals: &'a Totals,
}

/// The candidates of a query, and what is known about them.
#[cfg_attr(not(test), expect(dead_code, reason = "the parity test looks at every stage"))]
pub struct Candidates {
    /// The terms of the query with their weights.
    pub terms: Vec<(String, f64)>,
    /// The best chunks, best first.
    pub pool: Vec<(Place, f32)>,
    pub gate: f64,
    /// The numbers of the files, ascending.
    pub files: Vec<usize>,
    outlines: Vec<Outline>,
    /// The names that the query wants to see defined.
    wanted: Vec<String>,
    /// Per file, its chunks.
    scores: Vec<Vec<f32>>,
    pub features: Vec<Features>,
}

/// What `Search::look_into` finds, per file.
#[derive(Default)]
struct Looked {
    outlines: Vec<Outline>,
    /// See `Search::best_name`.
    names: Vec<(f64, String)>,
    /// The best score of one of its best chunks by their text, as a share of the best of all.
    shimmer: Vec<f64>,
    /// The largest share of the parts of the query that one of them has in its string literals.
    quoted: Vec<f64>,
    /// The largest share of the parts of the query that one of these chunks says, over all files.
    said: f64,
}

/// The `k` best chunks for the query, best first.
pub fn search(index: &Index, query: &Query, k: usize) -> io::Result<Vec<Hit>> {
    let search = Search::new(index, query);
    let candidates = search.candidates()?;
    let hits = search.rank(candidates, k);
    trace("rank");
    Ok(hits)
}

impl Totals {
    fn new(index: &Index) -> Self {
        let mut live: Vec<Live> = index.segments.iter().map(|_| Live { files: Vec::new(), gaps: Vec::new() }).collect();
        for (number, file) in index.files.iter().enumerate().filter(|(_, file)| file.encoded.count > 0) {
            live[file.segment].files.push((file.encoded.first, file.encoded.count, number));
        }
        for (live, segment) in live.iter_mut().zip(&index.segments) {
            live.files.sort_unstable();
            let mut next = 0;
            for &(first, count, _) in live.files.iter().chain([&(segment.len, 0, 0)]) {
                if first > next {
                    live.gaps.push(next..first);
                }
                next = first + count;
            }
        }
        let (mut files, mut chunks, mut words, mut all_depth) = (0.0, 0.0, 0.0, 0.0);
        for file in index.files.iter().filter(|file| file.encoded.count > 0) {
            files += 1.0;
            chunks += f64::from(file.encoded.count);
            words += f64::from(file.encoded.words);
            all_depth += depth(&file.path);
        }
        Self { live, files, chunks, words, depth: all_depth }
    }
}

impl<'a> Search<'a> {
    pub fn new(index: &'a Index, query: &'a Query) -> Self {
        Self { index, query, totals: index.totals.get_or_init(|| Totals::new(index)) }
    }

    /// The best chunks of the best files. Every further chunk of a file loses `GAP`.
    pub fn rank(&self, candidates: Candidates, k: usize) -> Vec<Hit> {
        let Candidates { files, outlines, wanted, scores, features, .. } = candidates;
        let wanted: Vec<&str> = wanted.iter().map(String::as_str).collect();
        // Of `Type::member`, a file that has only the type is not the place.
        let members: Vec<&str> = self.query.members.iter().map(String::as_str).collect();
        let places = if outlines.iter().any(|outline| outline.defines(&members)) { &members } else { &wanted };
        // What the file gains, and what its best chunk gains on top.
        let gain = |file: usize| {
            if self.query.symbol.is_none() || !outlines[file].defines(places) {
                return (0.0, 0.0);
            }
            let stem = path_names(&self.index.files[files[file]].path).0;
            (if wanted.iter().any(|name| name.eq_ignore_ascii_case(stem)) { NAMED } else { 0.0 }, DEFINES)
        };
        let values = features.iter().enumerate().map(|(file, features)| {
            let (of_file, of_chunk) = gain(file);
            (features.score(&WEIGHTS) + of_file, of_chunk)
        });
        let values: Vec<(f64, f64)> = values.collect();
        let best_of = |file: usize| values[file].0 + values[file].1;
        let mut order: Vec<usize> = (0..files.len()).collect();
        order.sort_by(|&a, &b| best_of(b).total_cmp(&best_of(a)));
        let mut ranked: Vec<(f64, usize, usize)> = Vec::new();
        for &file in order.iter().take(k) {
            let best = scores[file].iter().copied().fold(f32::MIN, f32::max);
            let in_text: Vec<f32> = scores[file].iter().map(|score| score / best).collect();
            let mut shares = in_text.clone();
            let mut seen = Vec::new();
            for (name, line) in self.asked(&wanted, &outlines[file]) {
                // A class comes before its constructors, which have the same name.
                let step = if seen.contains(&name) { 1.0 } else { 2.0 };
                seen.push(name);
                let defines = |chunk: &Chunk| (chunk.start_line..=chunk.end_line).contains(&line);
                for (at, _) in outlines[file].chunks.iter().enumerate().filter(|(_, chunk)| defines(chunk)) {
                    shares[at] = shares[at].max(step + in_text[at]);
                }
            }
            let mut chunks: Vec<usize> = (0..shares.len()).filter(|&chunk| shares[chunk] > 0.0).collect();
            chunks.sort_by(|&a, &b| shares[b].total_cmp(&shares[a]));
            let further = std::iter::successors(Some(values[file].0 - GAP), |value| Some(value - GAP));
            let worth = std::iter::once(best_of(file)).chain(further);
            ranked.extend(chunks.into_iter().zip(worth).map(|(chunk, value)| (value, file, chunk)));
        }
        ranked.sort_by(|a, b| b.0.total_cmp(&a.0));

        let mut shown: Vec<(usize, Range<usize>)> = Vec::new();
        let mut hits = Vec::new();
        for (score, file, chunk) in ranked {
            let chunks = &outlines[file].chunks;
            let is_shown = |at: usize| shown.iter().any(|(other, range)| *other == file && range.contains(&at));
            if hits.len() == k || is_shown(chunk) {
                continue;
            }
            let range = with_context(chunks, chunk, CONTEXT / (hits.len() as u32 + 1), is_shown);
            let (first, last) = (&chunks[range.start], &chunks[range.end - 1]);
            let chunk = Chunk { end: last.end, end_line: last.end_line, ..first.clone() };
            hits.push(Hit { file: files[file], chunk, score });
            shown.push((file, range));
        }
        hits
    }
}

/// The chunk with its neighbours, the smaller one first, up to `lines` lines.
fn with_context(chunks: &[Chunk], chunk: usize, lines: u32, is_shown: impl Fn(usize) -> bool) -> Range<usize> {
    let mut range = chunk..chunk + 1;
    loop {
        let before = range.start.checked_sub(1).filter(|&at| !is_shown(at)).map(|at| at..range.end);
        let after = (range.end < chunks.len() && !is_shown(range.end)).then(|| range.start..range.end + 1);
        let size = |range: &Range<usize>| chunks[range.end - 1].end_line + 1 - chunks[range.start].start_line;
        match before.into_iter().chain(after).min_by_key(size).filter(|range| size(range) <= lines) {
            Some(wider) => range = wider,
            None => return range,
        }
    }
}

#[cfg(test)]
mod tests;
