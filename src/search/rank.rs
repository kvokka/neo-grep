//! From a query to ranked chunks: BM25F over the fields of every chunk finds the files, a few features order them, and
//! BM25F picks the chunks of each. The specification is experiments/017-consolidation/README.md, sections 7 to 10, with
//! what experiments/020-semble-gap/recipe.py, experiments/024-one-recipe/README.md, experiments/031-accuracy-ties,
//! experiments/037-tune-otp-juju, experiments/040-symbol-repair and experiments/043-tune-gravitino-velox add.

// Counts are far below 2^52, and chunks and files far below 2^32.
#![allow(clippy::cast_precision_loss, clippy::cast_possible_truncation)]

use std::collections::{HashMap, HashSet};
use std::io;
use std::ops::Range;

use memchr::{memchr2, memchr3, memmem};

use super::encode::{Encoded, file_name_stems, file_name_term, path_names};
use super::index::{Index, text};
use super::lang;
use super::recipe::{
    CONTEXT, DEFINES, DENSITY_K1, FILE_K1, FILE_LENGTH, FILE_POOL, Features, GAP, GATE, K1, LINES_SCALE, NAMED,
    PATH_K1, PATH_WEIGHT, POOL, QUOTED, SAID, SECTIONS, TEXT_POOL, UNDEFINED, WEAK, WEIGHTS,
};
use super::segment::{Chunk, Lists, Outline, Segment, unpack};
use super::shimmer;
use super::stem::start;
use super::vector;
use super::words::{edits, exact_term, is_stopword, parts, stems, terms, words};
use crate::scope::{par_map, trace};

/// What ends every part of a qualified name but the last.
const SEPARATORS: [char; 4] = ['.', ':', '>', '\\'];
/// Words that say what kind of definition a symbol is.
const KINDS: &str = "class interface struct enum record trait type function method func def fn object module";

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

impl Query {
    pub fn new(text: &str) -> Self {
        let text = text.trim().to_owned();
        let found: Vec<(usize, &str)> = words(&text).collect();
        let words: Vec<_> = found.iter().map(|(_, word)| ((*word).to_owned(), stems(word))).collect();
        let joint = |i: usize| {
            let ((at, word), (next, _)) = (found[i], found[i + 1]);
            let between = text[at + word.len()..next].chars().count();
            (between <= 1).then_some(words[i].1.last()?.clone() + words[i + 1].1.first()?)
        };
        let joints = (1..found.len()).filter_map(|i| joint(i - 1)).collect();
        let parts = found.iter().flat_map(|(_, word)| parts(word)).collect();
        let symbol = symbol_of(&text).map(str::to_owned);
        let shimmer = shimmer::Query::new(&text);
        let mut query = Self { joints, words, parts, symbol, members: Vec::new(), shimmer, text };
        query.members = query.members_of().into_iter().map(str::to_owned).collect();
        query
    }

    /// The words that say what the query is about.
    fn content(&self) -> impl Iterator<Item = &(String, Vec<String>)> {
        self.words.iter().filter(|(word, _)| !is_stopword(word))
    }

    /// The different stems of these words, corrected.
    fn content_stems(&self, corrections: &Corrections) -> Vec<String> {
        let mut content: Vec<String> = Vec::new();
        for stem in self.content().flat_map(|(_, stems)| stems).filter(|stem| stem.chars().count() > 1) {
            let stem = corrections.get(stem).map_or(stem, |(term, _)| term);
            if !content.contains(stem) {
                content.push(stem.clone());
            }
        }
        content
    }

    /// The terms with their counts, in the order of the query. A stem with a correction counts as both.
    pub fn terms(&self, corrections: &Corrections) -> Vec<(String, f64)> {
        let mut counts: Vec<(String, f64)> = Vec::new();
        let only_stopwords = self.content().next().is_none();
        for (_, stems) in self.words.iter().filter(|(word, _)| only_stopwords || !is_stopword(word)) {
            for term in terms(stems.clone()) {
                *count_of(&mut counts, term) += 1.0;
            }
            if !stems.is_empty() {
                *count_of(&mut counts, exact_term(stems)) += WEAK;
            }
            for (term, closeness) in stems.iter().filter_map(|stem| corrections.get(stem)) {
                let count = count_of(&mut counts, term.clone());
                *count = count.max(*closeness);
            }
        }
        for joint in &self.joints {
            *count_of(&mut counts, joint.clone()) += WEAK;
        }
        counts
    }

    /// Reads the lists of the terms, which the segment keeps. The search will see an error again.
    pub fn warm_up(&self, segment: &Segment) {
        for (term, _) in self.terms(&HashMap::new()) {
            let _ = segment.lists(&term);
        }
    }

    /// Names that somebody who writes them like this wants to see defined.
    fn wanted(&self) -> Vec<&str> {
        let is_name = |word: &str| {
            let inner = word.trim_matches('_');
            let has_hump = inner.as_bytes().windows(2).any(|pair| {
                pair[0].is_ascii_alphanumeric() && !pair[0].is_ascii_uppercase() && pair[1].is_ascii_uppercase()
            });
            has_hump || inner.contains('_') || word.starts_with('_')
        };
        let mut wanted: Vec<&str> =
            self.words.iter().map(|(word, _)| word.as_str()).filter(|word| is_name(word)).collect();
        wanted.extend(self.symbol.iter().filter_map(|symbol| symbol.rsplit(SEPARATORS).next()));
        wanted.retain(|name| name.chars().count() > 1);
        wanted
    }

