//! The index of `ng search` on disk: one segment with the terms and outlines of every file, and the state that each file
//! had. Texts are not in it.
//!
//! Layout (little endian): magic | number of sections | directory (id, offset, length, checksum) | checksum of all that |
//! sections in any order. A reader asks for a section by its id and ignores the ones it does not know, so a new kind of
//! data is a new id. Everything is verified when it is read: the small sections as a whole against the directory, the
//! others piece by piece (see segment.rs). A damaged index must not change a result.
//!
//! The store numbers its chunks on its own: an incremental build keeps the old ones in order and appends the new ones.

// Files are at most 1 MB, and 2^32 chunks are out of reach.
#![allow(clippy::cast_possible_truncation)]

use std::cmp::{Ordering, Reverse};
use std::collections::BinaryHeap;
use std::fs::File;
use std::io::{self, BufWriter, Write};
use std::os::unix::fs::FileExt;
use std::path::PathBuf;
use std::sync::Arc;
use std::sync::atomic::{self, AtomicU64};

use super::encode::{CHUNKING, Encoded, PARSING, SORTING, WEIGHING, encode};
use super::segment::{Data, Lists, Outlined, Segment, Writer};
use super::walk::{Found, Rules};
use crate::index::{Entry, Reader, Stamp, checksum, create_private, index_path, invalid, now_ns};
use crate::scope::trace;

/// Change this with the format, and with everything that changes what is stored for the same file: the chunker, the
/// grammars, the fields, their weights, the stemmer.
const MAGIC: [u8; 8] = *b"ngsem004";

/// Build time, whether there was a text index, the number of chunks.
const META: u32 = 1;
/// Files in the order of their paths: an `Entry`, then an `Encoded`.
const FILES: u32 = 2;
/// The next four are the parts of the segment.
const TOP: u32 = 3;
const TERMS: u32 = 4;
const LISTS: u32 = 5;
const OUTLINES: u32 = 6;
const NAMES: [&str; 6] = ["meta", "files", "top", "terms", "lists", "outlines"];

const DIR_ENTRY: usize = 4 + 8 * 3;
/// More sections than this are damage.
const MAX_SECTIONS: u32 = 64;

/// A file in the index.
pub struct Record {
    pub path: String,
    pub stamp: Stamp,
    pub encoded: Encoded,
}

pub struct Store {
    pub segment: Segment,
    pub built: u64,
    /// Whether the text index was there to list the files.
    pub was_listed: bool,
    /// In the order of their paths.
    pub records: Vec<Record>,
}

/// Where the index for `rules` is.
fn store_path(rules: &Rules) -> PathBuf {
    // shortcut: every searched directory gets an index, also one inside another, because the directory names that a file
    // is found by start at the searched directory. Share them when the ranking stops depending on that.
    index_path(&rules.root).with_extension(if rules.hidden { "hidden.sem" } else { "sem" })
}

/// Asks the next builds for an index of the hidden directories too, which nobody needs before the first such search.
pub fn request(rules: &Rules) -> io::Result<()> {
    let path = store_path(rules);
    std::fs::create_dir_all(path.parent().unwrap_or(&path))?;
    File::options().create(true).append(true).open(path).map(drop)
}

pub fn is_requested(rules: &Rules) -> bool {
    store_path(rules).exists()
}

