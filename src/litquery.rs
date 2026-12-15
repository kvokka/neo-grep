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
mod tests {
    use super::*;

    fn parse(pattern: &str) -> Hir {
        // The flags of `ng grep`; the patterns set the rest inline.
        regex_syntax::ParserBuilder::new().utf8(false).multi_line(true).build().parse(pattern).expect(pattern)
    }

    fn folded(input: &[u8]) -> Vec<u8> {
        let mut out = Vec::new();
        fold(input, &mut out);
        out
    }

    fn show(query: &LitQuery) -> String {
        let join = |parts: &[LitQuery], sep| format!("({})", parts.iter().map(show).collect::<Vec<_>>().join(sep));
        match query {
            LitQuery::All => "*".into(),
            LitQuery::NonAscii => "NON_ASCII".into(),
            LitQuery::And(parts) => join(parts, " & "),
            LitQuery::Or(parts) => join(parts, " | "),
            LitQuery::Lit(lit) => {
                String::from_utf8(lit.clone()).unwrap_or_else(|err| err.as_bytes().escape_ascii().to_string())
            }
        }
    }

    /// Pattern and its query for `min_len` 3. `*` is `All`.
    const CASES: &[(&str, &str)] = &[
        ("foobar", "foobar"),
        ("FooBar", "foobar"),
        ("(?i)FooBar", "foobar"),
        ("(?i)kiss", "kiss"),
        ("(?i)task_masks", "task_masks"),
        ("\u{212A}i\u{17F}s", "kiss"),
        ("foo.*bar", "(bar & foo)"),
        ("(?s)foo.*bar", "(bar & foo)"),
        (r"\w+Error\(", "error("),
        ("(foo|bar)baz", "(barbaz | foobaz)"),
        ("foo(bar|baz)", "(foobar | foobaz)"),
        ("foo|bar", "(bar | foo)"),
        ("foo|foobar", "foo"),
        ("foo.*|bar.*", "(bar | foo)"),
        ("a?bcd", "bcd"),
        ("[a-c]def", "(adef | bdef | cdef)"),
        ("[Aa]bc", "abc"),
        ("x{2,3}yz", "xxyz"),
        ("(foo){2}", "foofoo"),
        ("(foo){2,}x", "foofoox"),
        ("(ab)+c", "abc"),
        ("(foo)*bar", "bar"),
        (r"\bfoo\b", "foo"),
        ("^import .* from", "( from & import )"),
        (r"^\s*pub fn (new|old)\(", "(pub fn new( | pub fn old()"),
        ("(a(b(c(d))))e", "abcde"),
        ("(?:foo(?:bar|(?:baz|qux)))!", "(foobar! | foobaz! | fooqux!)"),
        ("(foo|)bar", "bar"),
        ("(foo|bar|)", "*"),
        ("x.*foo[0-9]+bar.*y", "(DIGITS_BAR & FOO_DIGITS)"),
        ("[a-z]foo", "foo"),
        (r"foo\dbar", "(bar & foo)"),
        ("foo[0-9][0-9]bar", "(DIGITS_BAR & FOO_DIGITS)"),
        ("привет", "привет"),
        ("(?i)йц", "(ЙЦ | Йц | йЦ | йц)"),
        (r"(?-u)\xFF\xFEabc", r"\xff\xfeabc"),
        (r"(?-u)\xAAabc\xE2\x84", "abc"),
        (r"(?-u)ab\xE2\x84(?:\xAA)", "abk"),
        (r"(?-u)ab\xE2\x84", "NON_ASCII"),
        (r"\p{Cyrillic}+", "NON_ASCII"),
        (r"\p{Han}*x", "*"),
        (r"[^\x00-\x7F] error", "( error & NON_ASCII)"),
        (r"[^\x00-\x7E]", "*"),
        ("[éè]", "NON_ASCII"),
        ("é|ab", "*"),
        ("é.*привет", "привет"),
        ("[a&&b]foo", "()"),
        ("ab", "*"),
        ("a.b", "*"),
        ("foo|ab", "*"),
        (".*", "*"),
        ("", "*"),
        (r"\w{3}", "*"),
    ];

