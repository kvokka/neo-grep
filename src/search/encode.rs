//! Files to segments: chunks, fields, terms and their weights.

use std::cmp::Reverse;
use std::collections::{HashMap, HashSet};
use std::fs::{File, Metadata};
use std::hash::{BuildHasherDefault, Hasher};
use std::io::{self, Read};
use std::os::unix::fs::OpenOptionsExt;
use std::path::Path;
use std::sync::atomic::{AtomicU64, AtomicUsize, Ordering};
use std::time::Instant;

use num_traits::AsPrimitive;
use tree_sitter::Parser;

use super::chunk::{Lines, chunks};
use super::lang;
use super::recipe::{CODE, COMMENT, DIRECTORIES, Field, HEADER, NAME, STEM};
use super::segment::{Chunk, Data, Lists, Outline, Outlined, Segment, Writer, pack, size};
use super::syntax::{self, Kinds, Syntax};
use super::vector;
use super::walk::{Found, Rules};
use super::words::{exact_term, stems, terms, words};
use crate::index::{Stamp, checksum, invalid};

/// A larger file has no chunks.
pub const MAX_FILE_BYTES: u64 = 1_000_000;
/// A thread ends its segment here. Larger ones are joined a little faster: 1 << 19 saves 0.1 s of 2.7 on t3code and
/// takes 200 MB more (experiments/019-recipe-port).
const MAX_POSTINGS: usize = 1 << 17;

/// Where the threads of a build spend their time, in nanoseconds.
pub static PARSING: AtomicU64 = AtomicU64::new(0);
pub static CHUNKING: AtomicU64 = AtomicU64::new(0);
pub static WEIGHING: AtomicU64 = AtomicU64::new(0);
pub static EMBEDDING: AtomicU64 = AtomicU64::new(0);
pub static SORTING: AtomicU64 = AtomicU64::new(0);

fn timed<T>(counter: &AtomicU64, work: impl FnOnce() -> T) -> T {
    let started = Instant::now();
    let result = work();
    counter.fetch_add(u64::try_from(started.elapsed().as_nanos()).unwrap_or(u64::MAX), Ordering::Relaxed);
    result
}

/// A file in a segment.
#[derive(Clone, Copy, Debug)]
pub struct Encoded {
    pub first: u32,
    pub count: u32,
    /// The number of words, with the parts of a name counted one by one.
    pub words: u32,
    pub outline: Outlined,
}

/// The terms of one word, by number.
struct Word {
    parts: u32,
    terms: Box<[u32]>,
    exact: u32,
}

#[derive(Default)]
struct Encoder {
    parser: Option<Parser>,
    /// Per extension.
    kinds: HashMap<String, Kinds>,
    /// The number of a term.
    terms: Numbers,
    words: HashMap<String, Word, Hashing>,
    /// Term, chunk, weight.
    postings: Vec<(u32, u32, u8)>,
    paths: Vec<(u32, u32, f32)>,
    definers: Vec<(u32, u32)>,
    outlines: Vec<u8>,
    /// The number of chunks.
    len: u32,
    sums: Sums,
}

/// What the terms of one chunk add up to. Reused, since a chunk has few of all terms.
#[derive(Default)]
struct Sums {
    /// Per term: how often the field has it, and its weight so far.
    terms: Vec<(u32, f64)>,
    touched: Vec<u32>,
    in_field: Vec<u32>,
}

impl Sums {
    fn count(&mut self, term: u32) {
        let index = term as usize;
        if index >= self.terms.len() {
            self.terms.resize(index + 1, (0, 0.0));
        }
        self.terms[index].0 += 1;
        if self.terms[index].0 == 1 {
            self.in_field.push(term);
        }
    }

    /// Ends a field with this many words.
    fn weigh(&mut self, field: &Field, words: u32) {
        let norm = 1.0 - field.length + field.length * f64::from(words) / field.average;
        for term in self.in_field.drain(..) {
            let (count, weight) = &mut self.terms[term as usize];
            if *weight == 0.0 {
                self.touched.push(term);
            }
            *weight += f64::from(*count) * field.weight / norm;
            *count = 0;
        }
    }

