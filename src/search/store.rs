//! The index of `ng search` on disk: one segment with the terms and outlines of every file, and the state that each file
//! had. Texts are not in it.
//!
//! Layout (little endian): magic | number of sections | directory (id, offset, length, checksum) | checksum of all that |
//! sections in any order. A reader asks for a section by its id and ignores the ones it does not know, so a new kind of
//! data is a new id. Everything is verified when it is read: the small sections as a whole against the directory, the
//! others piece by piece (see segment.rs). A damaged index must not change a result.
//!
//! The store numbers its chunks on its own: an incremental build keeps the old ones in order and appends the new ones.

use std::cmp::Reverse;
use std::collections::BinaryHeap;
use std::fs;
use std::io::{self, BufWriter, Write};
use std::os::unix::fs::FileExt;
use std::path::PathBuf;
use std::sync::Arc;
use std::sync::atomic::{self, AtomicU64};

use super::encode::{CHUNKING, EMBEDDING, Encoded, PARSING, SORTING, WEIGHING, encode};
use super::index::{File, reusable};
use super::segment::{Data, Lists, Outlined, Segment, Writer};
use super::walk::{Found, Rules};
use crate::index::{Entry, Reader, Stamp, checksum, index_path, invalid, now_ns, publish, read_range};
use crate::scope::trace;

/// Change this with the format, and with everything that changes what is stored for the same file: the chunker, the
/// grammars, the fields, their weights, the stemmer, the dense model.
const MAGIC: [u8; 8] = *b"ngsem007";

/// Build time, the number of chunks.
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

pub struct Store {
    /// A build replaces the file: one with another stamp is at the path then.
    pub state: Stamp,
    pub segment: Segment,
    pub built: u64,
    /// In the order of their paths.
    pub files: Vec<File>,
}

/// Where the index for `rules` is.
pub fn store_path(rules: &Rules) -> PathBuf {
    // shortcut: every searched directory gets an index, also one inside another, because the directory names that a file
    // is found by start at the searched directory. Share them when the ranking stops depending on that.
    index_path(&rules.root).with_extension(if rules.hidden { "hidden.sem" } else { "sem" })
}

impl Store {
    /// `Ok(None)` when there is no index yet. `warm_up` can read from the segment while the table of the files is still on
    /// its way.
    pub fn open(rules: &Rules, warm_up: impl FnOnce(&Segment) + Send) -> io::Result<Option<Self>> {
        let file = match fs::File::open(store_path(rules)) {
            Ok(file) => Arc::new(file),
            Err(err) if err.kind() == io::ErrorKind::NotFound => return Ok(None),
            Err(err) => return Err(err),
        };
        let state = Stamp::new(file.metadata())?;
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
            let end =
                at.checked_add(size).filter(|end| *end <= state.size).ok_or_else(|| invalid("wrong index size"))?;
            Ok::<_, io::Error>((at..end, sum))
        };
        let whole = |id| {
            let (range, sum) = find(id)?;
            let data = read_range(&file, range.start, range.end - range.start, range.end)?;
            if checksum(u64::from(id), &data) == sum { Ok(data) } else { Err(invalid("damaged index section")) }
        };
        let part = |id| Ok::<_, io::Error>(Data::Disk { file: Arc::clone(&file), range: find(id)?.0 });

