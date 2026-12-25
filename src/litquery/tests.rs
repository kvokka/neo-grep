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
    let sources = [
        include_str!("../main.rs"),
        include_str!("../grep.rs"),
        include_str!("../grep/pattern.rs"),
        include_str!("../grep/piece.rs"),
        include_str!("../grep/printer.rs"),
        include_str!("../grep/schedule.rs"),
        include_str!("../grep/worker.rs"),
        include_str!("../litquery.rs"),
        include_str!("tests.rs"),
    ]
    .join("\n");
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
    let all: Vec<&str> = CASES.iter().map(|case| case.0).filter(|p| from_hir(&parse(p), 3) == LitQuery::All).collect();
    // None of these needs three known bytes in a row.
    assert_eq!(all, ["(foo|bar|)", r"\p{Han}*x", r"[^\x00-\x7E]", "é|ab", "ab", "a.b", "foo|ab", ".*", "", r"\w{3}"]);
}
