//! How text becomes terms: `RetryDelays`, `retry_delay` and `retry delay` meet in `retridelay`
//! (experiments/017-consolidation/README.md, sections 3 and 7).

use super::stem::stem;

/// Words that say nothing about what a query looks for.
const STOP: &str = "a an and are as at be been by can could do does for from had has have how if in into is it its of \
    on or over should so that the their then there these this those to under use used uses using via was were what when \
    where which who why will with within without would";

pub fn is_stopword(word: &str) -> bool {
    STOP.split(' ').any(|stop| stop.eq_ignore_ascii_case(word))
}

/// The words of a text and where they start.
pub fn words(text: &str) -> impl Iterator<Item = (usize, &str)> {
    let mut at = 0;
    std::iter::from_fn(move || {
        let is_word = |c: char| c.is_alphanumeric() || c == '_';
        let start = at + text[at..].find(is_word)?;
        let end = text[start..].find(|c| !is_word(c)).map_or(text.len(), |len| start + len);
        at = end;
        Some((start, &text[start..end]))
    })
}

/// `getHTTPResponse2` gives `get`, `http`, `response`, `2`.
pub fn parts(word: &str) -> Vec<String> {
    let class = |c: char| match c {
        'a'..='z' => 'a',
        'A'..='Z' => 'A',
        '0'..='9' => '0',
        _ if c.is_alphanumeric() && !c.is_numeric() => 'x',
        _ => '_',
    };
    let mut parts = Vec::new();
    let mut at = 0;
    let run = |from: usize, kind: char| word[from..].find(|c| class(c) != kind).unwrap_or(word.len() - from);
    while let Some(first) = word[at..].chars().next() {
        let len = match class(first) {
            '_' => {
                at += first.len_utf8();
                continue;
            }
            'A' => {
                let upper = run(at, 'A');
                match run(at + upper, 'a') {
                    0 => upper,
                    lower if upper == 1 => 1 + lower,
                    // The last capital starts the next part.
                    _ => upper - 1,
                }
            }
            kind => run(at, kind),
        };
        parts.push(word[at..at + len].to_lowercase());
        at += len;
    }
    parts
}

/// The parts of a name or a word, each reduced to its stem.
pub fn stems(word: &str) -> Vec<String> {
    let stemmed = |part: String| {
        if part.len() >= 4 && part.bytes().all(|b| b.is_ascii_lowercase()) { stem(&part) } else { part }
    };
    parts(word).into_iter().map(stemmed).collect()
}

/// What a word with these stems is found by, whatever field it is in: the stems, neighbours joined, all joined.
pub fn terms(mut stems: Vec<String>) -> Vec<String> {
    let pairs: Vec<String> = stems.windows(2).map(<[String]>::concat).collect();
    let all = (stems.len() > 2).then(|| stems.concat());
    stems.extend(pairs.into_iter().chain(all));
    stems
}

/// What a name is found by in addition.
pub fn exact_term(stems: &[String]) -> String {
    format!("={}", stems.concat())
}

/// The edit distance, where swapped neighbours count once, if it is at most `limit`.
pub fn edits(a: &str, b: &str, limit: usize) -> Option<usize> {
    let (a, b): (Vec<char>, Vec<char>) = (a.chars().collect(), b.chars().collect());
    let (mut before, mut last): (Vec<usize>, Vec<usize>) = (Vec::new(), (0..=b.len()).collect());
    for (i, x) in a.iter().enumerate() {
        let mut row = vec![i + 1];
        for (j, y) in b.iter().enumerate() {
            let mut edits = (last[j + 1] + 1).min(row[j] + 1).min(last[j] + usize::from(x != y));
            if i > 0 && j > 0 && *x == b[j - 1] && a[i - 1] == *y {
                edits = edits.min(before[j - 1] + 1);
            }
            row.push(edits);
        }
        if row.iter().all(|&edits| edits > limit) {
            return None;
        }
        (before, last) = (last, row);
    }
    last.pop().filter(|&edits| edits <= limit)
}