    /// The weight of every term.
    fn take(&mut self) -> impl Iterator<Item = (u32, f64)> {
        let weights = &mut self.terms;
        self.touched.drain(..).map(|term| (term, std::mem::take(&mut weights[term as usize].1)))
    }
}

type Hashing = BuildHasherDefault<TextHasher>;
type Numbers = HashMap<String, u32, Hashing>;

/// Every word of every file goes through a table, and the standard hash takes longer than the rest of the work.
#[derive(Default)]
struct TextHasher(u64);

impl Hasher for TextHasher {
    fn finish(&self) -> u64 {
        self.0
    }
    fn write(&mut self, bytes: &[u8]) {
        self.0 = checksum(self.0, bytes);
    }
    fn write_u8(&mut self, _: u8) {} // marks the end of a string
}

/// The number of `term`.
fn number(numbers: &mut Numbers, term: String) -> u32 {
    let next = u32::try_from(numbers.len()).expect("bounded segment vocabulary");
    *numbers.entry(term).or_insert(next)
}

impl Encoder {
    /// Counts the terms of a word in the current field, and returns the number of its parts.
    fn count(&mut self, word: &str, with_exact: bool) -> u32 {
        let word = if let Some(word) = self.words.get(word) {
            word
        } else {
            let stems = stems(word);
            let parts = u32::try_from(stems.len()).expect("at most one stem per byte");
            let exact = number(&mut self.terms, exact_term(&stems));
            let terms = terms(stems).into_iter().map(|term| number(&mut self.terms, term)).collect();
            self.words.entry(word.to_owned()).or_insert(Word { parts, terms, exact })
        };
        word.terms.iter().for_each(|&term| self.sums.count(term));
        if with_exact && word.parts > 0 {
            self.sums.count(word.exact);
        }
        word.parts
    }

