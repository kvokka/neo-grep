//! The semantic index on disk: what a query needs from every unchanged file, without its text.
//!
//! Layout (little endian): magic | number of sections | directory (id, offset, length, checksum) | checksum of all that |
//! sections in any order. A reader asks for a section by its id and ignores the ones it does not know, so a new kind of
//! data is a new id. Every section is verified when it is read: the small ones as a whole against the directory, the
//! big ones piece by piece, with a checksum next to each piece. A damaged index must not change a result.
//!
//! The store numbers its chunks on its own: an incremental build keeps the old ones in order and appends the new ones.
//! `Index` maps them to the order of the files.

// Files are at most 1 MB, so offsets and lines fit u32; a directory with 2^32 chunks or postings is out of reach.
#![allow(clippy::cast_possible_truncation)]

use std::cmp::Ordering;
use std::ffi::OsString;
use std::fs::File;
use std::io::{self, BufReader, BufWriter, Read, Write};
use std::os::unix::fs::FileExt;
use std::path::{Path, PathBuf};
use std::sync::atomic::{self, AtomicU64};

use super::index::{CUTTING, Chunk, ENCODING, Fresh, PARSING, Part, TOKENIZING, encode, read_text, timed};
use super::model::{CODE_LEN, DIM, Row, SPARSE_VOCAB_SIZE, code};
use super::query::Query;
use super::walk::{Found, Place, Rules, Tables};
use crate::index::{
    Entry, Reader, Stamp, checksum, create_private, index_path, invalid, now_ns, push_varint, read_varint,
};
use crate::scope::{par_map, trace};

/// Change this with the format, and with everything that changes what is stored for the same file: the chunker, the
/// grammars, the tokenizer, the models, `path_text`.
const MAGIC: [u8; 8] = *b"ngsem003";

/// Build time, the build times of the text index that the places belong to, and the entered directories.
const META: u32 = 1;
/// Files in name order: an `Entry`, then its place, its first chunk, its number of chunks, the checksum of those.
const FILES: u32 = 2;
/// Per chunk: start, end, first and last line.
const CHUNKS: u32 = 3;
/// Per token: where its postings are, and their checksum.
const TERMS: u32 = 4;
/// Per token: the chunk numbers as a delta varint list, then the weights.
const POSTINGS: u32 = 5;
/// Per chunk: the code of its dense row, see `model::code`. A checksum follows every `CODES_BLOCK` chunks and the last one.
const CODES: u32 = 6;
/// Per chunk: its dense row and the checksum of that.
const ROWS: u32 = 7;
const NAMES: [(u32, &str); 7] = [
    (META, "meta"),
    (FILES, "files"),
    (CHUNKS, "chunks"),
    (TERMS, "terms"),
    (POSTINGS, "postings"),
    (CODES, "codes"),
    (ROWS, "rows"),
];

const DIR_ENTRY: usize = 4 + 8 * 3;
const HEAD_LEN: usize = 12 + NAMES.len() * DIR_ENTRY + 8;
/// More sections than this are damage.
const MAX_SECTIONS: u32 = 64;
const CHUNK_LEN: usize = 16;
/// Offset u64, bytes of the numbers u32, postings u32, checksum u64.
const TERM_LEN: usize = 24;
const ROW_BYTES: usize = DIM * 2;
const ROW_LEN: usize = ROW_BYTES + 4;
/// Chunks in a block that fits the CPU cache.
const CODES_BLOCK: usize = 4096;
const NO_PLACE: u32 = u32::MAX;
/// Set in a place in the table of the hidden directories.
const HIDDEN_PLACE: u32 = 1 << 31;
/// Postings that a build thread keeps in memory before it writes them out: about 50 MB per thread with their rows.
const RUN_POSTINGS: usize = 1 << 20;

/// A file in the index.
pub struct Record {
    pub path: String,
    pub stamp: Stamp,
    pub place: Option<Place>,
    /// Number of the first chunk in the store.
    pub first: u32,
    pub count: u32,
    /// Checksum of its part of the chunk table.
    sum: u64,
}

