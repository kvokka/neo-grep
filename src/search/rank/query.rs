use std::collections::{HashMap, HashSet};
use std::io;

use memchr::{memchr2, memchr3};
use num_traits::ToPrimitive;

use super::{Corrections, Live, Part, Query, Search, within};
use crate::search::recipe::{COMMON, GATE, GUESSED, WEAK};
use crate::search::segment::{Lists, Segment};
use crate::search::shimmer;
use crate::search::words::{edits, exact_term, is_stopword, parts, stems, terms, words};

/// What ends every part of a qualified name but the last.
const SEPARATORS: [char; 4] = ['.', ':', '>', '\\'];
/// Words that say what kind of definition a symbol is.
const KINDS: &str = "class interface struct enum record trait type function method func def fn object module";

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
        let mut query = Self {
            joints,
            words,
            parts,
            symbol,
            members: Vec::new(),
            shimmer,
            guessed: Vec::new(),
            meaning: text.clone(),
            text,
        };
        query.members = query.members_of().into_iter().map(str::to_owned).collect();
        query
    }

    /// With names that the answer probably has. They find it and rank it, but only the query itself says what is asked for.
    /// A query with a name of its own needs no guesses, which would only draw it away.
    pub fn with_names(mut self, names: &str) -> Self {
        if self.symbol.is_none() && self.wanted().is_empty() {
            let names = Self::new(names);
            self.shimmer.add(&names.shimmer, GUESSED);
            // Not their exact forms and joints, which weigh next to nothing here and take as long to read.
            for term in names.content().flat_map(|(_, stems)| terms(stems.clone())) {
                *count_of(&mut self.guessed, term) += 1.0;
            }
            self.meaning = format!("{} {}", self.text, names.text);
        }
        self
    }

    /// The words that say what the query is about.
    fn content(&self) -> impl Iterator<Item = &(String, Vec<String>)> {
        self.words.iter().filter(|(word, _)| !is_stopword(word))
    }

    /// The different stems of these words, corrected.
    pub(super) fn content_stems(&self, corrections: &Corrections) -> Vec<String> {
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
        for (term, _) in self.terms(&Corrections::new()) {
            let _ = segment.lists(&term);
        }
        for (term, _) in &self.guessed {
            if segment.count(term).is_ok_and(|count| !is_common(segment.len.into(), count.to_f64().unwrap())) {
                let _ = segment.lists(term);
            }
        }
    }

    /// Names that somebody who writes them like this wants to see defined.
    pub(super) fn wanted(&self) -> Vec<&str> {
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
pub(super) fn is_symbol(query: &str) -> bool {
    let plain = query.replace("::", ".").replace("->", ".").replace('\\', ".");
    let identifier = |part: &str| {
        part.starts_with(|c: char| c.is_ascii_alphabetic() || c == '_')
            && part.chars().all(|c| c.is_ascii_alphanumeric() || c == '_')
    };
    plain.split('.').all(identifier) && plain.contains(|c: char| c == '.' || c == '_' || c.is_ascii_uppercase())
}

impl Search<'_> {
    /// What every segment has for the term.
    pub(super) fn lists(&self, term: &str) -> io::Result<Vec<(&Live, std::sync::Arc<Lists>)>> {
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
    pub(super) fn definers(&self, term: &str) -> io::Result<usize> {
        let mut definers = 0;
        for segment in &self.index.segments {
            definers += segment.definers(term)?;
        }
        Ok(definers - self.index.gone.get(term).copied().unwrap_or_default().min(definers))
    }

    pub(super) fn is_known(&self, term: &str) -> io::Result<bool> {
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
        Ok(best.map(|(edits, _, term)| (term, 1.0 - edits.to_f64().unwrap() / len.to_f64().unwrap())))
    }

    pub(super) fn corrections(&self) -> io::Result<Corrections> {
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
        Ok(rarity(self.totals.chunks, (in_text + in_path).to_f64().unwrap()))
    }

    /// The terms of the query and their weights: the root of the count, times how rare the term is. A guessed term counts
    /// less, and without a correction: an unknown word is a wrong guess, not a typo.
    pub(super) fn terms(&self, corrections: &Corrections) -> io::Result<Vec<(String, f64)>> {
        let mut counts = self.query.terms(corrections);
        for (term, count) in &mut counts {
            *count = count.sqrt() * self.rarity(term)?;
        }
        for (term, count) in &self.query.guessed {
            if is_common(self.totals.chunks, self.count_in_text(term)?) {
                continue;
            }
            *count_of(&mut counts, term.clone()) += f64::from(GUESSED) * count.sqrt() * self.rarity(term)?;
        }
        Ok(counts)
    }

    /// The less the query says, the more it matters which file is the main one.
    pub(super) fn gate(&self, content: &[String]) -> io::Result<f64> {
        let said: f64 = content.iter().map(|stem| self.rarity(stem)).sum::<io::Result<f64>>()?;
        let (open, shut) = GATE;
        Ok(((shut - said) / (shut - open)).clamp(0.0, 1.0))
    }

    pub(super) fn parts(&self) -> io::Result<Vec<Part<'_>>> {
        let stems =
            self.query.words.iter().flat_map(|(word, stems)| stems.iter().map(|stem| (is_stopword(word), stem)));
        let rarity =
            |(is_stop, stem): (bool, &String)| if is_stop { self.rarity_in_text(stem) } else { self.rarity(stem) };
        self.query.parts.iter().zip(stems).map(|(part, stem)| Ok(Part::new(part, rarity(stem)?))).collect()
    }

    /// `rarity`, but for a stopword: it is in few paths, and has the longest lists of all. The number of its chunks is in
    /// the dictionary.
    fn rarity_in_text(&self, term: &str) -> io::Result<f64> {
        Ok(rarity(self.totals.chunks, self.count_in_text(term)?))
    }

    fn count_in_text(&self, term: &str) -> io::Result<f64> {
        let mut chunks = 0;
        for (live, segment) in self.totals.live.iter().zip(&self.index.segments) {
            // Some chunks can be of files that have changed.
            chunks +=
                if live.gaps.is_empty() { segment.count(term)? } else { live.count(&segment.lists(term)?.chunks) };
        }
        Ok(chunks.to_f64().unwrap())
    }
}
/// The set of letters in a word. Both cases of a letter are the same.
pub(super) fn letters(word: &str) -> u32 {
    word.bytes().fold(0, |letters, byte| letters | 1 << (byte & 31))
}