    /// What `Type.member` asks for, and in a sentence the word behind every name: `Type member: what if`.
    fn members_of(&self) -> Vec<&str> {
        if let Some(symbol) = &self.symbol {
            return symbol.rsplit_once(SEPARATORS).map(|(_, member)| member).into_iter().collect();
        }
        let (wanted, found): (_, Vec<(usize, &str)>) = (self.wanted(), words(&self.text).collect());
        let is_member = |pair: &&[(usize, &str)]| {
            let ((at, name), (next, _)) = (pair[0], pair[1]);
            wanted.contains(&name) && [" ", ".", "::", "#", "->"].contains(&&self.text[at + name.len()..next])
        };
        found.windows(2).filter(is_member).map(|pair| pair[1].1).collect()
    }
}

fn count_of(counts: &mut Vec<(String, f64)>, term: String) -> &mut f64 {
    let at = counts.iter().position(|(known, _)| *known == term).unwrap_or_else(|| {
        counts.push((term, 0.0));
        counts.len() - 1
    });
    &mut counts[at].1
}

/// The one symbol that is the whole query, but for words like `class`.
fn symbol_of(query: &str) -> Option<&str> {
    if is_symbol(query) {
        return Some(query);
    }
    let is_kind = |word: &str| KINDS.split(' ').any(|kind| kind.eq_ignore_ascii_case(word));
    let mut names = query.split_whitespace().filter(|word| !is_kind(word));
    names.next().filter(|name| names.next().is_none() && is_symbol(name))
}