/// What the stored data says about a query, per chunk of the store.
#[derive(Default)]
pub struct Scores {
    /// Estimated from the code.
    pub dense: Vec<f32>,
    pub sparse: Vec<f32>,
}

#[derive(Clone, Copy)]
struct Section {
    id: u32,
    offset: u64,
    len: u64,
    sum: u64,
}

pub struct Store {
    file: File,
    sections: Vec<Section>,
    root: PathBuf,
    pub built: u64,
    /// The build times of the text index that the places of the records belong to.
    pub tables: Option<[u64; 2]>,
    /// Directories that the text index leaves out and the search does not.
    pub entered: Vec<String>,
    /// In name order.
    pub records: Vec<Record>,
    /// The number of chunks.
    pub len: u32,
}

/// Where the semantic index for `rules` is. Ignore files above the root change the list of files, so a search that sees
/// other ones has an index of its own.
fn store_path(rules: &Rules) -> PathBuf {
    // shortcut: every searched directory gets an index, also one inside another, because the directory names that a chunk
    // is found by start at the searched directory. Share them when the ranking stops depending on that.
    let mut key = OsString::from(&rules.root);
    for dir in &rules.above {
        key.push("\0");
        key.push(dir);
    }
    index_path(Path::new(&key)).with_extension("sem")
}

fn int<T: TryFrom<u64>>(n: u64) -> io::Result<T> {
    T::try_from(n).map_err(|_| invalid("a number in the index is too large"))
}

impl Store {
    /// `Ok(None)` when there is no index yet.
    pub fn open(rules: &Rules) -> io::Result<Option<Self>> {
        let file = match File::open(store_path(rules)) {
            Ok(file) => file,
            Err(err) if err.kind() == io::ErrorKind::NotFound => return Ok(None),
            Err(err) => return Err(err),
        };
        let mut head = [0; 12];
        file.read_exact_at(&mut head, 0)?;
        if head[..8] != MAGIC {
            return Ok(None); // another format version: rebuild
        }
        let count = Reader(&head[8..]).u32()?;
        if count > MAX_SECTIONS {
            return Err(invalid("damaged index header"));
        }
        let mut head = vec![0; 12 + count as usize * DIR_ENTRY];
        let mut sum = [0; 8];
        file.read_exact_at(&mut head, 0)?;
        file.read_exact_at(&mut sum, head.len() as u64)?;
        if u64::from_le_bytes(sum) != checksum(0, &head) {
            return Err(invalid("damaged index header"));
        }
        let mut r = Reader(&head[12..]);
        let section = |_| Ok(Section { id: r.u32()?, offset: r.u64()?, len: r.u64()?, sum: r.u64()? });
        let sections = (0..count).map(section).collect::<io::Result<Vec<_>>>()?;
        let len = file.metadata()?.len();
        if sections.iter().any(|section| section.offset.checked_add(section.len).is_none_or(|end| end > len)) {
            return Err(invalid("wrong index size"));
        }
        let mut store = Self {
            file,
            sections,
            root: rules.root.clone(),
            built: 0,
            tables: None,
            entered: Vec::new(),
            records: Vec::new(),
            len: 0,
        };
        store.read_tables()?;
        Ok(Some(store))
    }