impl Store {
    /// `Ok(None)` when there is no index yet.
    pub fn open(rules: &Rules) -> io::Result<Option<Self>> {
        let file = match File::open(store_path(rules)) {
            Ok(file) => Arc::new(file),
            Err(err) if err.kind() == io::ErrorKind::NotFound => return Ok(None),
            Err(err) => return Err(err),
        };
        let len = file.metadata()?.len();
        if len == 0 {
            return Ok(None); // only requested
        }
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
        let section = |_| Ok((r.u32()?, r.u64()?, r.u64()?, r.u64()?));
        let sections = (0..count).map(section).collect::<io::Result<Vec<_>>>()?;
        let find = |id| {
            let &(_, at, size, sum) =
                sections.iter().find(|section| section.0 == id).ok_or_else(|| invalid("no section"))?;
            let end = at.checked_add(size).filter(|end| *end <= len).ok_or_else(|| invalid("wrong index size"))?;
            Ok::<_, io::Error>((at..end, sum))
        };
        let whole = |id| {
            let (range, sum) = find(id)?;
            let mut data = vec![0; (range.end - range.start) as usize];
            file.read_exact_at(&mut data, range.start)?;
            if checksum(u64::from(id), &data) == sum { Ok(data) } else { Err(invalid("damaged index section")) }
        };
        let part = |id| Ok::<_, io::Error>(Data::Disk { file: Arc::clone(&file), range: find(id)?.0 });

        let meta = whole(META)?;
        let mut r = Reader(&meta);
        let (built, was_listed, chunks) = (r.u64()?, r.u32()? != 0, r.u32()?);
        let files = whole(FILES)?;
        let (mut r, mut records) = (Reader(&files), Vec::new());
        while !r.0.is_empty() {
            let Entry { path, stamp, .. } = r.entry()?;
            let (first, count) = (r.u32()?, r.u32()?);
            let outline = Outlined { at: r.u64()?, len: r.u32()?, sum: r.u64()? };
            if first.checked_add(count).is_none_or(|end| end > chunks) {
                return Err(invalid("wrong index tables"));
            }
            records.push(Record { path, stamp, encoded: Encoded { first, count, outline } });
        }
        let segment = Segment::new(&whole(TOP)?, part(TERMS)?, part(LISTS)?, part(OUTLINES)?, chunks)?;
        Ok(Some(Self { segment, built, was_listed, records }))
    }

    /// For every file of `found`, which is in the order of the paths, the record that still describes it.
    pub fn reusable(&self, found: &[Found]) -> Vec<Option<usize>> {
        let mut next = 0;
        let mut record_of = |file: &Found| {
            while let Some(record) = self.records.get(next) {
                match record.path.cmp(&file.path) {
                    Ordering::Less => next += 1,
                    Ordering::Equal => {
                        let is_current = file.stamp == record.stamp && !file.stamp.is_racy(self.built);
                        return is_current.then_some(next);
                    }
                    Ordering::Greater => return None,
                }
            }
            None
        };
        found.iter().map(&mut record_of).collect()
    }
}

/// Writes the index of the files that `rules` select, and returns its path. Takes what it can from the old one. The
/// caller holds the lock.
pub fn build(rules: &Rules) -> io::Result<PathBuf> {
    // A damaged index is no source.
    let old = Store::open(rules).unwrap_or_default();
    match write(rules, old.as_ref()) {
        Err(_) if old.is_some() => write(rules, None),
        result => result,
    }
}

/// Where the chunks of a new index come from: a segment, and the new number of each of its chunks.
struct Source<'a> {
    segment: &'a Segment,
    numbers: Vec<Option<u32>>,
}