    fn field<'a>(&mut self, field: &Field, words: impl Iterator<Item = &'a str>, with_exact: bool) -> u32 {
        let parts = words.map(|word| self.count(word, with_exact)).sum();
        self.sums.weigh(field, parts);
        parts
    }

    /// `text` is that of `read_text`, and `raw_starts` where its lines start in the file.
    fn add(&mut self, path: &str, text: &str, raw_starts: &[usize]) -> io::Result<Encoded> {
        let extension = lang::extension(path);
        let parser = self.parser.get_or_insert_with(Parser::new);
        let tree = lang::grammar(&extension)
            .filter(|language| !text.trim().is_empty() && parser.set_language(language).is_ok())
            .and_then(|_| timed(&PARSING, || parser.parse(text, None)));
        let lines = Lines::new(text);
        let (cut, syntax) = timed(&CHUNKING, || {
            let chunks = chunks(&lines, lang::name(&extension), tree.as_ref());
            let kinds = self.kinds.entry(extension).or_default();
            (chunks, tree.as_ref().map_or_default(|tree| Syntax::of(tree, text, kinds)))
        });
        timed(&WEIGHING, || {
            let first = self.len;
            let mut outline = Outline::default();
            outline.lines = size(text.matches('\n').count())? + 1;
            let mut len = 0;
            let mut field_of = syntax.fields();
            let mut words = words(text).peekable();
            for (i, chunk) in cut.iter().enumerate() {
                let next = cut.get(i + 1);
                let end = next.map_or(text.len(), |next| lines.start(next.first));
                let [mut names, mut comments, mut code] = [const { Vec::new() }; 3];
                while let Some((at, word)) = words.next_if(|(at, _)| *at < end) {
                    match field_of(at) {
                        syntax::Field::Name => names.push(word),
                        syntax::Field::Comment => comments.push(word),
                        syntax::Field::Code => code.push(word),
                    }
                }
                for (field, words, is_name) in [(&NAME, names, true), (&COMMENT, comments, false), (&CODE, code, false)]
                {
                    len += self.field(field, words.into_iter(), is_name);
                }
                self.field(&HEADER, super::words::words(&chunk.header).map(|(_, word)| word), false);
                let postings = self.sums.take().map(|(term, weight)| (term, self.len, pack(weight)));
                self.postings.extend(postings);
                let place = Chunk {
                    start: size(raw_starts[chunk.first])?,
                    end: size(raw_starts[next.map_or(raw_starts.len() - 1, |next| next.first)])?,
                    start_line: size(chunk.first)? + 1,
                    end_line: size(chunk.last)? + 1,
                    header: 0..0,
                };
                outline.add_chunk(place, &chunk.header);
                self.len += 1;
            }
            for definition in &syntax.definitions {
                outline.add_definition(&definition.name, definition.line, definition.is_function);
            }
            if !cut.is_empty() {
                outline.vector = timed(&EMBEDDING, || vector::of_file(text));
                self.add_names(path, first, &outline);
            }
            let at = self.outlines.len();
            outline.write(&mut self.outlines)?;
            let data = &self.outlines[at..];
            let outlined = Outlined { at: at as u64, len: size(data.len())?, sum: checksum(0, data) };
            Ok(Encoded { first, count: self.len - first, words: len, outline: outlined })
        })
    }

    /// What the file is found by as a whole.
    fn add_names(&mut self, path: &str, first: u32, outline: &Outline) {
        let (stem, dirs) = path_names(path);
        self.field(&STEM, words(stem).map(|(_, word)| word), true);
        self.field(&DIRECTORIES, words(&dirs).map(|(_, word)| word), false);
        self.paths.extend(self.sums.take().map(|(term, weight)| (term, first, weight.as_())));
        for term in definer_terms(path, outline) {
            self.definers.push((number(&mut self.terms, term), first));
        }
    }

    fn finish(mut self) -> io::Result<Segment> {
        timed(&SORTING, || {
            // By term, with the chunks of every term in order.
            let mut ends = vec![0; self.terms.len() + 1];
            for (term, ..) in &self.postings {
                ends[*term as usize + 1] += 1;
            }
            for term in 1..ends.len() {
                ends[term] += ends[term - 1];
            }
            let mut postings = vec![(0, 0); self.postings.len()];
            for (term, chunk, weight) in std::mem::take(&mut self.postings) {
                let at = &mut ends[term as usize];
                postings[*at as usize] = (chunk, weight);
                *at += 1;
            }
            self.paths.sort_by_key(|path| path.0);
            self.definers.sort_by_key(|definer| definer.0);
            let mut terms: Vec<(String, u32)> = self.terms.into_iter().collect();
            terms.sort_unstable();
            let (mut writer, mut lists) = (Writer::default(), Lists::default());
            for (term, number) in terms {
                lists.clear();
                let start: u32 = if number == 0 { 0 } else { ends[number as usize - 1] };
                for &(chunk, weight) in &postings[start as usize..ends[number as usize] as usize] {
                    lists.chunks.push(chunk);
                    lists.weights.push(weight);
                }
                let paths = of(&self.paths, number, |path| path.0);
                lists.paths.extend(paths.iter().map(|&(_, file, weight)| (file, weight)));
                lists.definers.extend(of(&self.definers, number, |definer| definer.0).iter().map(|&(_, file)| file));
                if !lists.is_empty() {
                    writer.add(term.as_bytes(), &lists)?;
                }
            }
            writer.finish()?;
            let Writer { top, terms, lists, .. } = writer;
            let [terms, lists, outlines] = [terms, lists, self.outlines].map(Data::Memory);
            Segment::new(&top, terms, lists, outlines, self.len)
        })
    }
}

/// The items of `sorted` for one term.
fn of<T>(sorted: &[T], number: u32, key: impl Fn(&T) -> u32) -> &[T] {
    let start = sorted.partition_point(|item| key(item) < number);
    &sorted[start..][..sorted[start..].partition_point(|item| key(item) == number)]
}