    #[test]
    fn queries() {
        let digits = |before: &str, after: &str| {
            format!("({})", (0..10).map(|d| format!("{before}{d}{after}")).collect::<Vec<_>>().join(" | "))
        };
        for (pattern, expected) in CASES {
            let expected = expected.replace("FOO_DIGITS", &digits("foo", "")).replace("DIGITS_BAR", &digits("", "bar"));
            assert_eq!(show(&from_hir(&parse(pattern), 3)), expected, "{pattern}");
        }
    }

    #[test]
    fn caps() {
        let mut rng = Rng(1);
        let long: String = (0..200).map(|_| rng.pick(&["a", "b", "c", "d"])).collect();
        let parts = format!("({} & {})", &long[MAX_LEN..], &long[..MAX_LEN]); // sorted
        // One literal node, and one node per letter.
        assert_eq!(show(&from_hir(&parse(&long), 3)), parts);
        assert_eq!(show(&from_hir(&parse(&format!("(?i){long}")), 3)), parts);
        assert_eq!(show(&from_hir(&parse("a{4000000000}"), 3)), "a".repeat(MAX_LEN));
        assert_eq!(show(&from_hir(&parse("[a&&b]{4000000000}"), 3)), "()");

        // A word list over the set cap keeps every word.
        let words: Vec<String> = (0..1000).map(|i| format!("{i:03}word")).collect();
        let query = from_hir(&parse(&format!("({}).*end", words.join("|"))), 3);
        assert_eq!(show(&query), format!("(({}) & end)", words.join(" | ")));
    }

    #[test]
    fn min_len() {
        assert_eq!(show(&from_hir(&parse("ab.*cde.*f"), 1)), "(ab & cde & f)");
        assert_eq!(show(&from_hir(&parse("ab.*cde.*f"), 0)), "(ab & cde & f)");
        assert_eq!(show(&from_hir(&parse("ab.*cde.*f"), 2)), "(ab & cde)");
        assert_eq!(show(&from_hir(&parse("ab.*cde.*f"), 4)), "*");
    }

    #[test]
    fn fold_bytes() {
        assert_eq!(folded("AZaz\u{212A}\u{17F}Й".as_bytes()), "azazksЙ".as_bytes());
        assert_eq!(folded(b"\xE2\x84\xE2\x84\xAA\xC5\xC5\xBF\xE2"), b"\xE2\x84k\xC5s\xE2");
    }

    /// Xorshift.
    struct Rng(u64);

    impl Rng {
        fn below(&mut self, n: usize) -> usize {
            self.0 ^= self.0 << 13;
            self.0 ^= self.0 >> 7;
            self.0 ^= self.0 << 17;
            usize::try_from((self.0 >> 16) % n as u64).unwrap()
        }

