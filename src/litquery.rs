//! Turns a regex into a literal prefilter for the on-disk index.
//!

//! The method is the query construction from Russ Cox, "Regular Expression Matching with a Trigram Index", with
//! literals of any length instead of trigrams.

use std::collections::BTreeSet;

use regex_syntax::hir::{Class, Hir, HirKind, Repetition};

/// A set or a cross product with more strings is split, and its parts go to the query on their own.
const MAX_SET: usize = 64;
/// Longer strings are split too: more bytes hardly make a literal rarer, and the cross products copy them.
const MAX_LEN: usize = 128;
/// A larger class, counted after folding, is "any character": each member costs lookups and narrows the result little.
/// It holds `[0-9a-f]`.
const MAX_CLASS: usize = 16;

/// A necessary condition for a regex match, over the folded content of a file.
#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub enum LitQuery {
    /// No constraint: every file is a candidate.
    All,
    And(Vec<LitQuery>),
    /// With no members, for a regex that cannot match: no file is a candidate.
    Or(Vec<LitQuery>),
    /// The folded file content contains this byte string. Always at least `min_len` bytes.
    Lit(Vec<u8>),
    /// The file, before folding, has a byte outside of ASCII.
    NonAscii,
}

/// Appends `input` to `out`, folded the way the index does. Shared by the indexer and the query side.
///
/// ASCII goes to lower case. U+212A KELVIN SIGN and U+017F LONG S go to `k` and `s`: case-insensitive `k` and `s` match
/// them, so this keeps a case-insensitive ASCII literal one literal.
pub fn fold(input: &[u8], out: &mut Vec<u8>) {
    // The first bytes of the two signs. Nearly every file has neither, and then this is a copy at the speed of memory.
    if memchr::memchr2(0xE2, 0xC5, input).is_none() {
        let start = out.len();
        out.extend_from_slice(input);
        out[start..].make_ascii_lowercase();
        return;
    }
    out.reserve(input.len());
    let mut rest = input;
    loop {
        let (byte, tail) = match rest {
            [0xE2, 0x84, 0xAA, tail @ ..] => (b'k', tail),
            [0xC5, 0xBF, tail @ ..] => (b's', tail),
            [byte, tail @ ..] => (byte.to_ascii_lowercase(), tail),
            [] => return,
        };
        out.push(byte);
        rest = tail;
    }
}

/// Contract: if `hir` matches anywhere in `haystack`, then `haystack` satisfies the returned query.
pub fn from_hir(hir: &Hir, min_len: usize) -> LitQuery {
    let min_len = min_len.max(1);
    Info::new(hir, min_len).into_query(min_len)
}

impl LitQuery {
    /// Whether every file meets it: then an index has nothing to narrow.
    pub fn is_all(&self) -> bool {
        match self {
            Self::All => true,
            Self::And(parts) => parts.iter().all(Self::is_all),
            Self::Or(parts) => parts.iter().any(Self::is_all),
            Self::Lit(_) | Self::NonAscii => false,
        }
    }

    /// Folded strings of which every match has one. `None` when it has no such strings.
    pub fn needles(&self) -> Option<Vec<&[u8]>> {
        match self {
            Self::All | Self::NonAscii => None,
            Self::Lit(lit) => Some(vec![lit]),
            Self::And(parts) => parts.iter().filter_map(Self::needles).min_by_key(Vec::len),
            Self::Or(parts) => parts.iter().map(Self::needles).collect::<Option<Vec<_>>>().map(|all| all.concat()),
        }
    }

    /// The reference semantics; the index answers the same question from postings, and `NonAscii` too, which folding can
    /// hide.
    pub fn matches(&self, folded: &[u8]) -> bool {
        match self {
            Self::All | Self::NonAscii => true,
            Self::And(parts) => parts.iter().all(|q| q.matches(folded)),
            Self::Or(parts) => parts.iter().any(|q| q.matches(folded)),
            Self::Lit(lit) => contains(folded, lit),
        }
    }

    pub fn and(parts: Vec<Self>) -> Self {
        let mut flat = Vec::new();
        for part in parts {
            match part {
                Self::All => {}
                Self::And(inner) => flat.extend(inner),
                other => flat.push(other),
            }
        }
        drop_redundant(&mut flat, |part, other| other.implies(part));
        match flat.len() {
            0 => Self::All,
            1 => flat.remove(0),
            _ => Self::And(flat),
        }
    }

    pub fn or(parts: Vec<Self>) -> Self {
        let mut flat = Vec::new();
        for part in parts {
            match part {
                Self::All => return Self::All,
                Self::Or(inner) => flat.extend(inner),
                other => flat.push(other),
            }
        }
        drop_redundant(&mut flat, Self::implies);
        if flat.len() == 1 { flat.remove(0) } else { Self::Or(flat) }
    }