fn write(rules: &Rules, old: Option<&Store>) -> io::Result<PathBuf> {
    trace("start");
    let built = now_ns();
    let found = rules.walk()?;
    trace("list files");
    let reused = old.map_or_else(|| vec![None; found.len()], |old| old.reusable(&found));
    let missing: Vec<usize> = (0..found.len()).filter(|&i| reused[i].is_none()).collect();
    let (segments, made) = encode(rules, &missing.iter().map(|&i| &found[i]).collect::<Vec<_>>());
    trace("encode files");

    // The place of every file in its source. A file that could not be read has none, so every query tries again.
    let mut places: Vec<Option<(usize, Encoded)>> = vec![None; found.len()];
    let mut sources: Vec<Source> = Vec::new();
    if let Some(old) = old {
        sources.push(Source { segment: &old.segment, numbers: vec![None; old.segment.len as usize] });
        for (place, record) in places.iter_mut().zip(&reused) {
            *place = record.map(|record| (0, old.records[record].encoded));
        }
    }
    for (&file, made) in missing.iter().zip(made) {
        places[file] = made.map(|(segment, encoded)| (sources.len() + segment, encoded));
    }
    sources.extend(segments.iter().map(|segment| Source { segment, numbers: vec![None; segment.len as usize] }));

    // Chunks stay in the order of their source, so that their lists stay sorted.
    let mut order: Vec<usize> = (0..found.len()).filter(|&i| places[i].is_some()).collect();
    order.sort_by_key(|&i| places[i].map(|(source, encoded)| (source, encoded.first)));
    let (mut chunks, mut outlines) = (0, Vec::new());
    for i in order {
        let Some((source, encoded)) = &mut places[i] else { continue };
        let Source { segment, numbers } = &mut sources[*source];
        for (number, old) in (chunks..).zip(encoded.first..encoded.first + encoded.count) {
            numbers[old as usize] = Some(number);
        }
        let outline = segment.outline_bytes(&encoded.outline)?;
        encoded.first = chunks;
        encoded.outline.at = outlines.len() as u64;
        outlines.extend(outline);
        chunks += encoded.count;
    }
    let terms = join(&sources)?;
    trace("join the segments");

    let mut files = Vec::new();
    for (Found { path, stamp }, place) in found.into_iter().zip(&places) {
        let Some((_, Encoded { first, count, outline })) = place else { continue };
        Entry { path, stamp, flags: 0 }.write(&mut files);
        files.extend([first, count].into_iter().flat_map(|n| n.to_le_bytes()));
        files.extend(outline.at.to_le_bytes());
        files.extend(outline.len.to_le_bytes());
        files.extend(outline.sum.to_le_bytes());
    }
    let mut meta = built.to_le_bytes().to_vec();
    meta.extend(u32::from(rules.has_text_index()).to_le_bytes());
    meta.extend(chunks.to_le_bytes());
    let sections = [
        (META, meta),
        (FILES, files),
        (TOP, terms.top),
        (TERMS, terms.terms),
        (LISTS, terms.lists),
        (OUTLINES, outlines),
    ];

    let path = store_path(rules);
    let tmp = path.with_extension("sem.tmp");
    let mut head = MAGIC.to_vec();
    head.extend((sections.len() as u32).to_le_bytes());
    let mut at = (head.len() + sections.len() * DIR_ENTRY + 8) as u64;
    for (id, data) in &sections {
        head.extend(id.to_le_bytes());
        let len = data.len() as u64;
        head.extend([at, len, checksum(u64::from(*id), data)].into_iter().flat_map(u64::to_le_bytes));
        at += len;
    }
    head.extend(checksum(0, &head).to_le_bytes());
    let mut out = BufWriter::new(create_private(&tmp)?);
    for data in std::iter::once(&head).chain(sections.iter().map(|(_, data)| data)) {
        out.write_all(data)?;
    }
    out.into_inner()?;
    // Not synced: after a power loss the checksums tell.
    std::fs::rename(&tmp, &path)?;

    let ms = |counter: &AtomicU64| counter.load(atomic::Ordering::Relaxed) / 1_000_000;
    let sizes = NAMES.iter().zip(&sections).map(|(name, (_, data))| format!("{name} {}", data.len() / 1000));
    trace(&format!(
        "write; thread time in ms: parsing {}, chunking {}, weighing {}, sorting {}; {} files reused, {} made, {chunks} \
         chunks; KB: {}",
        ms(&PARSING),
        ms(&CHUNKING),
        ms(&WEIGHING),
        ms(&SORTING),
        places.len() - missing.len(),
        missing.len(),
        sizes.collect::<Vec<_>>().join(", ")
    ));
    Ok(path)
}

/// One list for every term, from all the sources.
fn join(sources: &[Source]) -> io::Result<Writer> {
    let mut entries: Vec<_> = sources.iter().map(|source| source.segment.iter()).collect();
    // The next term of every source. Its lists wait next to the heap, which only needs the order.
    let mut waiting: Vec<Lists> = sources.iter().map(|_| Lists::default()).collect();
    let mut heap = BinaryHeap::new();
    for (i, entries) in entries.iter_mut().enumerate() {
        if let Some((term, lists)) = entries.next().transpose()? {
            waiting[i] = lists;
            heap.push(Reverse((term, i)));
        }
    }
    let (mut writer, mut joined) = (Writer::default(), Lists::default());
    while let Some(Reverse((term, i))) = heap.pop() {
        joined.append(&waiting[i], |chunk| sources[i].numbers[chunk as usize]);
        if heap.peek().is_none_or(|Reverse((next, _))| *next != term) && !joined.is_empty() {
            writer.add(&term, &joined);
            joined = Lists::default();
        }
        if let Some((term, lists)) = entries[i].next().transpose()? {
            waiting[i] = lists;
            heap.push(Reverse((term, i)));
        }
    }
    writer.finish();
    Ok(writer)
}