/// The name of a file without its extension, and its last three directories.
pub fn path_names(path: &str) -> (&str, String) {
    let (dirs, _) = path.rsplit_once('/').unwrap_or_default();
    let dirs: Vec<&str> = dirs.split('/').collect();
    let stem = Path::new(path).file_stem().and_then(|stem| stem.to_str()).unwrap_or_default();
    (stem, dirs[dirs.len().saturating_sub(3)..].join(" "))
}

/// The stems in the name of a file, or in that of its directory when the name says nothing.
pub fn file_name_stems(path: &str) -> Vec<String> {
    const GENERIC: [&str; 8] = ["index", "mod", "main", "lib", "init", "__init__", "package", "default"];
    let (dirs, name) = path.rsplit_once('/').unwrap_or(("", path));
    let name = name.rsplit_once('.').map_or(name, |(stem, _)| if stem.is_empty() { name } else { stem });
    let is_generic = !dirs.is_empty() && GENERIC.iter().any(|generic| name.eq_ignore_ascii_case(generic));
    let name = if is_generic { dirs.rsplit('/').next().unwrap_or(dirs) } else { name };
    words(name).flat_map(|(_, word)| stems(word)).collect()
}

/// Leads to the files with this stem in their name. No word has a slash.
pub fn file_name_term(stem: &str) -> String {
    format!("/{stem}")
}

/// The terms that have the file in `Lists::definers`.
pub fn definer_terms(path: &str, outline: &Outline) -> HashSet<String> {
    let in_definitions = outline.definitions().flat_map(|(name, ..)| stems(name));
    in_definitions.chain(file_name_stems(path).iter().map(|stem| file_name_term(stem))).collect()
}

/// Opens the file at `path` and returns the stamp it has. Only a regular one: a pipe waits for a writer, and a device can
/// do anything. The path can become something else before it is open, hence the flags and the second look.
pub fn open(path: &Path) -> io::Result<(File, Stamp)> {
    let regular = |meta: Metadata| if meta.is_file() { Ok(meta) } else { Err(invalid("not a regular file")) };
    regular(path.symlink_metadata()?)?;
    let flags = libc::O_NONBLOCK | libc::O_NOFOLLOW;
    let file = File::options().read(true).custom_flags(flags).open(path)?;
    let stamp = Stamp::new(file.metadata().and_then(regular))?;
    Ok((file, stamp))
}

/// The text of a file as it is searched, where its lines start in the file, and the stamp it had then.
fn read_text(path: &Path) -> io::Result<(String, Vec<usize>, Stamp)> {
    let (file, stamp) = open(path)?;
    // A file can grow between the walk, open and read. Never index a truncated prefix.
    let capacity = usize::try_from(stamp.size.min(MAX_FILE_BYTES)).unwrap();
    let mut bytes = Vec::with_capacity(capacity + 1);
    file.take(MAX_FILE_BYTES + 1).read_to_end(&mut bytes)?;
    if bytes.len() as u64 > MAX_FILE_BYTES {
        return Err(invalid("file grew past the semantic search limit"));
    }
    if bytes[..bytes.len().min(8192)].contains(&0) {
        return Ok((String::new(), vec![0], stamp)); // binary
    }
    let ends = bytes
        .iter()
        .enumerate()
        .filter(|&(at, byte)| *byte == b'\n' || *byte == b'\r' && bytes.get(at + 1) != Some(&b'\n'));
    let mut starts: Vec<usize> = std::iter::once(0).chain(ends.map(|(at, _)| at + 1)).collect();
    if starts.last() != Some(&bytes.len()) {
        starts.push(bytes.len());
    }
    Ok((clean(bytes), starts, stamp))
}

/// Line ends are `\n`, and what is not UTF-8 is replaced.
pub fn clean(bytes: Vec<u8>) -> String {
    let text = String::from_utf8(bytes).unwrap_or_else(|err| String::from_utf8_lossy(err.as_bytes()).into_owned());
    if text.contains('\r') { text.replace("\r\n", "\n").replace('\r', "\n") } else { text }
}