        let meta = whole(META)?;
        let mut r = Reader(&meta);
        let (built, chunks) = (r.u64()?, r.u32()?);
        let outlines = find(OUTLINES)?.0;
        // The outline of a chunk takes more than a byte, and a query allocates a number for every chunk.
        if u64::from(chunks) > outlines.end - outlines.start {
            return Err(invalid("wrong index tables"));
        }
        let segment = || {
            let segment = Segment::new(&whole(TOP)?, part(TERMS)?, part(LISTS)?, part(OUTLINES)?, chunks)?;
            warm_up(&segment);
            Ok::<_, io::Error>(segment)
        };
        let stored = || {
            let files = whole(FILES)?;
            let (mut r, mut stored) = (Reader(&files), Vec::new());
            while !r.0.is_empty() {
                let Entry { path, stamp, .. } = r.entry()?;
                let (first, count, words) = (r.u32()?, r.u32()?, r.u32()?);
                let outline = Outlined { at: r.u64()?, len: r.u32()?, sum: r.u64()? };
                if first.checked_add(count).is_none_or(|end| end > chunks) {
                    return Err(invalid("wrong index tables"));
                }
                let encoded = Encoded { first, count, words, outline };
                stored.push(File { path, stamp, segment: 0, encoded, is_stored: true });
            }
            Ok(stored)
        };
        let (segment, files) = std::thread::scope(|scope| {
            let segment = scope.spawn(segment);
            let files = stored();
            (segment.join().expect("the thread for the terms panicked"), files)
        });
        Ok(Some(Self { state, segment: segment?, built, files: files? }))
    }
}

/// Writes the index of the files that `rules` select, and returns its path. Takes what it can from the old one. The
/// caller holds the lock.
pub fn build(rules: &Rules) -> io::Result<PathBuf> {
    // A damaged index is no source.
    let old = Store::open(rules, |_| ()).unwrap_or_default();
    let prepared = match prepare(rules, old.as_ref()) {
        Err(_) if old.is_some() => prepare(rules, None),
        result => result,
    }?;
    // Rebuilding can recover unreadable segments, but cannot repair an output failure.
    write(store_path(rules), &prepared)
}

struct Prepared {
    sections: [(u32, Vec<u8>); NAMES.len()],
    reused: usize,
    made: usize,
    chunks: u32,
}

/// Where the chunks of a new index come from: a segment, and the new number of each of its chunks.
struct Source<'a> {
    segment: &'a Segment,
    numbers: Vec<Option<u32>>,
}

fn prepare(rules: &Rules, old: Option<&Store>) -> io::Result<Prepared> {
    trace("start");
    let built = now_ns();
    let found = rules.walk()?;
    trace("list files");
    let reused = old.map_or_else(|| vec![None; found.len()], |old| reusable(&old.files, &found, old.built));
    let missing: Vec<usize> = (0..found.len()).filter(|&i| reused[i].is_none()).collect();
    let (segments, made) = encode(rules, &missing.iter().map(|&i| &found[i]).collect::<Vec<_>>())?;
    trace("encode files");

    // The place of every file in its source. A file that could not be read has none, so every query tries again.
    let mut places: Vec<Option<(usize, Encoded)>> = vec![None; found.len()];
    let mut sources: Vec<Source> = Vec::new();
    if let Some(old) = old {
        sources.push(Source { segment: &old.segment, numbers: vec![None; old.segment.len as usize] });
        for (place, record) in places.iter_mut().zip(&reused) {
            *place = record.map(|record| (0, old.files[record].encoded));
        }
    }
    for (&file, made) in missing.iter().zip(made) {
        places[file] = made.map(|(segment, encoded)| (sources.len() + segment, encoded));
    }
    sources.extend(segments.iter().map(|segment| Source { segment, numbers: vec![None; segment.len as usize] }));

    // Chunks stay in the order of their source, so that their lists stay sorted.
    let mut order: Vec<usize> = (0..found.len()).filter(|&i| places[i].is_some()).collect();
    order.sort_by_key(|&i| places[i].map(|(source, encoded)| (source, encoded.first)));
    let (mut chunks, mut outlines) = (0u32, Vec::new());
    for i in order {
        let Some((source, encoded)) = &mut places[i] else { continue };
        let Source { segment, numbers } = &mut sources[*source];
        let end = chunks.checked_add(encoded.count).ok_or_else(|| invalid("too many chunks in the semantic index"))?;
        for (number, old) in (chunks..end).zip(encoded.first..encoded.first + encoded.count) {
            numbers[old as usize] = Some(number);
        }
        let outline = segment.outline_bytes(&encoded.outline)?;
        encoded.first = chunks;
        encoded.outline.at = outlines.len() as u64;
        outlines.extend(outline);
        chunks = end;
    }
    let terms = join(&sources)?;
    trace("join the segments");

    let mut files = Vec::new();
    for (Found { path, stamp }, place) in found.into_iter().zip(&places) {
        let Some((_, Encoded { first, count, words, outline })) = place else { continue };
        Entry { path: path.into_owned(), stamp, flags: 0 }.write(&mut files)?;
        files.extend([first, count, words].into_iter().flat_map(|n| n.to_le_bytes()));
        files.extend(outline.at.to_le_bytes());
        files.extend(outline.len.to_le_bytes());
        files.extend(outline.sum.to_le_bytes());
    }
    let mut meta = built.to_le_bytes().to_vec();
    meta.extend(chunks.to_le_bytes());
    let sections = [
        (META, meta),
        (FILES, files),
        (TOP, terms.top),
        (TERMS, terms.terms),
        (LISTS, terms.lists),
        (OUTLINES, outlines),
    ];

    Ok(Prepared { sections, reused: places.len() - missing.len(), made: missing.len(), chunks })
}