/// A qualified name, or one identifier that is not a plain lowercase word.
fn is_symbol(query: &str) -> bool {
    let plain = query.replace("::", ".").replace("->", ".").replace('\\', ".");
    let identifier = |part: &str| {
        part.starts_with(|c: char| c.is_ascii_alphabetic() || c == '_')
            && part.chars().all(|c| c.is_ascii_alphanumeric() || c == '_')
    };
    plain.split('.').all(identifier) && plain.contains(|c: char| c == '.' || c == '_' || c.is_ascii_uppercase())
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

    /// What every segment has for the term.
    fn lists(&self, term: &str) -> io::Result<Vec<(&Live, std::sync::Arc<Lists>)>> {
        self.totals
            .live
            .iter()
            .zip(&self.index.segments)
            .map(|(live, segment)| Ok((live, segment.lists(term)?)))
            .collect()
    }

    /// The number of chunks with the term in their text, and of the ones that have it only in the path of their file.
    fn chunks_with(&self, term: &str) -> io::Result<(usize, usize)> {
        let (mut in_text, mut in_path) = (0, 0);
        for (live, lists) in self.lists(term)? {
            in_text += live.count(&lists.chunks);
            for (first, count, _) in lists.paths.iter().filter_map(|(file, _)| live.file(*file)) {
                in_path += *count as usize - within(&lists.chunks, *first..first + count).len();
            }
        }
        Ok((in_text, in_path))
    }

    /// The number of files in `Lists::definers` of the term.
    fn definers(&self, term: &str) -> io::Result<usize> {
        let mut definers = 0;
        for segment in &self.index.segments {
            definers += segment.definers(term)?;
        }
        Ok(definers - self.index.gone.get(term).copied().unwrap_or_default().min(definers))
    }

    fn is_known(&self, term: &str) -> io::Result<bool> {
        Ok(self.chunks_with(term)? != (0, 0))
    }

    /// The closest term of the index for a word that no file has, and how close it is.
    fn correction(&self, stem: &str) -> io::Result<Option<(String, f64)>> {
        let len = stem.chars().count();
        if len < 4 || !stem.chars().all(char::is_alphabetic) || self.is_known(stem)? {
            return Ok(None);
        }
        let limit = if len < 8 { 1 } else { 2 };
        let (ours, mut near) = (letters(stem), HashSet::new());
        let first = stem.chars().next().map_or(String::new(), String::from);
        for segment in &self.index.segments {
            segment.terms_with(&first, |term| {
                // One edit changes at most two letters of the set, which rules out almost every term.
                if (letters(term) ^ ours).count_ones() as usize <= 2 * limit * first.len()
                    && let Some(edits) = edits(stem, term, limit)
                {
                    near.insert((edits, term.to_owned()));
                }
            })?;
        }
        let mut best = None;
        for (edits, term) in near {
            let (in_text, in_path) = self.chunks_with(&term)?;
            if in_text + in_path > 0 {
                let key = (edits, std::cmp::Reverse(in_text), term);
                best = Some(best.map_or(key.clone(), |best: (usize, _, _)| best.min(key)));
            }
        }
        Ok(best.map(|(edits, _, term)| (term, 1.0 - edits as f64 / len as f64)))
    }

    fn corrections(&self) -> io::Result<Corrections> {
        let mut corrections = HashMap::new();
        for stem in self.query.words.iter().flat_map(|(_, stems)| stems) {
            if let Some(correction) = self.correction(stem)? {
                corrections.insert(stem.clone(), correction);
            }
        }
        Ok(corrections)
    }

    /// How rare a term is among the chunks.
    fn rarity(&self, term: &str) -> io::Result<f64> {
        let (in_text, in_path) = self.chunks_with(term)?;
        Ok(rarity(self.totals.chunks, (in_text + in_path) as f64))
    }

    /// The terms of the query and their weights: the root of the count, times how rare the term is.
    fn terms(&self, corrections: &Corrections) -> io::Result<Vec<(String, f64)>> {
        let mut counts = self.query.terms(corrections);
        for (term, count) in &mut counts {
            *count = count.sqrt() * self.rarity(term)?;
        }
        Ok(counts)
    }

    /// The less the query says, the more it matters which file is the main one.
    fn gate(&self, content: &[String]) -> io::Result<f64> {
        let said: f64 = content.iter().map(|stem| self.rarity(stem)).sum::<io::Result<f64>>()?;
        let (open, shut) = GATE;
        Ok(((shut - said) / (shut - open)).clamp(0.0, 1.0))
    }

    fn parts(&self) -> io::Result<Vec<Part<'_>>> {
        let stems =
            self.query.words.iter().flat_map(|(word, stems)| stems.iter().map(|stem| (is_stopword(word), stem)));
        let rarity =
            |(is_stop, stem): (bool, &String)| if is_stop { self.rarity_in_text(stem) } else { self.rarity(stem) };
        self.query.parts.iter().zip(stems).map(|(part, stem)| Ok(Part::new(part, rarity(stem)?))).collect()
    }

    /// `rarity`, but for a stopword: it is in few paths, and has the longest lists of all. The number of its chunks is in
    /// the dictionary.
    fn rarity_in_text(&self, term: &str) -> io::Result<f64> {
        let mut chunks = 0;
        for (live, segment) in self.totals.live.iter().zip(&self.index.segments) {
            // Some chunks can be of files that have changed.
            chunks +=
                if live.gaps.is_empty() { segment.count(term)? } else { live.count(&segment.lists(term)?.chunks) };
        }
        Ok(rarity(self.totals.chunks, chunks as f64))
    }

    pub fn candidates(&self) -> io::Result<Candidates> {
        let corrections = self.corrections()?;
        let terms = self.terms(&corrections)?;
        trace("find the terms");
        let (scores, in_paths) = self.bm25f(&terms)?;
        let scores_of = |file: usize| {
            let Encoded { first, count, .. } = self.index.files[file].encoded;
            let in_text = &scores[self.index.files[file].segment][first as usize..(first + count) as usize];
            let in_path = in_paths[file];
            in_text.iter().map(move |score| score + in_path)
        };
        // The best chunk of every file. Without these one long file could take all places in the pool.
        let top = |file: usize| {
            let Encoded { first, count, .. } = self.index.files[file].encoded;
            let in_text = &scores[self.index.files[file].segment][first as usize..(first + count) as usize];
            // No score is negative, so their bits have the same order, and integers are compared many at a time.
            f32::from_bits(in_text.iter().map(|score| score.to_bits()).fold(0, u32::max)) + in_paths[file]
        };
        let all_tops: Vec<f32> = (0..self.index.files.len()).map(top).collect();
        let found = (0..).zip(&all_tops).filter(|(_, score)| **score > 0.0);
        let mut tops = best(found.map(|(file, score)| ((file, 0), *score)), POOL);
        // That many chunks are at least this good, so only a few files have chunks for the pool.
        let floor = tops.get(POOL - 1).map_or(0.0, |(_, score)| *score);
        tops.truncate(FILE_POOL);
        let chunks = |file: usize| (0..).zip(scores_of(file)).map(move |(chunk, score)| ((file as u32, chunk), score));
        let near = (0..all_tops.len()).filter(|&file| all_tops[file] >= floor);
        let pool = best(near.flat_map(chunks).filter(|(_, score)| *score > 0.0), POOL);
        trace("score the chunks");

        let mut files: Vec<usize> = pool.iter().chain(&tops).map(|((file, _), _)| *file as usize).collect();
        files.sort_unstable();
        files.dedup();
        let scores: Vec<Vec<f32>> = files.iter().map(|&file| scores_of(file).collect()).collect();
        let content = self.query.content_stems(&corrections);
        let mut gate = self.gate(&content)?;
        let parts = self.parts()?;
        // Only an open gate can be shut by the texts, and a symbol is no message.
        let uses = (gate > 0.0, self.query.symbol.is_none());
        let mut wanted = self.query.wanted();
        let density = self.density(&terms, &files, &in_paths)?;
        trace("add up the files");
        let Looked { outlines, names, shimmer, quoted, said } =
            self.look_into(&files, &self.texts(&files, &pool, &scores), &content, &parts, uses)?;
        trace("look into the files");
        let definers = |wanted: &[&str]| outlines.iter().filter(|outline| outline.defines(wanted)).count();
        let is_symbol = self.query.symbol.is_some();
        if is_symbol && definers(&wanted) == 0 {
            // Nobody has it like this, so it can have a typo or be written in another style: `getUser` for `get_user`.
            wanted.extend(names.iter().filter(|(share, _)| *share > 1.0 - 1e-9).map(|(_, name)| name.as_str()));
        }
        let whole = [self.query.text.as_str()];
        let definers = definers(if is_symbol { &wanted } else { &whole });
        if said >= SAID || (is_symbol && definers == 1) {
            gate = 0.0;
        }
        let paths: Vec<&str> = files.iter().map(|&file| self.index.files[file].path.as_str()).collect();
        let direction = vector::direction(&self.query.text);
        let of_files = if definers > 0 {
            // A defined name says more by its count than by its meaning: the file that is about it has it most.
            let sums: Vec<f64> = scores.iter().map(|chunks| chunks.iter().copied().map(f64::from).sum()).collect();
            let most = sums.iter().copied().fold(f64::MIN, f64::max);
            sums.into_iter().map(|sum| (sum / most).sqrt()).collect()
        } else {
            scaled(outlines.iter().map(|outline| vector::cosine(&direction, &outline.vector)).collect())
        };
        let mut of_paths = vec![0.0; files.len()];
        let mut unexplained = of_paths.clone();
        if gate > 0.0 {
            let cosine = |path: &&str| vector::product(&direction, &vector::direction(&path_words(path)));
            of_paths = scaled(paths.iter().map(cosine).collect());
            trace("compare the paths");
            unexplained = self.unexplained(&content, &paths)?;
            trace("explain the file names");
        }
        let words: HashSet<String> = self.query.words.iter().map(|(word, _)| word.to_lowercase()).collect();
        let asks_for_tests = words.iter().any(|word| is_word_for_tests(word));
        let flag = |is_set| f64::from(u8::from(is_set));
        // Per extension, of which there are few: the names of the languages are in one long list.
        let mut asked: HashMap<String, bool> = HashMap::new();
        let mut asks_for_language = |extension: String| {
            let is_asked = |extension: &String| words.contains(extension) || words.contains(lang::name(extension));
            *asked.entry(extension).or_insert_with_key(is_asked)
        };
        let features = paths.iter().enumerate().map(|(i, path)| {
            let (dens, doc75) = density[i];
            Features {
                bm: f64::from(scores[i].iter().copied().fold(f32::MIN, f32::max)) / 10.0,
                dens,
                shimmer: shimmer[i],
                file_vec: of_files[i],
                def_name: names[i].0,
                lang: flag(asks_for_language(lang::extension(path))),
                is_test: flag(!asks_for_tests && is_test(path)),
                ex_func: flag(outlines[i].definitions().any(|(name, _, is_fn)| is_fn && wanted.contains(&name))),
                extra_frac: gate * unexplained[i],
                depth_frac: gate * depth(path) / (self.totals.depth / self.totals.files + 1.0),
                n_lines: gate * f64::from(outlines[i].lines).ln_1p() / LINES_SCALE,
                path_vec: gate * of_paths[i],
                doc75: gate * doc75,
                quoted: (quoted[i] - QUOTED).max(0.0) / (1.0 - QUOTED),
            }
        });
        let features = features.collect();
        let wanted = wanted.into_iter().map(str::to_owned).collect();
        Ok(Candidates { terms, pool, gate, files, outlines, wanted, scores, features })
    }

    /// Per file, the chunks to score by their text, and how many of them are among the best of all. The others are there
    /// because documentation says in prose what code repeats in names, so code takes its places among the best.
    fn texts(&self, files: &[usize], pool: &[(Place, f32)], scores: &[Vec<f32>]) -> Vec<(Vec<usize>, usize)> {
        let mut texts = vec![(Vec::new(), 0); files.len()];
        for &((file, chunk), _) in pool.iter().take(TEXT_POOL) {
            let (chunks, count) = &mut texts[files.partition_point(|&other| other < file as usize)];
            chunks.push(chunk as usize);
            *count += 1;
        }
        let is_document = |file: usize| self.query.symbol.is_none() && lang::is_document(&self.index.files[file].path);
        for (at, (chunks, _)) in texts.iter_mut().enumerate().filter(|(at, _)| is_document(files[*at])) {
            let sections = (0..).zip(&scores[at]).map(|(chunk, score)| ((0, chunk), *score));
            for ((_, chunk), _) in best(sections.filter(|(_, score)| *score > 0.0), SECTIONS) {
                if !chunks.contains(&(chunk as usize)) {
                    chunks.push(chunk as usize);
                }
            }
        }
        texts
    }

    /// All of it at once for a file: for a part of it, the threads would take as long to start as they save. `uses`:
    /// whether `said` and `quoted` are wanted.
    fn look_into(
        &self,
        files: &[usize],
        texts: &[(Vec<usize>, usize)],
        content: &[String],
        parts: &[Part],
        uses: (bool, bool),
    ) -> io::Result<Looked> {
        let near: Vec<(usize, &(Vec<usize>, usize))> = files.iter().copied().zip(texts).collect();
        let look = |(): &mut (), (file, texts): &(usize, &(Vec<usize>, usize))| {
            Some(self.index.outline(*file).and_then(|outline| {
                let name = self.best_name(content, &outline)?;
                let scores = self.shimmer(*file, texts, &outline, parts, uses)?;
                Ok((outline, name, scores))
            }))
        };
        // A text takes about as long as 4 KB of outline.
        let weight = |(file, (near, _)): &(usize, &(Vec<usize>, usize))| {
            near.len() as u64 * 4096 + u64::from(self.index.files[*file].encoded.outline.len)
        };
        let threads = std::thread::available_parallelism().map_or(1, std::num::NonZero::get);
        let mut looked = Looked::default();
        for found in par_map(threads, &near, weight, || (), look) {
            let (outline, name, (score, said, quoted)) = found?;
            looked.outlines.push(outline);
            looked.names.push(name);
            looked.shimmer.push(score);
            looked.quoted.push(quoted);
            looked.said = looked.said.max(said);
        }
        let best = looked.shimmer.iter().copied().fold(0.0, f64::max);
        if best > 0.0 {
            for score in &mut looked.shimmer {
                *score /= best;
            }
        }
        Ok(looked)
    }

    /// The scores of the chunks of every segment by their text, and of every file by its path.
    fn bm25f(&self, terms: &[(String, f64)]) -> io::Result<(Vec<Vec<f32>>, Vec<f32>)> {
        let mut scores: Vec<Vec<f32>> =
            self.index.segments.iter().map(|segment| vec![0.0; segment.len as usize]).collect();
        let mut in_paths = vec![0.0; self.index.files.len()];
        // As in the reference, the sums are kept in 32 bits and added to in 64.
        let add = |sum: &mut f32, more: f64| *sum = (f64::from(*sum) + more) as f32;
        for (term, rarity) in terms {
            let gains: Vec<f64> =
                (0..=255).map(|weight| rarity * (K1 + 1.0) * unpack(weight) / (unpack(weight) + K1)).collect();
            for ((live, lists), scores) in self.lists(term)?.into_iter().zip(&mut scores) {
                for (&chunk, &weight) in lists.chunks.iter().zip(&lists.weights) {
                    add(&mut scores[chunk as usize], gains[usize::from(weight)]);
                }
                for &(file, weight) in &lists.paths {
                    if let Some((_, _, file)) = live.file(file) {
                        let weight = f64::from(weight);
                        add(&mut in_paths[*file], rarity * PATH_WEIGHT * (PATH_K1 + 1.0) * weight / (weight + PATH_K1));
                    }
                }
            }
        }
        Ok((scores, in_paths))
    }

    /// The best score of the `near` chunks of a file by their text. And the largest share of the query's `parts` that one
    /// of the first `count` says, and that one has in its string literals, as far as `uses` wants them.
    fn shimmer(
        &self,
        file: usize,
        (near, count): &(Vec<usize>, usize),
        outline: &Outline,
        parts: &[Part],
        uses: (bool, bool),
    ) -> io::Result<(f64, f64, f64)> {
        let file = &self.index.files[file];
        let (stem, dirs) = path_names(&file.path);
        let (mut best, mut most_said, mut most_quoted) = (0.0, 0.0, 0.0);
        for (i, chunk) in near.iter().enumerate().filter_map(|(i, chunk)| Some((i, outline.chunks.get(*chunk)?))) {
            let text = text(&self.index.root, file, chunk)?;
            let has = if i < *count { had(parts, &text) } else { 0.0 };
            if uses.0 && has >= SAID {
                most_said = f64::max(most_said, said(parts, &text));
            }
            if uses.1 && has > QUOTED {
                let strings = strings(&text);
                if had(parts, &strings) > QUOTED {
                    most_quoted = f64::max(most_quoted, said(parts, &strings));
                }
            }
            let text = format!("{}\n{text}", outline.header(chunk));
            let score = self.query.shimmer.score(&format!("{} {stem} {stem} {stem} {dirs}", text.trim()));
            best = f64::max(best, score.into());
        }
        Ok((best, most_said, most_quoted))
    }

    /// Per file, how much of the query it has as a whole, for its length: by how dense the terms are, and as BM25 does
    /// it for a document.
    fn density(&self, terms: &[(String, f64)], files: &[usize], in_paths: &[f32]) -> io::Result<Vec<(f64, f64)>> {
        let mean = self.totals.words.max(1.0) / self.totals.files;
        let mut sums: Vec<(f64, f64)> = files.iter().map(|&file| (f64::from(in_paths[file]), 0.0)).collect();
        for (term, rarity) in terms {
            let lists = self.lists(term)?;
            for ((density, document), &file) in sums.iter_mut().zip(files) {
                let file = &self.index.files[file];
                let lists = &lists[file.segment].1;
                let range = file.encoded.first..file.encoded.first + file.encoded.count;
                let sum: f64 = lists.weights[within(&lists.chunks, range)].iter().map(|weight| unpack(*weight)).sum();
                let per_thousand = sum * 1000.0 / f64::from(file.encoded.words.max(1));
                *density += rarity * per_thousand / (per_thousand + DENSITY_K1);
                let length = 1.0 - FILE_LENGTH + FILE_LENGTH * f64::from(file.encoded.words) / mean;
                *document += rarity * sum / length / (sum / length + FILE_K1);
            }
        }
        let ideal = (K1 + 1.0) * terms.iter().map(|(_, rarity)| rarity).sum::<f64>();
        let ideal = if ideal > 0.0 { ideal } else { 1.0 };
        Ok(sums.into_iter().map(|(density, document)| (density / ideal, document / ideal)).collect())
    }

    /// How much of the query the best name of a definition in a file has, and how much of the name the query has. With the
    /// name.
    fn best_name(&self, content: &[String], outline: &Outline) -> io::Result<(f64, String)> {
        let rarity_of = |stem: &str| {
            Ok::<f64, io::Error>(match self.definers(stem)? {
                0 if self.is_known(stem)? => (2.0 * self.totals.files + 2.0).ln(),
                definers => rarity(self.totals.files, definers as f64),
            })
        };
        let mut asked: Vec<(&str, f64)> = Vec::new();
        for stem in content {
            asked.push((stem, rarity_of(stem)?));
        }
        let total: f64 = asked.iter().map(|(_, rarity)| rarity).sum();
        // A name that shares a stem has a part that begins with the start of it.
        let starts = asked.iter().map(|(stem, rarity)| (start(stem), rarity));
        let starts: Vec<(u32, u32, &str, f64)> =
            starts.map(|(start, rarity)| (letters(start), first_letters(start), start, *rarity)).collect();
        // The most that a name can share. Its stems take much longer.
        let limit = |name: &str| -> f64 {
            // Outside ASCII a letter can turn into another one in a stem, as the Kelvin sign into `k`.
            if !name.is_ascii() {
                return total;
            }
            let (all, first) = (letters(name), first_letters(name));
            let can_have = |&&(letters, firsts, start, _): &&(u32, u32, &str, f64)| {
                // The letters rule out most names, and are faster to compare.
                all & letters == letters && (first & firsts != 0 || start.is_empty()) && can_begin_part(name, start)
            };
            starts.iter().filter(can_have).map(|(.., rarity)| rarity).sum()
        };
        let names = outline.definitions().map(|(name, ..)| (limit(name), name));
        let mut names: Vec<(f64, &str)> = names.filter(|(limit, _)| *limit > 0.0).collect();
        // Of two names that are as good, the one that is defined first stays the best: the sort keeps their order.
        names.sort_by(|a, b| b.0.total_cmp(&a.0));
        let mut best = (0.0, "");
        for (limit, name) in names {
            // A name has at least what it shares, so most of them cannot be better.
            if limit / total <= best.0 {
                break;
            }
            let mut stems = stems(name);
            stems.sort_unstable();
            stems.dedup();
            let shared = asked.iter().filter(|(stem, _)| stems.iter().any(|other| other == stem));
            let shared: f64 = shared.map(|(_, rarity)| rarity).sum();
            if shared / total <= best.0 {
                continue;
            }
            let mut own = 0.0;
            for stem in &stems {
                let rarity = rarity_of(stem)?;
                own += if rarity > 0.0 { rarity } else { UNDEFINED };
            }
            let share = shared / total * shared / own;
            if share > best.0 {
                best = (share, name);
            }
        }
        Ok((best.0, best.1.to_owned()))
    }

    /// Per file: which share of its name the query does not explain, a rare stem counting more. `web socket` explains
    /// `websocket`.
    fn unexplained(&self, content: &[String], paths: &[&str]) -> io::Result<Vec<f64>> {
        let said: Vec<&str> = self.query.words.iter().flat_map(|(_, stems)| stems).map(String::as_str).collect();
        let joined = (2..=3).flat_map(|count| said.windows(count).map(<[&str]>::concat));
        let explained: HashSet<String> = joined.chain(content.iter().cloned()).collect();
        let mut rarities: HashMap<String, f64> = HashMap::new();
        let mut shares = Vec::new();
        for path in paths {
            let mut stems = file_name_stems(path);
            let is_explained = explained.contains(&stems.concat());
            stems.sort_unstable();
            stems.dedup();
            let (mut all, mut extra) = (0.0, 0.0);
            for stem in stems {
                let rarity = if let Some(rarity) = rarities.get(&stem) {
                    *rarity
                } else {
                    rarity(self.totals.files, self.definers(&file_name_term(&stem))? as f64)
                };
                all += rarity;
                extra += if is_explained || explained.contains(&stem) { 0.0 } else { rarity };
                rarities.insert(stem, rarity);
            }
            shares.push(if all > 0.0 { extra / all } else { 0.0 });
        }
        Ok(shares)
    }

    /// Name and line of the definitions in a file that the query asks for, the best first.
    fn asked<'b>(&self, wanted: &[&str], outline: &'b Outline) -> Vec<(&'b str, u32)> {
        let definitions = outline.definitions().filter(|(name, ..)| wanted.contains(name));
        let mut asked: Vec<(&str, u32)> = definitions.map(|(name, line, _)| (name, line)).collect();
        let defines = |member: &&String| outline.definitions().any(|(name, ..)| name == member.as_str());
        if let Some(member) = self.query.members.iter().find(defines) {
            // Not the type itself, and what comes after its start before what comes before.
            let start = asked.iter().find(|(name, _)| name != member).map_or(0, |(_, line)| *line);
            let members = outline.definitions().filter(|(name, ..)| name == member);
            asked = members.map(|(name, line, _)| (name, line)).collect();
            asked.sort_by_key(|(_, line)| *line < start);
        }
        asked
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

/// The set of letters in a word. Both cases of a letter are the same.
fn letters(word: &str) -> u32 {
    word.bytes().fold(0, |letters, byte| letters | 1 << (byte & 31))
}

/// The letters that one of the `parts` of a name can begin with.
fn first_letters(name: &str) -> u32 {
    let name = name.as_bytes();
    let first = name.first().map_or(0, |byte| 1 << (byte & 31));
    name.array_windows().fold(first, |letters, &[a, b]| letters | u32::from(!is_inside(a, b)) << (b & 31))
}

/// Whether no part of a name begins between these two bytes.
fn is_inside(a: u8, b: u8) -> bool {
    a.is_ascii_lowercase() & b.is_ascii_lowercase() | a.is_ascii_digit() & b.is_ascii_digit()
}

/// Whether one of the `parts` of a name can begin with `start`, which has no capitals.
fn can_begin_part(name: &str, start: &str) -> bool {
    let (name, start) = (name.as_bytes(), start.as_bytes());
    let begins = |at: usize| {
        let mut pairs = name[at..].iter().zip(start);
        name.len() - at >= start.len() && pairs.all(|(a, b)| a.to_ascii_lowercase() == *b)
    };
    (0..name.len()).any(|at| begins(at) && (at == 0 || !is_inside(name[at - 1], name[at])))
}

/// How much a term says that `count` of `all` have.
fn rarity(all: f64, count: f64) -> f64 {
    if count > 0.0 { (1.0 + (all - count + 0.5) / (count + 0.5)).ln() } else { 0.0 }
}

/// The share of the parts of a query, by their weight, that a text has at all. `said` is not more, and takes much longer.
fn had(query: &[Part], text: &str) -> f64 {
    let lower = text.to_lowercase();
    share(query, query.iter().map(|part| part.finder.find(lower.as_bytes()).is_some()))
}

/// The share of the parts of a query, by their weight, that a text has next to the same neighbour.
fn said(query: &[Part], text: &str) -> f64 {
    let text: Vec<String> = words(text).flat_map(|(_, word)| parts(word)).collect();
    let is_said = |pair: &[Part]| text.windows(2).any(|there| there[0] == pair[0].text && there[1] == pair[1].text);
    let pairs: Vec<bool> = query.windows(2).map(is_said).collect();
    share(query, (0..query.len()).map(|i| (i > 0 && pairs[i - 1]) || pairs.get(i).is_some_and(|said| *said)))
}

/// The weight of the parts that count, as a share of all.
fn share(query: &[Part], counts: impl Iterator<Item = bool>) -> f64 {
    let total: f64 = query.iter().map(|part| part.weight).sum();
    let sum: f64 = query.iter().zip(counts).filter(|(_, counts)| *counts).map(|(part, _)| part.weight).sum();
    if total > 0.0 { sum / total } else { 0.0 }
}

/// What a text has between quotes. A string ends with its line, so an apostrophe spoils no more than that.
fn strings(text: &str) -> String {
    let mut strings = String::new();
    for mut line in text.lines() {
        while let Some(open) = memchr3(b'"', b'\'', b'`', line.as_bytes()) {
            let quote = line.as_bytes()[open];
            line = &line[open + 1..];
            loop {
                let end = memchr2(quote, b'\\', line.as_bytes()).unwrap_or(line.len());
                strings.extend([&line[..end], " "]);
                let is_escape = line.as_bytes().get(end) == Some(&b'\\');
                let mut rest = line.get(end + 1..).unwrap_or_default().chars();
                // An escaped quote does not end it.
                strings.extend(is_escape.then(|| rest.next()).flatten());
                line = rest.as_str();
                if !is_escape {
                    break;
                }
            }
        }
        strings.push(' ');
    }
    strings
}

/// Moves the lowest to 0 and the highest to 1.
fn scaled(values: Vec<f64>) -> Vec<f64> {
    let (low, high) = values.iter().fold((f64::MAX, f64::MIN), |(low, high), x| (low.min(*x), high.max(*x)));
    values.into_iter().map(|x| (x - low) / (high - low).max(1e-6)).collect()
}

/// The number of directories in a path.
fn depth(path: &str) -> f64 {
    path.bytes().map(|byte| u32::from(byte == b'/')).sum::<u32>().into()
}

/// The last directory and the name of a file, in single words.
fn path_words(path: &str) -> String {
    let directory = path.rsplit('/').nth(1).unwrap_or_default();
    let found = words(directory).chain(words(path_names(path).0));
    found.flat_map(|(_, word)| parts(word)).collect::<Vec<_>>().join(" ")
}

/// Whether a query with this word in lower case asks for tests.
fn is_word_for_tests(word: &str) -> bool {
    matches!(word.strip_suffix('s').unwrap_or(word), "test" | "testing" | "spec" | "fixture" | "mock")
}

/// Whether the path is that of a test.
fn is_test(path: &str) -> bool {
    let lower = path.to_lowercase();
    let is_word = |part: &str| matches!(part, "test" | "tests" | "testing" | "spec" | "specs");
    let (stem, extension) = path.rsplit_once('.').unwrap_or((path, ""));
    let before = ["Test", "Tests", "Spec", "Specs", "TestCase"].iter().find_map(|end| stem.strip_suffix(end));
    let is_class = before.is_some_and(|name| name.ends_with(|c: char| c.is_ascii_lowercase() || c.is_ascii_digit()))
        && !extension.is_empty()
        && extension.chars().all(|c| c.is_alphanumeric() || c == '_');
    lower.split(['/', '_', '.', '-']).any(is_word) || is_class
}

/// The `count` best of `scored`, which comes in the order that decides ties, best first.
fn best(scored: impl Iterator<Item = (Place, f32)>, count: usize) -> Vec<(Place, f32)> {
    let order = |a: &(Place, f32), b: &(Place, f32)| b.1.total_cmp(&a.1).then(a.0.cmp(&b.0));
    let mut kept: Vec<(Place, f32)> = Vec::new();
    let mut floor = f32::NEG_INFINITY;
    scored.for_each(|hit| {
        if hit.1 > floor {
            kept.push(hit);
            // Cutting now and then keeps the list short and raises the floor, which stops almost everything.
            if kept.len() == 8 * count {
                kept.select_nth_unstable_by(count - 1, order);
                kept.truncate(count);
                floor = kept[count - 1].1;
            }
        }
    });
    kept.sort_unstable_by(order);
    kept.truncate(count);
    kept
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn symbols_are_told_from_words() {
        for symbol in ["Session", "get_user", "getUser", "HTTP", "_x", "foo_", "A::B", "a.b", "a->b.c", "A\\B"] {
            assert!(is_symbol(symbol), "{symbol}");
        }
        for words in ["session", "foo2", "a:::b", "a.", "2fa", "a-b", "how x", "é_x", "a.b()"] {
            assert!(!is_symbol(words), "{words}");
        }
        assert_eq!(
            Query::new("does StateManager use getUser or _x, my_foo, HTTP").wanted(),
            ["StateManager", "getUser", "_x", "my_foo"]
        );
        assert_eq!(Query::new("auth::Session").wanted(), ["Session"]);
        for (query, members) in [
            ("auth::Session", &["Session"][..]),
            ("UserStore get: what if", &["get"]),
            ("why UserStore.get and UserStore::set, UserStore", &["get", "set"]),
            ("store get", &[]),
        ] {
            assert_eq!(Query::new(query).members, members, "{query}");
        }
        for query in ["Layer", "Layer record", "class Layer", "Struct Layer type"] {
            assert_eq!(Query::new(query).symbol.as_deref(), Some("Layer"), "{query}");
        }
        for query in ["layer class", "Layer service", "Layer Stack class", "class"] {
            assert_eq!(Query::new(query).symbol, None, "{query}");
        }
    }

    #[test]
    fn a_part_of_a_name_begins_where_the_words_are_cut() {
        let names =
            ["getHTTPResponse2", "retry_delay", "HTTPServer", "utf8Decode", "x2y", "MAX_SIZE", "__init__", "a1b22"];
        for name in names {
            for part in parts(name) {
                for len in 1..=part.len() {
                    let start = &part[..len];
                    assert!(can_begin_part(name, start), "{name} {start}");
                    assert!(first_letters(name) & first_letters(start) != 0, "{name} {start}");
                }
            }
        }
        for (name, start) in [("connection", "on"), ("retryDelay", "etry"), ("build2013", "13"), ("retry", "retries")] {
            assert!(!can_begin_part(name, start), "{name} {start}");
        }
    }

    #[test]
    fn a_part_is_said_next_to_a_neighbour_of_the_query() {
        let query = [("a", 1.0), ("b", 2.0), ("c", 3.0), ("d", 4.0)].map(|(text, weight)| Part::new(text, weight));
        assert_eq!(said(&query, "x cD, a (c) b"), 0.7);
        assert_eq!(said(&query, "a-b_cD"), 1.0);
        assert_eq!(said(&query[..1], "a"), 0.0);
    }

    #[test]
    fn strings_are_told_from_code() {
        let text = "fail(\"no \\\"user\\\"\" + 'given', `to`); // don't\nx = \"a\\nb\"";
        assert_eq!(
            strings(text).split_whitespace().collect::<Vec<_>>(),
            ["no", "\"user", "\"", "given", "to", "t", "a", "nb"]
        );
        let query =
            [("no", 1.0), ("user", 3.0), ("given", 1.0), ("fail", 5.0)].map(|(text, weight)| Part::new(text, weight));
        assert_eq!(said(&query, &strings(text)), 0.5);
    }

    #[test]
    fn a_file_is_called_by_its_name_or_its_directory() {
        for (path, stems, words) in [
            ("src/axum/extract/mod.rs", &["extract"][..], "extract mod"),
            ("a/httpClient/retry_delay.ts", &["retri", "delay"], "http client retry delay"),
            ("a/.pnpmfile", &["pnpmfile"], "a pnpmfile"),
            ("index.js", &["index"], "index"),
        ] {
            assert_eq!(
                (file_name_stems(path), path_words(path).as_str()),
                (stems.iter().map(ToString::to_string).collect(), words)
            );
        }
    }

    #[test]
    fn tests_are_known_by_their_path() {
        for path in ["test_a.py", "a/FooTests.java", "x/foo.test.tsx", "FooTestCase.php", "tests/a.rs", "a-spec/b.c"] {
            assert!(is_test(path), "{path}");
        }
        for path in ["src/latest/a.py", "contest.py", "a/Attest.java.txt", "respect.rs"] {
            assert!(!is_test(path), "{path}");
        }
    }
}