        fn pick<'a, T: ?Sized>(&mut self, items: &[&'a T]) -> &'a T {
            items[self.below(items.len())]
        }
    }

    fn random_pattern(rng: &mut Rng, depth: usize) -> String {
        const ATOMS: &[&str] = &[
            "foo",
            "Bar",
            "k",
            "K",
            "s",
            "S",
            "ab",
            "task",
            "é",
            "Йод",
            "\u{212A}",
            "\u{17F}",
            "0",
            "_",
            ".",
            r"\w",
            r"\p{Greek}",
            r"[^\x00-\x7F]",
            r"\d",
            r"\s",
            "[a-c]",
            "[^a]",
            "[ks]",
            "[a-z]",
            "[А-В]",
            "(?s:.)",
            "^",
            "$",
            r"\b",
            r"\B",
            "(?i:kis)",
            "(?i:йs)",
            r"(?-u:\xE2)",
            r"(?-u:\xE2\x84)",
            r"(?-u:\x84)",
            r"(?-u:\x84\xAA)",
            r"(?-u:\xAA)",
            r"(?-u:\xC5)",
            r"(?-u:\xBF)",
            r"(?-u:[\xAA-\xBF])",
            r"(?-u:[\x84\xC5])",
            r"(?-u:\xFF)",
        ];
        const REPEATS: &[&str] = &["?", "*", "+", "{2}", "{1,3}", "{2,}", "{0,2}", "{3}?", "+?"];
        if depth == 0 {
            return rng.pick(ATOMS).into();
        }
        let mut sub = || random_pattern(rng, depth - 1);
        let (a, b, c) = (sub(), sub(), sub());
        match rng.below(8) {
            0..=2 => format!("{a}{b}{c}"),
            3 => format!("{a}{b}"),
            4 => format!("(?:{a}|{b})"),
            5 => format!("({a}|{b}|{c})"),
            6 => format!("(?:{a}|)"),
            _ => format!("(?:{a}){}", rng.pick(REPEATS)),
        }
    }

    /// Appends a string that `hir` matches, look-around aside.
    fn sample(hir: &Hir, rng: &mut Rng, out: &mut Vec<u8>) {
        match hir.kind() {
            HirKind::Literal(lit) => out.extend(&lit.0),
            HirKind::Class(Class::Unicode(class)) if !class.ranges().is_empty() => {
                let range = class.ranges()[rng.below(class.ranges().len())];
                // `len` counts the surrogates too, so `nth` may run past the end.
                let c = (range.start()..=range.end()).nth(rng.below(range.len())).unwrap_or(range.start());
                out.extend(c.encode_utf8(&mut [0; 4]).as_bytes());
            }
            HirKind::Class(Class::Bytes(class)) if !class.ranges().is_empty() => {
                let range = class.ranges()[rng.below(class.ranges().len())];
                out.push((range.start()..=range.end()).nth(rng.below(range.len())).unwrap());
            }
            HirKind::Empty | HirKind::Look(_) | HirKind::Class(_) => {}
            HirKind::Repetition(rep) => {
                let max = rep.max.unwrap_or(u32::MAX).min(rep.min + 2);
                for _ in 0..rep.min as usize + rng.below((max - rep.min) as usize + 1) {
                    sample(&rep.sub, rng, out);
                }
            }
            HirKind::Capture(capture) => sample(&capture.sub, rng, out),
            HirKind::Concat(subs) => subs.iter().for_each(|sub| sample(sub, rng, out)),
            HirKind::Alternation(subs) => sample(&subs[rng.below(subs.len())], rng, out),
        }
    }

    /// Random bytes, with the parts of the two folded characters over-represented.
    fn noise(rng: &mut Rng, out: &mut Vec<u8>) {
        const PIECES: &[&[u8]] = &[
            b"\xE2",
            b"\x84",
            b"\xAA",
            b"\xC5",
            b"\xBF",
            b"\xE2\x84",
            b"\xE2\x84\xAA",
            b"\xC5\xBF",
            b"k",
            b"S",
            b"foo",
            b" ",
            b"\n",
            b"A",
        ];
        for _ in 0..rng.below(6) {
            if rng.below(3) == 0 {
                out.push(u8::try_from(rng.below(256)).unwrap());
            } else {
                out.extend(rng.pick(PIECES));
            }
        }
    }

    /// Swaps the case of ASCII letters at random, and writes some `k` and `s` as U+212A and U+017F.
    fn disguise(input: &[u8], rng: &mut Rng) -> Vec<u8> {
        let mut out = Vec::new();
        for &byte in input {
            match (byte, rng.below(3)) {
                (b'k' | b'K', 0) => out.extend("\u{212A}".as_bytes()),
                (b's' | b'S', 0) => out.extend("\u{17F}".as_bytes()),
                (_, 1) => out.push(byte.to_ascii_uppercase()),
                _ => out.push(byte),
            }
        }
        out
    }

    /// What is left of `query` for a file with nothing but ASCII.
    fn of_ascii(query: &LitQuery) -> LitQuery {
        match query {
            LitQuery::NonAscii => LitQuery::Or(Vec::new()),
            LitQuery::And(parts) => LitQuery::And(parts.iter().map(of_ascii).collect()),
            LitQuery::Or(parts) => LitQuery::Or(parts.iter().map(of_ascii).collect()),
            other => other.clone(),
        }
    }

    #[test]
    fn never_a_false_negative() {
        let mut rng = Rng(0x9E37_79B9_7F4A_7C15);
        let mut patterns: Vec<String> = CASES.iter().map(|(pattern, _)| (*pattern).to_string()).collect();
        for i in 0..400 {
            let pattern = random_pattern(&mut rng, 1 + i % 3);
            patterns.push(if i % 2 == 0 { pattern } else { format!("(?i){pattern}") });
        }
        let hirs: Vec<Hir> = patterns.iter().map(|pattern| parse(pattern)).collect();

        let mut haystacks: Vec<Vec<u8>> = Vec::new();
        for hir in &hirs {
            let mut haystack = Vec::new();
            noise(&mut rng, &mut haystack);
            sample(hir, &mut rng, &mut haystack);
            noise(&mut rng, &mut haystack);
            haystacks.push(disguise(&haystack, &mut rng));
            haystacks.push(haystack);
        }
        for _ in 0..300 {
            let mut haystack = Vec::new();
            (0..8).for_each(|_| noise(&mut rng, &mut haystack));
            haystacks.push(haystack);
        }
        // Last, so that an edit of a source file does not change the random haystacks.
        let sources = [include_str!("main.rs"), include_str!("grep.rs"), include_str!("litquery.rs")].join("\n");
        haystacks.extend(sources.lines().map(|line| line.as_bytes().to_vec()));
        haystacks.extend(sources.lines().map(|line| line.to_uppercase().into_bytes()));
        haystacks.extend(sources.lines().map(|line| disguise(line.as_bytes(), &mut rng)));
        haystacks.push(sources.clone().into_bytes());
        assert!(haystacks.len() >= 2000, "{}", haystacks.len());
        let haystacks: Vec<_> = haystacks.into_iter().map(|h| (folded(&h), h)).collect();

        // Patterns with a query that some matched haystack has put to the test.
        let mut tested = 0;
        for (pattern, hir) in patterns.iter().zip(&hirs) {
            let regex = regex::bytes::RegexBuilder::new(pattern).multi_line(true).build().expect(pattern);
            let queries = [1, 2, 3, 5].map(|min_len| from_hir(hir, min_len));
            let in_ascii = queries.clone().map(|query| of_ascii(&query));
            let mut matched = false;
            for (folded, haystack) in haystacks.iter().filter(|(_, haystack)| regex.is_match(haystack)) {
                matched = true;
                for query in if haystack.is_ascii() { &in_ascii } else { &queries } {
                    assert!(query.matches(folded), "{pattern}\n{}\n{}", show(query), haystack.escape_ascii());
                }
            }
            tested += usize::from(matched && queries[0] != LitQuery::All);
        }
        assert!(tested >= 150, "{tested}");
    }

    #[test]
    fn selective() {
        let all: Vec<&str> =
            CASES.iter().map(|case| case.0).filter(|p| from_hir(&parse(p), 3) == LitQuery::All).collect();
        // None of these needs three known bytes in a row.
        assert_eq!(
            all,
            ["(foo|bar|)", r"\p{Han}*x", r"[^\x00-\x7E]", "é|ab", "ab", "a.b", "foo|ab", ".*", "", r"\w{3}"]
        );
    }
}