    fn read_tables(&mut self) -> io::Result<()> {
        let meta = self.whole(META)?;
        let mut r = Reader(&meta);
        self.built = r.u64()?;
        let tables = [r.u64()?, r.u64()?];
        self.tables = (tables != [0, 0]).then_some(tables);
        self.len = r.u32()?;
        let entered = r.u64()?;
        self.entered = r.table(entered)?.into_iter().map(|entry| entry.path).collect();

        let files = self.whole(FILES)?;
        let mut r = Reader(&files);
        while !r.0.is_empty() {
            let Entry { path, stamp, .. } = r.entry()?;
            let place = match r.u32()? {
                NO_PLACE => None,
                place => Some((usize::from(place & HIDDEN_PLACE != 0), place & !HIDDEN_PLACE)),
            };
            let record = Record { path, stamp, place, first: r.u32()?, count: r.u32()?, sum: r.u64()? };
            if record.first.checked_add(record.count).is_none_or(|end| end > self.len) {
                return Err(invalid("wrong index tables"));
            }
            self.records.push(record);
        }
        let chunks = self.len as usize;
        for (id, len) in [
            (CHUNKS, chunks * CHUNK_LEN),
            (CODES, chunks * CODE_LEN + chunks.div_ceil(CODES_BLOCK) * 8),
            (ROWS, chunks * ROW_LEN),
            (TERMS, SPARSE_VOCAB_SIZE * TERM_LEN),
        ] {
            if self.section(id)?.len != len as u64 {
                return Err(invalid("wrong size of an index section"));
            }
        }
        Ok(())
    }

    fn section(&self, id: u32) -> io::Result<Section> {
        let section = self.sections.iter().find(|section| section.id == id);
        section.copied().ok_or_else(|| invalid("a section is missing in the index"))
    }

    /// A section that is verified as a whole.
    fn whole(&self, id: u32) -> io::Result<Vec<u8>> {
        let section = self.section(id)?;
        let data = self.read(id, 0, int(section.len)?)?;
        if checksum(u64::from(id), &data) == section.sum { Ok(data) } else { Err(invalid("damaged index section")) }
    }

    /// `len` bytes from `at` in the section.
    fn read(&self, id: u32, at: u64, len: usize) -> io::Result<Vec<u8>> {
        let mut data = Vec::new();
        self.read_into(&mut data, id, at, len)?;
        Ok(data)
    }

    fn read_into(&self, data: &mut Vec<u8>, id: u32, at: u64, len: usize) -> io::Result<()> {
        let section = self.section(id)?;
        if at.checked_add(len as u64).is_none_or(|end| end > section.len) {
            return Err(invalid("a range outside of its index section"));
        }
        data.resize(len, 0);
        self.file.read_exact_at(data, section.offset + at)
    }

    /// For every file of `found`, which is in name order, the record that still describes it.
    pub fn reusable(&self, found: &[Found]) -> Vec<Option<usize>> {
        let mut next = 0;
        let mut by_path = |path: &Path| {
            while let Some(record) = self.records.get(next) {
                // An empty path is one that `Index::load` has moved to the list.
                match if record.path.is_empty() { Ordering::Less } else { Path::new(&record.path).cmp(path) } {
                    Ordering::Less => next += 1,
                    Ordering::Equal => return Some(next),
                    Ordering::Greater => return None,
                }
            }
            None
        };
        let is_current = |file: &Found, record: &Record| file.stamp == record.stamp && !file.stamp.is_racy(self.built);
        let record = |file: &Found| file.record.or_else(|| by_path(&file.path));
        found
            .iter()
            .map(record)
            .zip(found)
            .map(|(record, file)| record.filter(|r| is_current(file, &self.records[*r])))
            .collect()
    }

    fn chunk_bytes(&self, record: &Record) -> io::Result<Vec<u8>> {
        let at = u64::from(record.first) * CHUNK_LEN as u64;
        let data = self.read(CHUNKS, at, record.count as usize * CHUNK_LEN)?;
        if checksum(0, &data) == record.sum { Ok(data) } else { Err(invalid("damaged chunk table")) }
    }

    pub fn chunks(&self, record: usize) -> io::Result<Vec<Chunk>> {
        let data = self.chunk_bytes(&self.records[record])?;
        let mut r = Reader(&data);
        let chunk = |_| Ok(Chunk { start: r.u32()?, end: r.u32()?, start_line: r.u32()?, end_line: r.u32()? });
        (0..self.records[record].count).map(chunk).collect()
    }

    /// The text of the file, which is at `path`, if it still has the stamp of the record.
    pub fn text(&self, record: usize, path: &str) -> io::Result<String> {
        let (text, stamp) = read_text(&self.root.join(path))?;
        if stamp == self.records[record].stamp { Ok(text) } else { Err(invalid("a file changed during the search")) }
    }