    /// May return false for a true implication, never the reverse.
    fn implies(&self, other: &Self) -> bool {
        match (self, other) {
            (_, Self::All) | (Self::NonAscii, Self::NonAscii) => true,
            (Self::Or(xs), _) => xs.len() <= MAX_SET && xs.iter().all(|x| x.implies(other)),
            (_, Self::And(ys)) => ys.iter().all(|y| self.implies(y)),
            (Self::And(xs), _) => xs.iter().any(|x| x.implies(other)),
            (_, Self::Or(ys)) => ys.iter().any(|y| self.implies(y)),
            (Self::Lit(x), Self::Lit(y)) => contains(x, y),
            (Self::Lit(x), Self::NonAscii) => !x.is_ascii(),
            (Self::All | Self::NonAscii, _) => false,
        }
    }
}

fn drop_redundant(parts: &mut Vec<LitQuery>, redundant: impl Fn(&LitQuery, &LitQuery) -> bool) {
    parts.sort_unstable();
    parts.dedup();
    // Quadratic, and a long word list is right without it.
    if parts.len() > MAX_SET {
        return;
    }
    let mut i = 0;
    while i < parts.len() {
        if (0..parts.len()).any(|j| j != i && redundant(&parts[i], &parts[j])) {
            parts.remove(i);
        } else {
            i += 1;
        }
    }
}

fn contains(haystack: &[u8], needle: &[u8]) -> bool {
    memchr::memmem::find(haystack, needle).is_some()
}

type Set = BTreeSet<Vec<u8>>;

/// What is known about every match `m` of a node. An empty string in a set means "no information".
struct Info {
    /// `fold(m)` is in `prefix`, and `prefix == suffix`.
    exact: bool,
    /// `m` starts with some `a` such that `fold(a)` is in this set.
    prefix: Set,
    /// `m` ends with some `a` such that `fold(a)` is in this set.
    suffix: Set,
    /// Conditions that the sets no longer carry, joined by "and". Empty while `exact`.
    query: Vec<LitQuery>,
}

impl Info {
    fn new(hir: &Hir, min_len: usize) -> Self {
        match hir.kind() {
            HirKind::Empty | HirKind::Look(_) => Self::exact(empty_string()),
            HirKind::Literal(lit) => {
                let mut folded = Vec::new();
                fold(&lit.0, &mut folded);
                let chunks = folded.chunks(MAX_LEN).map(|chunk| Self::exact(Set::from([chunk.to_vec()])));
                Self::concat(chunks, min_len)
            }
            HirKind::Class(class) => class_members(class).map_or_else(
                || Self {
                    query: if is_ascii_free(class) { vec![LitQuery::NonAscii] } else { Vec::new() },
                    ..Self::any()
                },
                Self::exact,
            ),
            HirKind::Capture(capture) => Self::new(&capture.sub, min_len),
            HirKind::Concat(subs) => Self::concat(subs.iter().map(|sub| Self::new(sub, min_len)), min_len),
            HirKind::Alternation(subs) => {
                Self::alternation(subs.iter().map(|sub| Self::new(sub, min_len)).collect(), min_len)
            }
            HirKind::Repetition(repetition) => Self::repetition(repetition, min_len),
        }
    }

    fn exact(set: Set) -> Self {
        Self { exact: true, prefix: set.clone(), suffix: set, query: Vec::new() }
    }

    fn any() -> Self {
        Self { exact: false, ..Self::exact(empty_string()) }
    }

    fn concat(parts: impl Iterator<Item = Self>, min_len: usize) -> Self {
        parts.fold(Self::exact(empty_string()), |x, y| x.then(y, min_len))
    }

    fn then(mut self, next: Self, min_len: usize) -> Self {
        self.query.extend(next.query);
        // `suffix` and `prefix` hold the whole strings of an exact side, so this one product serves every case.
        if let Some(joined) = cross(&self.suffix, &next.prefix) {
            match (self.exact, next.exact) {
                (true, true) => return Self::exact(joined),
                (true, false) => (self.prefix, self.suffix) = (joined, next.suffix),
                (false, true) => self.suffix = joined,
                (false, false) => {
                    self.query.push(any_of(&joined, min_len));
                    self.suffix = next.suffix;
                }
            }
        } else {
            // An exact side stays whole in `prefix` or `suffix`; the inner set of any other side would be lost.
            if !self.exact {
                self.query.push(any_of(&self.suffix, min_len));
            }
            if !next.exact {
                self.query.push(any_of(&next.prefix, min_len));
            }
            self.suffix = next.suffix;
        }
        self.exact = false;
        self
    }