/// The letters that one of the `parts` of a name can begin with.
pub(super) fn first_letters(name: &str) -> u32 {
    let name = name.as_bytes();
    let first = name.first().map_or(0, |byte| 1 << (byte & 31));
    name.array_windows().fold(first, |letters, &[a, b]| letters | u32::from(!is_inside(a, b)) << (b & 31))
}

/// Whether no part of a name begins between these two bytes.
fn is_inside(a: u8, b: u8) -> bool {
    a.is_ascii_lowercase() & b.is_ascii_lowercase() | a.is_ascii_digit() & b.is_ascii_digit()
}

/// Whether one of the `parts` of a name can begin with `start`, which has no capitals.
pub(super) fn can_begin_part(name: &str, start: &str) -> bool {
    let (name, start) = (name.as_bytes(), start.as_bytes());
    let begins = |at: usize| {
        let mut pairs = name[at..].iter().zip(start);
        name.len() - at >= start.len() && pairs.all(|(a, b)| a.to_ascii_lowercase() == *b)
    };
    (0..name.len()).any(|at| begins(at) && (at == 0 || !is_inside(name[at - 1], name[at])))
}

/// Whether a guessed term that `count` of `all` chunks have is left out.
fn is_common(all: f64, count: f64) -> bool {
    count > COMMON.0 && count > all * COMMON.1
}

/// How much a term says that `count` of `all` have.
pub(super) fn rarity(all: f64, count: f64) -> f64 {
    if count > 0.0 { (1.0 + (all - count + 0.5) / (count + 0.5)).ln() } else { 0.0 }
}

/// The share of the parts of a query, by their weight, that a text has at all. `said` is not more, and takes much longer.
pub(super) fn had(query: &[Part], text: &str) -> f64 {
    let lower = text.to_lowercase();
    share(query, query.iter().map(|part| part.finder.find(lower.as_bytes()).is_some()))
}

/// The share of the parts of a query, by their weight, that a text has next to the same neighbour.
pub(super) fn said(query: &[Part], text: &str) -> f64 {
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
pub(super) fn strings(text: &str) -> String {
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