    /// Calls `add` with every chunk that has the token, in order, and its weight.
    fn postings(&self, token: u32, mut add: impl FnMut(u32, f32)) -> io::Result<()> {
        let damaged = || invalid("damaged postings");
        let term = self.read(TERMS, u64::from(token) * TERM_LEN as u64, TERM_LEN)?;
        let mut r = Reader(&term);
        let (offset, ids_len, count, sum) = (r.u64()?, r.u32()? as usize, r.u32()? as usize, r.u64()?);
        let data = self.read(POSTINGS, offset, ids_len.saturating_add(count.saturating_mul(4)))?;
        if checksum(term_seed(token, &term), &data) != sum {
            return Err(damaged());
        }
        let (ids, weights) = data.split_at(ids_len);
        let (mut at, mut next) = (0, 0_u32);
        for weight in weights.as_chunks::<4>().0 {
            let chunk = read_varint(ids, &mut at).and_then(|gap| next.checked_add(gap)).ok_or_else(damaged)?;
            if chunk >= self.len {
                return Err(damaged());
            }
            add(chunk, f32::from_le_bytes(*weight));
            next = chunk + 1;
        }
        if at == ids_len { Ok(()) } else { Err(damaged()) }
    }

    /// Scores every chunk, whether its file is still current or not.
    pub fn score(&self, query: &Query) -> io::Result<Scores> {
        std::thread::scope(|scope| {
            let dense = scope.spawn(|| self.estimates(query));
            let mut sparse = vec![0.0; self.len as usize];
            for &(token, weight) in &query.sparse {
                self.postings(token, |chunk, posting| sparse[chunk as usize] += weight * posting)?;
            }
            Ok(Scores { dense: dense.join().expect("the scan panicked")?, sparse })
        })
    }

    fn estimates(&self, query: &Query) -> io::Result<Vec<f32>> {
        let block_len = CODES_BLOCK * CODE_LEN + 8;
        let blocks: Vec<usize> = (0..(self.len as usize).div_ceil(CODES_BLOCK)).collect();
        let scan = |data: &mut Vec<u8>, block: &usize| -> io::Result<Vec<f32>> {
            let chunks = (self.len as usize - block * CODES_BLOCK).min(CODES_BLOCK);
            self.read_into(data, CODES, (block * block_len) as u64, chunks * CODE_LEN + 8)?;
            let (codes, sum) = data.split_at(chunks * CODE_LEN);
            if checksum(*block as u64, codes).to_le_bytes() != sum {
                return Err(invalid("damaged codes"));
            }
            let codes = codes.as_chunks::<CODE_LEN>().0.iter();
            Ok(codes.map(|code| query.dense_estimator.estimate(code)).collect())
        };
        // The freshness check runs at the same time, takes longer and has a thread for every core.
        let blocks = par_map(3, &blocks, |_| 1, Vec::new, |data, block| Some(scan(data, block)));
        Ok(blocks.into_iter().collect::<io::Result<Vec<_>>>()?.concat())
    }

    pub fn row(&self, chunk: u32) -> io::Result<Row> {
        let data = self.read(ROWS, u64::from(chunk) * ROW_LEN as u64, ROW_LEN)?;
        read_row(data.first_chunk().ok_or_else(|| invalid("no row"))?)
    }
}

/// The size of every section, for people.
fn sizes(sections: &[Section]) -> String {
    let name = |id| NAMES.iter().find(|(known, _)| *known == id).map_or("other", |(_, name)| name);
    let size =
        |section: &Section| format!("{} {}.{}", name(section.id), section.len / 1_000_000, section.len / 100_000 % 10);
    sections.iter().map(size).collect::<Vec<_>>().join(", ")
}

/// Binds the checksum of the postings to the token and to the rest of its entry.
fn term_seed(token: u32, term: &[u8]) -> u64 {
    checksum(u64::from(token), &term[..TERM_LEN - 8])
}