fn write(path: PathBuf, prepared: &Prepared) -> io::Result<PathBuf> {
    let Prepared { sections, reused, made, chunks } = prepared;
    let mut head = MAGIC.to_vec();
    head.extend(u32::try_from(sections.len()).expect("fixed section count").to_le_bytes());
    let mut at = (head.len() + sections.len() * DIR_ENTRY + 8) as u64;
    for (id, data) in sections {
        head.extend(id.to_le_bytes());
        let len = data.len() as u64;
        head.extend([at, len, checksum(u64::from(*id), data)].into_iter().flat_map(u64::to_le_bytes));
        at += len;
    }
    head.extend(checksum(0, &head).to_le_bytes());
    publish(&path, |file| {
        let mut out = BufWriter::new(file);
        for data in std::iter::once(&head).chain(sections.iter().map(|(_, data)| data)) {
            out.write_all(data)?;
        }
        // Not synced: after a power loss the checksums tell.
        out.flush()
    })?;

    let ms = |counter: &AtomicU64| counter.load(atomic::Ordering::Relaxed) / 1_000_000;
    let sizes = NAMES.iter().zip(sections).map(|(name, (_, data))| format!("{name} {}", data.len() / 1000));
    trace(&format!(
        "write; thread time in ms: parsing {}, chunking {}, weighing {} with vectors {}, sorting {}; {} files reused, \
         {} made, {chunks} chunks; KB: {}",
        ms(&PARSING),
        ms(&CHUNKING),
        ms(&WEIGHING),
        ms(&EMBEDDING),
        ms(&SORTING),
        reused,
        made,
        sizes.collect::<Vec<_>>().join(", ")
    ));
    Ok(path)
}

/// One list for every term, from all the sources.
fn join(sources: &[Source]) -> io::Result<Writer> {
    let mut cursors: Vec<_> = sources.iter().map(|source| source.segment.cursor(0)).collect();
    // The current term of every source.
    let mut heap = BinaryHeap::new();
    for (i, cursor) in cursors.iter_mut().enumerate() {
        let mut term = Vec::new();
        if cursor.next(&mut term)? {
            heap.push(Reverse((term, i)));
        }
    }
    let (mut writer, mut joined) = (Writer::default(), Lists::default());
    while let Some(Reverse((mut term, i))) = heap.pop() {
        cursors[i].add_to(&term, &mut joined, |chunk| sources[i].numbers[chunk as usize])?;
        if heap.peek().is_none_or(|Reverse((next, _))| *next != term) {
            if !joined.is_empty() {
                writer.add(&term, &joined)?;
            }
            joined.clear();
        }
        if cursors[i].next(&mut term)? {
            heap.push(Reverse((term, i)));
        }
    }
    writer.finish()?;
    Ok(writer)
}
