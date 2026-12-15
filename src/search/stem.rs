//! The English stemmer of Snowball 3.2 ("Porter2"), for words of four or more lowercase ASCII letters. The older one in
//! the published crates differs: it has no rule for `-ogist`, and none for `past` and `inter`.

const DOUBLES: [&str; 9] = ["bb", "dd", "ff", "gg", "mm", "nn", "pp", "rr", "tt"];

pub fn stem(word: &str) -> String {
    let word = match word {
        "andes" | "atlas" | "bias" | "cosmos" | "howe" | "news" => word,
        "early" => "earli",
        "gently" => "gentl",
        "idly" => "idl",
        "only" => "onli",
        "singly" => "singl",
        "skies" => "sky",
        "skis" => "ski",
        "ugly" => "ugli",
        _ => {
            let mut stemmer = Stemmer::new(word);
            stemmer.plural();
            stemmer.past_and_gerund();
            stemmer.final_y();
            stemmer.double_suffix();
            stemmer.single_suffix();
            stemmer.last_suffix();
            stemmer.final_e_and_l();
            return stemmer.word.replace('Y', "y");
        }
    };
    word.to_owned()
}

/// What every word with this stem starts with: a suffix leaves at most two other letters, as in `die` from `dying` and
/// `able` from `ability`, and most often one.
pub fn start(stem: &str) -> &str {
    let changed = match stem.len() {
        0..=2 => 0,
        _ if stem.ends_with("ie") || stem.ends_with("le") => 2,
        _ => 1,
    };
    if stem.is_ascii() { &stem[..stem.len() - changed] } else { "" }
}

struct Stemmer {
    /// `Y` is a consonant.
    word: String,
    /// Where the part after the first syllable starts, and the one after the second.
    first: usize,
    second: usize,
}

fn is_vowel(byte: u8) -> bool {
    matches!(byte, b'a' | b'e' | b'i' | b'o' | b'u' | b'y')
}

/// The end of the first consonant after a vowel, from `at` on.
fn after_syllable(word: &[u8], at: usize) -> usize {
    let vowel = word[at..].iter().position(|&b| is_vowel(b)).map_or(word.len(), |n| at + n);
    word[vowel..].iter().position(|&b| !is_vowel(b)).map_or(word.len(), |n| vowel + n + 1)
}

impl Stemmer {
    fn new(word: &str) -> Self {
        let mut marked = String::with_capacity(word.len());
        for c in word.chars() {
            let after_vowel = marked.bytes().last().is_none_or(is_vowel);
            marked.push(if c == 'y' && after_vowel { 'Y' } else { c });
        }
        let prefixes = ["arsen", "commun", "emerg", "gener", "inter", "later", "organ", "past", "univers"];
        let prefix = prefixes.iter().find(|prefix| marked.starts_with(**prefix));
        let first = prefix.map_or_else(|| after_syllable(marked.as_bytes(), 0), |prefix| prefix.len());
        let second = after_syllable(marked.as_bytes(), first);
        Self { word: marked, first, second }
    }

    fn cut(&mut self, count: usize) {
        self.word.truncate(self.word.len() - count);
    }