fn read_row(data: &[u8; ROW_LEN]) -> io::Result<Row> {
    let (values, sum) = data.split_at(ROW_BYTES);
    if (checksum(0, values) as u32).to_le_bytes() != sum {
        return Err(invalid("damaged dense row"));
    }
    let mut row = [0; DIM];
    for (value, bytes) in row.iter_mut().zip(values.as_chunks::<2>().0) {
        *value = i16::from_le_bytes(*bytes);
    }
    Ok(row)
}

// ---------------------------------------------------------------------------------------------------------------
// Build

/// CPU time of sorting and encoding postings, in nanoseconds summed over the threads.
static INVERTING: AtomicU64 = AtomicU64::new(0);

/// The index of some files in a temporary file that has no name any more: all rows, then the postings of every token.
struct Run {
    data: BufReader<File>,
    /// Position in the list of files, and the chunks, in the order of the rows.
    files: Vec<(usize, Vec<Chunk>)>,
    len: u32,
    terms: Vec<RunTerm>,
}

struct RunTerm {
    ids_len: u32,
    count: u32,
    /// One more than the last chunk number.
    next: u32,
}

/// What a build thread has not written yet.
struct Pending<'a> {
    path: &'a Path,
    parts: Vec<(usize, Part)>,
    postings: usize,
    runs: io::Result<Vec<Run>>,
}

impl Pending<'_> {
    fn add(&mut self, file: usize, mut part: Part) {
        part.text = String::new();
        self.postings += part.sparse.iter().map(Vec::len).sum::<usize>();
        self.parts.push((file, part));
        if self.postings >= RUN_POSTINGS {
            self.flush();
        }
    }

    fn flush(&mut self) {
        let (files, mut parts): (Vec<usize>, Vec<Part>) = std::mem::take(&mut self.parts).into_iter().unzip();
        self.postings = 0;
        if let Ok(runs) = &mut self.runs {
            let run = timed(&INVERTING, || {
                let fresh = Fresh::new(&mut parts);
                let files = files.into_iter().zip(parts.into_iter().map(|part| part.chunks)).collect();
                Run::write(self.path, &fresh, files)
            });
            match run {
                Ok(run) => runs.push(run),
                Err(err) => self.runs = Err(err),
            }
        }
    }

    fn finish(mut self) -> io::Result<Vec<Run>> {
        self.flush();
        self.runs
    }
}

impl Run {
    fn write(path: &Path, fresh: &Fresh, files: Vec<(usize, Vec<Chunk>)>) -> io::Result<Self> {
        static NAME: AtomicU64 = AtomicU64::new(0);
        let path = path.with_extension(format!("run{}.tmp", NAME.fetch_add(1, atomic::Ordering::Relaxed)));
        let file = create_private(&path)?;
        // Without a name it cannot be left behind.
        std::fs::remove_file(&path)?;
        let mut out = BufWriter::new(&file);
        for row in &fresh.rows {
            let mut data: Vec<u8> = row.iter().flat_map(|value| value.to_le_bytes()).collect();
            data.extend((checksum(0, &data) as u32).to_le_bytes());
            out.write_all(&data)?;
        }
        let (mut ids, mut weights, mut terms) = (Vec::new(), Vec::new(), Vec::with_capacity(SPARSE_VOCAB_SIZE));
        for range in fresh.offsets.windows(2) {
            let postings = &fresh.postings[range[0] as usize..range[1] as usize];
            ids.clear();
            weights.clear();
            let mut next = 0;
            for &(chunk, weight) in postings {
                push_varint(&mut ids, chunk - next);
                weights.extend(weight.to_le_bytes());
                next = chunk + 1;
            }
            out.write_all(&ids)?;
            out.write_all(&weights)?;
            terms.push(RunTerm { ids_len: ids.len() as u32, count: postings.len() as u32, next });
        }
        out.flush()?;
        drop(out);
        let mut data = BufReader::new(file);
        io::Seek::rewind(&mut data)?;
        Ok(Self { data, files, len: fresh.rows.len() as u32, terms })
    }
}