    fn alternation(branches: Vec<Self>, min_len: usize) -> Self {
        let prefix = union(branches.iter().map(|b| &b.prefix));
        let suffix = union(branches.iter().map(|b| &b.suffix));
        if let Some(set) = &prefix
            && branches.iter().all(|b| b.exact)
        {
            return Self::exact(set.clone());
        }
        Self {
            exact: false,
            prefix: prefix.unwrap_or_else(empty_string),
            suffix: suffix.unwrap_or_else(empty_string),
            query: vec![LitQuery::or(branches.into_iter().map(|b| b.into_query(min_len)).collect())],
        }
    }

    fn repetition(repetition: &Repetition, min_len: usize) -> Self {
        let once = || Self::new(&repetition.sub, min_len);
        match (repetition.min, repetition.max) {
            (0, Some(0)) => Self::exact(empty_string()),
            (0, Some(1)) => Self::alternation(vec![Self::exact(empty_string()), once()], min_len),
            (0, _) => Self::any(),
            (min, max) => {
                let mut info = once();
                let unit = info.prefix.clone();
                let mut copies = 1;
                // Copies after the sets are full add nothing. The limit on `copies` is for a set that does not grow.
                while info.exact && copies < min && (copies as usize) < MAX_LEN {
                    info = info.then(Self::exact(unit.clone()), min_len);
                    copies += 1;
                }
                // A match of more copies still starts and ends with `copies` of them.
                info.exact &= max == Some(copies);
                info
            }
        }
    }

    fn into_query(mut self, min_len: usize) -> LitQuery {
        self.query.push(any_of(&self.prefix, min_len));
        self.query.push(any_of(&self.suffix, min_len));
        LitQuery::and(self.query)
    }
}

fn empty_string() -> Set {
    Set::from([Vec::new()])
}

/// The folded members of a class, or `None` when there are too many.
fn class_members(class: &Class) -> Option<Set> {
    let mut set = Set::new();
    let mut add = |bytes: &[u8]| {
        let mut folded = Vec::new();
        fold(bytes, &mut folded);
        set.insert(folded);
        (set.len() <= MAX_CLASS).then_some(())
    };
    match class {
        Class::Unicode(class) => class
            .iter()
            .flat_map(|r| r.start()..=r.end())
            .try_for_each(|c| add(c.encode_utf8(&mut [0; 4]).as_bytes()))?,
        Class::Bytes(class) => class.iter().flat_map(|r| r.start()..=r.end()).try_for_each(|b| add(&[b]))?,
    }
    Some(set)
}

fn is_ascii_free(class: &Class) -> bool {
    match class {
        Class::Unicode(class) => class.iter().all(|range| !range.start().is_ascii()),
        Class::Bytes(class) => class.iter().all(|range| !range.start().is_ascii()),
    }
}

/// Every string of `left` followed by every string of `right`, or `None` over the caps.
fn cross(left: &Set, right: &Set) -> Option<Set> {
    let longest = |set: &Set| set.iter().map(Vec::len).max().unwrap_or(0);
    if left.len() * right.len() > MAX_SET || longest(left) + longest(right) > MAX_LEN {
        return None;
    }
    let mut out = Set::new();
    for l in left {
        for r in right {
            // Folded again: `(?-u)\xE2\x84` then `(?-u)\xAA` is a whole KELVIN SIGN only now.
            let mut joined = Vec::new();
            fold(&[l.as_slice(), r].concat(), &mut joined);
            out.insert(joined);
        }
    }
    Some(out)
}

fn union<'a>(sets: impl Iterator<Item = &'a Set>) -> Option<Set> {
    let out: Set = sets.flatten().cloned().collect();
    (out.len() <= MAX_SET).then_some(out)
}

/// The file contains one of these strings. One ASCII string that is too short for a literal makes that no condition.
fn any_of(set: &Set, min_len: usize) -> LitQuery {
    let condition = |text: &Vec<u8>| match trim_partial(text) {
        lit if lit.len() >= min_len => LitQuery::Lit(lit.to_vec()),
        _ if text.is_ascii() => LitQuery::All,
        _ => LitQuery::NonAscii,
    };
    LitQuery::or(set.iter().map(condition).collect())
}

/// Cuts edge bytes that may be a part of U+212A or U+017F in the file. `(?-u)\xE2` matches inside a KELVIN SIGN, and
/// the folded file has only `k` there.
fn trim_partial(lit: &[u8]) -> &[u8] {
    if lit == [0x84] {
        return &[];
    }
    let heads: [&[u8]; 3] = [&[0x84, 0xAA], &[0xAA], &[0xBF]];
    let lit = heads.iter().find_map(|head| lit.strip_prefix(*head)).unwrap_or(lit);
    let tails: [&[u8]; 3] = [&[0xE2, 0x84], &[0xE2], &[0xC5]];
    tails.iter().find_map(|tail| lit.strip_suffix(*tail)).unwrap_or(lit)
}

#[cfg(test)]
mod tests;