type Places = Vec<Option<(usize, Encoded)>>;

/// Encodes `files` in parallel. Returns the segments, and for every file the number of its segment and its place there,
/// or `None` if it is gone or cannot be read.
pub fn encode(rules: &Rules, files: &[&Found]) -> io::Result<(Vec<Segment>, Places)> {
    // Largest first, so that no thread is left alone with a big file at the end.
    let mut order: Vec<usize> = (0..files.len()).collect();
    order.sort_by_key(|&i| Reverse(files[i].stamp.size));
    let next = AtomicUsize::new(0);
    let work = || {
        let (mut encoder, mut done) = (Encoder::default(), Vec::new());
        let mut made: Vec<(Segment, Vec<(usize, Encoded)>)> = Vec::new();
        while let Some(&i) = order.get(next.fetch_add(1, Ordering::Relaxed)) {
            let (text, starts) = if files[i].stamp.size > MAX_FILE_BYTES {
                (String::new(), vec![0])
            } else if let Ok((text, starts, _)) = read_text(&rules.root.join(&*files[i].path)) {
                (text, starts)
            } else {
                continue;
            };
            done.push((i, encoder.add(&files[i].path, &text, &starts)?));
            // Even a file without postings can add terms from its path or chunks of punctuation.
            if encoder.postings.len().max(encoder.terms.len()).max(encoder.len as usize) >= MAX_POSTINGS {
                made.push((std::mem::take(&mut encoder).finish()?, std::mem::take(&mut done)));
            }
        }
        if !done.is_empty() {
            made.push((encoder.finish()?, done));
        }
        Ok(made)
    };
    let threads = std::thread::available_parallelism().map_or(1, std::num::NonZero::get).min(files.len());
    let made: Vec<_> = std::thread::scope(|scope| {
        let workers: Vec<_> = (0..threads).map(|_| scope.spawn(work)).collect();
        workers.into_iter().map(|worker| worker.join().expect("an index worker panicked")).collect::<io::Result<_>>()
    })?;
    let (mut segments, mut places) = (Vec::new(), vec![None; files.len()]);
    for (segment, done) in made.into_iter().flatten() {
        for (i, encoded) in done {
            places[i] = Some((segments.len(), encoded));
        }
        segments.push(segment);
    }
    Ok((segments, places))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_size_limit_still_applies_after_listing() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join("growing");
        let limit = usize::try_from(MAX_FILE_BYTES).unwrap();
        for size in [limit - 1, limit, limit + 1] {
            std::fs::write(&path, vec![b'x'; size]).unwrap();
            match read_text(&path) {
                Ok((text, _, _)) => {
                    assert!(size <= limit);
                    assert_eq!(text.len(), size);
                }
                Err(error) => {
                    assert_eq!(size, limit + 1);
                    assert_eq!(error.kind(), io::ErrorKind::InvalidData);
                }
            }
        }
    }

    /// A file can become a pipe or a link between the list of files and this.
    #[test]
    fn only_regular_files_are_opened() {
        let temp = tempfile::tempdir().unwrap();
        let dir = temp.path();
        let [file, link, pipe] = ["file", "link", "pipe"].map(|name| dir.join(name));
        std::fs::write(&file, "text").unwrap();
        std::os::unix::fs::symlink(&file, &link).unwrap();
        assert!(
            std::process::Command::new("mkfifo")
                .env_clear()
                .env("PATH", std::env::var_os("PATH").unwrap())
                .arg(&pipe)
                .status()
                .unwrap()
                .success()
        );
        assert_eq!(open(&file).unwrap().1, Stamp::lstat(&file).unwrap());
        assert_eq!(read_text(&file).unwrap().0, "text");
        for other in [dir, &link, &pipe, &dir.join("gone")] {
            assert!(open(other).is_err() && read_text(other).is_err(), "{}", other.display());
        }
    }
}