struct Writer {
    out: BufWriter<File>,
    at: u64,
    sections: Vec<Section>,
}

impl Writer {
    fn write(&mut self, data: &[u8]) -> io::Result<()> {
        self.at += data.len() as u64;
        self.out.write_all(data)
    }

    /// Ends the section that started at `offset`, whose pieces have their own checksums.
    fn end(&mut self, id: u32, offset: u64) {
        self.sections.push(Section { id, offset, len: self.at - offset, sum: 0 });
    }

    fn whole(&mut self, id: u32, data: &[u8]) -> io::Result<()> {
        self.sections.push(Section { id, offset: self.at, len: data.len() as u64, sum: checksum(u64::from(id), data) });
        self.write(data)
    }

    /// Puts the directory at the start of the file.
    fn finish(self) -> io::Result<()> {
        let mut head = MAGIC.to_vec();
        head.extend((self.sections.len() as u32).to_le_bytes());
        for Section { id, offset, len, sum } in &self.sections {
            head.extend(id.to_le_bytes());
            head.extend([offset, len, sum].into_iter().flat_map(|n| n.to_le_bytes()));
        }
        head.extend(checksum(0, &head).to_le_bytes());
        if head.len() != HEAD_LEN {
            return Err(invalid("every section needs a name"));
        }
        self.out.into_inner()?.write_all_at(&head, 0)
    }
}

/// Writes the semantic index of the files that `rules` select, and returns its path. Takes what it can from the old one.
/// The caller holds the lock.
pub fn build(rules: &Rules) -> io::Result<PathBuf> {
    // A damaged index is no source.
    let old = Store::open(rules).unwrap_or_default();
    match write(rules, old.as_ref()) {
        Err(_) if old.is_some() => write(rules, None),
        result => result,
    }
}

fn write(rules: &Rules, old: Option<&Store>) -> io::Result<PathBuf> {
    trace("start");
    let built = now_ns();
    let path = store_path(rules);
    let tables = Tables::open(rules).unwrap_or_default();
    let found = rules.walk()?;
    trace("list files");

    let reused = old.map_or_else(|| vec![None; found.len()], |old| old.reusable(&found));
    let missing: Vec<usize> = (0..found.len()).filter(|&i| reused[i].is_none()).collect();
    let files: Vec<&Found> = missing.iter().map(|&i| &found[i]).collect();
    let init = || Pending { path: &path, parts: Vec::new(), postings: 0, runs: Ok(Vec::new()) };
    let take = |pending: &mut Pending, i: usize, part: Option<Part>| {
        // A file that could not be read stays without a record, so every query tries again.
        if let Some(part) = part {
            pending.add(missing[i], part);
        }
    };
    let runs = encode(&rules.root, &files, init, take, Pending::finish);
    let runs = runs.into_iter().collect::<io::Result<Vec<_>>>()?.into_iter().flatten().collect();
    trace("chunk, encode and write runs");

    let old = old.map(|store| {
        let files = reused.iter().enumerate().filter_map(|(i, record)| Some((i, store.records.get((*record)?)?)));
        let mut files: Vec<_> = files.collect();
        files.sort_unstable_by_key(|(_, record)| record.first);
        Kept { store, files }
    });
    let tmp = path.with_extension("sem.tmp");
    let mut out = Writer { out: BufWriter::new(create_private(&tmp)?), at: 0, sections: Vec::new() };
    out.write(&[0; HEAD_LEN])?;
    let mut sources = Sources { old, runs };
    let numbers = sources.write_chunks(&mut out, found.len())?;
    sources.write_rows(&mut out)?;
    trace("write chunks and rows");
    sources.write_postings(&mut out, &numbers.renumbered)?;
    trace("write postings");
    write_files(&mut out, found, &numbers.places, tables.as_ref())?;

    let entered = tables.as_ref().map_or_else(Vec::new, |tables| tables.entered(rules));
    let mut meta: Vec<u8> = built.to_le_bytes().into();
    meta.extend(tables.map_or([0, 0], |tables| tables.built()).into_iter().flat_map(u64::to_le_bytes));
    meta.extend(numbers.len.to_le_bytes());
    meta.extend((entered.len() as u64).to_le_bytes());
    for path in entered {
        Entry { path, stamp: Stamp::default(), flags: 0 }.write(&mut meta);
    }
    out.whole(META, &meta)?;

    let ms = |counter: &AtomicU64| counter.load(atomic::Ordering::Relaxed) / 1_000_000;
    let (parsing, tokenizing) = (ms(&PARSING), ms(&TOKENIZING));
    let summary = format!(
        "write tables; thread time in ms: parsing {parsing}, cutting {}, tokenizing {tokenizing}, vectors {}, runs {}; \
         {} files reused, {} made, {} chunks; MB: {}",
        ms(&CUTTING) - parsing,
        ms(&ENCODING) - tokenizing,
        ms(&INVERTING),
        reused.len() - missing.len(),
        missing.len(),
        numbers.len,
        sizes(&out.sections)
    );
    out.finish()?;
    // Not synced: after a power loss the checksums tell, and a sync of this size would take longer than the rest.
    std::fs::rename(&tmp, &path)?;
    trace(&summary);
    Ok(path)
}