    /// The first of `suffixes` that the word has. The longest ones must come first.
    fn suffix<T: Copy>(&self, suffixes: &[(&'static str, T)]) -> Option<(usize, T)> {
        // The last letter rules out most, and is faster to compare.
        let last = self.word.as_bytes().last();
        let has = |suffix: &str| suffix.as_bytes().last() == last && self.word.ends_with(suffix);
        let (suffix, change) = suffixes.iter().find(|(suffix, _)| has(suffix))?;
        Some((self.word.len() - suffix.len(), *change))
    }

    fn has_vowel(&self, before: usize) -> bool {
        self.word.as_bytes()[..before].iter().any(|&b| is_vowel(b))
    }

    /// Whether the first `len` letters end with a short syllable.
    fn is_short(&self, len: usize) -> bool {
        match self.word.as_bytes()[..len] {
            [.., a, b, c] if !is_vowel(a) && is_vowel(b) && !is_vowel(c) && !matches!(c, b'w' | b'x' | b'Y') => true,
            [a, b] => is_vowel(a) && !is_vowel(b),
            _ => self.word[..len].ends_with("past"),
        }
    }

    fn plural(&mut self) {
        if self.word.ends_with("sses") {
            self.cut(2);
        } else if self.word.ends_with("ied") || self.word.ends_with("ies") {
            self.cut(if self.word.len() >= 5 { 2 } else { 1 });
        } else if self.word.ends_with('s')
            && !self.word.ends_with("us")
            && !self.word.ends_with("ss")
            && self.has_vowel(self.word.len() - 2)
        {
            self.cut(1);
        }
    }

    fn past_and_gerund(&mut self) {
        let Some((at, ())) =
            ["eedly", "ingly", "edly", "eed", "ing", "ed"].iter().find_map(|suffix| self.suffix(&[(*suffix, ())]))
        else {
            return;
        };
        let (start, suffix) = self.word.split_at(at);
        if suffix.starts_with("ee") {
            if self.first <= at && !matches!(start, "succ" | "proc" | "exc") {
                self.word.truncate(at + 2);
            }
            return;
        }
        if suffix == "ing" {
            match start.as_bytes() {
                [a, b'y'] if !is_vowel(*a) => {
                    self.word.truncate(1);
                    self.word.push_str("ie");
                    return;
                }
                b"even" | b"cann" | b"inn" | b"earr" | b"herr" | b"out" => return,
                _ => {}
            }
        }
        if !self.has_vowel(at) {
            return;
        }
        self.word.truncate(at);
        if ["at", "bl", "iz"].iter().any(|end| self.word.ends_with(end)) {
            self.word.push('e');
        } else if DOUBLES.iter().any(|end| self.word.ends_with(end)) {
            if !matches!(self.word.as_bytes(), [b'a' | b'e' | b'o', _, _]) {
                self.cut(1);
            }
        } else if self.word.len() == self.first && self.is_short(self.word.len()) {
            self.word.push('e');
        }
    }

    fn final_y(&mut self) {
        if let [_, .., before, b'y' | b'Y'] = self.word.as_bytes()
            && !is_vowel(*before)
        {
            self.cut(1);
            self.word.push('i');
        }
    }

    /// Replaces the suffix if it is in the part after the first syllable.
    fn replace(&mut self, suffixes: &[(&'static str, &'static str)]) -> bool {
        let found = self.suffix(suffixes);
        if let Some((at, to)) = found
            && at >= self.first
        {
            self.word.truncate(at);
            self.word.push_str(to);
        }
        found.is_some()
    }

    fn double_suffix(&mut self) {
        let is_known = self.replace(&[
            ("ational", "ate"),
            ("fulness", "ful"),
            ("iveness", "ive"),
            ("ization", "ize"),
            ("ousness", "ous"),
            ("biliti", "ble"),
            ("lessli", "less"),
            ("tional", "tion"),
            ("alism", "al"),
            ("aliti", "al"),
            ("ation", "ate"),
            ("entli", "ent"),
            ("fulli", "ful"),
            ("iviti", "ive"),
            ("ogist", "og"),
            ("ousli", "ous"),
            ("abli", "able"),
            ("alli", "al"),
            ("anci", "ance"),
            ("ator", "ate"),
            ("enci", "ence"),
            ("izer", "ize"),
            ("bli", "ble"),
        ]);
        let len = self.word.len();
        let is_li = |before: &u8| matches!(before, b'c' | b'd' | b'e' | b'g' | b'h' | b'k' | b'm' | b'n' | b'r' | b't');
        match self.word.as_bytes() {
            _ if is_known => {}
            [.., b'l', b'o', b'g', b'i'] if len - 3 >= self.first => self.cut(1),
            [.., before, b'l', b'i'] if is_li(before) && len - 2 >= self.first => self.cut(2),
            _ => {}
        }
    }

    fn single_suffix(&mut self) {
        if let Some((at, ())) = self.suffix(&[("ative", ())]) {
            if at >= self.second {
                self.word.truncate(at);
            }
            return;
        }
        self.replace(&[
            ("ational", "ate"),
            ("tional", "tion"),
            ("alize", "al"),
            ("icate", "ic"),
            ("iciti", "ic"),
            ("ical", "ic"),
            ("ness", ""),
            ("ful", ""),
        ]);
    }

    fn last_suffix(&mut self) {
        let suffixes = [
            "ement", "able", "ance", "ence", "ible", "ment", "ant", "ate", "ent", "ion", "ism", "iti", "ive", "ize",
            "ous", "al", "er", "ic",
        ];
        let Some(suffix) = suffixes.iter().find(|suffix| self.word.ends_with(**suffix)) else { return };
        let at = self.word.len() - suffix.len();
        if at >= self.second && (*suffix != "ion" || self.word[..at].ends_with(['s', 't'])) {
            self.word.truncate(at);
        }
    }

    fn final_e_and_l(&mut self) {
        let at = self.word.len() - 1;
        let is_silent = match self.word.as_bytes() {
            [.., b'e'] => at >= self.second || at >= self.first && !self.is_short(at),
            [.., b'l', b'l'] => at >= self.second,
            _ => false,
        };
        if is_silent {
            self.word.truncate(at);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_word_begins_with_the_start_of_its_stem() {
        const SUFFIXES: [&str; 52] = [
            "", "able", "abli", "al", "alism", "aliti", "alize", "ally", "ance", "ate", "ation", "ational", "ative",
            "ator", "biliti", "bility", "bly", "e", "ed", "edly", "eed", "eedly", "ement", "ence", "ent", "ently",
            "es", "ful", "fulness", "ible", "ic", "icate", "ical", "ied", "ies", "ing", "ingly", "ism", "iti", "ity",
            "ive", "ization", "l", "less", "ly", "ogist", "ogy", "ousness", "s", "sses", "y", "ying",
        ];
        let letters: Vec<String> = "abegilnorstuyz".chars().map(String::from).collect();
        let mut roots = letters.clone();
        for _ in 0..2 {
            roots.extend(
                roots
                    .iter()
                    .flat_map(|root| letters.iter().map(move |letter| format!("{root}{letter}")))
                    .collect::<Vec<_>>(),
            );
        }
        let roots = roots.iter().map(String::as_str).chain(["commun", "gener", "hopp", "nation", "relat", "sensi"]);
        for root in roots {
            for first in SUFFIXES {
                for second in ["", "ed", "ing", "ly", "ness", "s", "y"] {
                    let word = format!("{root}{first}{second}");
                    if word.len() >= 4 {
                        let stem = stem(&word);
                        assert!(word.starts_with(start(&stem)), "{word} {stem}");
                    }
                }
            }
        }
    }
}