/// The files that an old index still describes: their positions in the list of files, and their records in the order of
/// their chunks.
struct Kept<'a> {
    store: &'a Store,
    files: Vec<(usize, &'a Record)>,
}

/// Where the chunks of a new index come from, in this order.
struct Sources<'a> {
    old: Option<Kept<'a>>,
    runs: Vec<Run>,
}

struct Numbers {
    /// The number of chunks.
    len: u32,
    /// Per file: first chunk, number of chunks, checksum of their table.
    places: Vec<Option<(u32, u32, u64)>>,
    /// Per chunk of the old index: its new number.
    renumbered: Vec<Option<u32>>,
}

impl Sources<'_> {
    /// Numbers the chunks: the old ones first and in their order, so that their postings stay sorted.
    fn write_chunks(&self, out: &mut Writer, files: usize) -> io::Result<Numbers> {
        let mut numbers = Numbers { len: 0, places: vec![None; files], renumbered: Vec::new() };
        let mut table = Vec::new();
        let mut place = |numbers: &mut Numbers, file: usize, chunks: &[u8]| {
            let count = (chunks.len() / CHUNK_LEN) as u32;
            numbers.places[file] = Some((numbers.len, count, checksum(0, chunks)));
            numbers.len += count;
            table.extend_from_slice(chunks);
        };
        if let Some(old) = &self.old {
            numbers.renumbered = vec![None; old.store.len as usize];
            for (file, record) in &old.files {
                let first = numbers.len;
                place(&mut numbers, *file, &old.store.chunk_bytes(record)?);
                for i in 0..record.count {
                    numbers.renumbered[(record.first + i) as usize] = Some(first + i);
                }
            }
        }
        for (file, chunks) in self.runs.iter().flat_map(|run| &run.files) {
            let fields = chunks.iter().flat_map(|c| [c.start, c.end, c.start_line, c.end_line]);
            place(&mut numbers, *file, &fields.flat_map(u32::to_le_bytes).collect::<Vec<u8>>());
        }
        out.whole(CHUNKS, &table)?;
        Ok(numbers)
    }

    /// Writes the rows, and the codes that follow from them.
    fn write_rows(&mut self, out: &mut Writer) -> io::Result<()> {
        let (start, mut codes) = (out.at, Vec::new());
        let mut add = |rows: &[u8]| {
            for row in rows.as_chunks::<ROW_LEN>().0 {
                codes.extend(code(&read_row(row)?));
            }
            out.write(rows)
        };
        if let Some(old) = &self.old {
            for (_, record) in &old.files {
                let at = u64::from(record.first) * ROW_LEN as u64;
                add(&old.store.read(ROWS, at, record.count as usize * ROW_LEN)?)?;
            }
        }
        for run in &mut self.runs {
            let mut row = [0; ROW_LEN];
            for _ in 0..run.len {
                run.data.read_exact(&mut row)?;
                add(&row)?;
            }
        }
        out.end(ROWS, start);
        let start = out.at;
        for (block, codes) in (0..).zip(codes.chunks(CODES_BLOCK * CODE_LEN)) {
            out.write(codes)?;
            out.write(&checksum(block, codes).to_le_bytes())?;
        }
        out.end(CODES, start);
        Ok(())
    }

    fn write_postings(&mut self, out: &mut Writer, renumbered: &[Option<u32>]) -> io::Result<()> {
        let (start, mut terms) = (out.at, Vec::with_capacity(SPARSE_VOCAB_SIZE * TERM_LEN));
        let kept = self.old.iter().flat_map(|old| &old.files).map(|(_, record)| record.count).sum::<u32>();
        let (mut ids, mut weights, mut buffer) = (Vec::new(), Vec::new(), Vec::new());
        for token in 0..SPARSE_VOCAB_SIZE {
            ids.clear();
            weights.clear();
            let mut next = 0;
            if let Some(old) = &self.old {
                old.store.postings(token as u32, |chunk, weight| {
                    if let Some(chunk) = renumbered[chunk as usize] {
                        push_varint(&mut ids, chunk - next);
                        weights.extend_from_slice(&weight.to_le_bytes());
                        next = chunk + 1;
                    }
                })?;
            }
            let mut first = kept;
            for run in &mut self.runs {
                let RunTerm { ids_len, count, next: run_next } = run.terms[token];
                if count > 0 {
                    buffer.resize(ids_len as usize + count as usize * 4, 0);
                    run.data.read_exact(&mut buffer)?;
                    let (run_ids, run_weights) = buffer.split_at(ids_len as usize);
                    // The numbers are gaps, so only the first one depends on what is before it.
                    let mut at = 0;
                    let gap = read_varint(run_ids, &mut at).ok_or_else(|| invalid("damaged temporary file"))?;
                    push_varint(&mut ids, first + gap - next);
                    ids.extend_from_slice(&run_ids[at..]);
                    weights.extend_from_slice(run_weights);
                    next = first + run_next;
                }
                first += run.len;
            }
            let mut term = [0; TERM_LEN];
            term[..8].copy_from_slice(&(out.at - start).to_le_bytes());
            let ids_len = u32::try_from(ids.len()).map_err(|_| invalid("too many postings"))?;
            term[8..12].copy_from_slice(&ids_len.to_le_bytes());
            term[12..16].copy_from_slice(&((weights.len() / 4) as u32).to_le_bytes());
            ids.extend_from_slice(&weights);
            let sum = checksum(term_seed(token as u32, &term), &ids);
            term[16..].copy_from_slice(&sum.to_le_bytes());
            terms.extend(term);
            out.write(&ids)?;
        }
        out.end(POSTINGS, start);
        out.whole(TERMS, &terms)
    }
}

fn write_files(
    out: &mut Writer,
    found: Vec<Found>,
    places: &[Option<(u32, u32, u64)>],
    tables: Option<&Tables>,
) -> io::Result<()> {
    let mut files = Vec::new();
    for (file, place) in found.into_iter().zip(places) {
        // shortcut: a path that is not UTF-8 is chunked on every query, store paths as bytes when a user has one.
        let (Some((first, count, sum)), Ok(path)) = (place, file.path.into_os_string().into_string()) else { continue };
        let number = tables.and_then(|tables| tables.place(&path));
        let number = number.map_or(NO_PLACE, |(part, id)| if part == 1 { id | HIDDEN_PLACE } else { id });
        Entry { path, stamp: file.stamp, flags: 0 }.write(&mut files);
        files.extend([number, *first, *count].into_iter().flat_map(u32::to_le_bytes));
        files.extend(sum.to_le_bytes());
    }
    out.whole(FILES, &files)
}
