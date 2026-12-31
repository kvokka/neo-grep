use std::collections::HashMap;
use std::collections::hash_map;
use std::fs::File;
use std::hash::{BuildHasherDefault, Hasher};
use std::io::{self, Read};
use std::ops::Range;
use std::path::Path;

use super::table::Entry;
use super::{
    BLOCK, DICT_ENTRY, FLAG_ALWAYS, FLAG_BINARY, Index, MAX_INDEXED, MAX_WEIGHT, NON_ASCII, Reader, checksum, invalid,
    read_range,
};
use crate::litquery::{LitQuery, fold};

/// The trigrams are their own hash: three bytes of text spread well enough once multiplied.
#[derive(Default)]
struct GramHasher(u64);

impl Hasher for GramHasher {
    fn finish(&self) -> u64 {
        self.0
    }
    fn write(&mut self, _: &[u8]) {
        unreachable!("only u32 keys")
    }
    fn write_u32(&mut self, n: u32) {
        self.0 = u64::from(n).wrapping_mul(0x9e37_79b9_7f4a_7c15);
    }
}

/// Delta-varint list of ascending file ids, with the last id kept so lists can be joined.
#[derive(Default)]
pub(super) struct Posting {
    last: u32,
    data: Vec<u8>,
}

/// The dictionary stores the low four bytes of each posting checksum.
pub(super) fn posting_sum(gram: u32, data: &[u8]) -> u32 {
    let [a, b, c, d, ..] = checksum(u64::from(gram), data).to_le_bytes();
    u32::from_le_bytes([a, b, c, d])
}

pub fn push_varint(out: &mut Vec<u8>, mut n: u32) {
    while n >= 0x80 {
        out.push(n.to_le_bytes()[0] | 0x80);
        n >>= 7;
    }
    out.push(n.to_le_bytes()[0]);
}

/// `None` when the bytes at `pos` are not a whole varint.
pub fn read_varint(data: &[u8], pos: &mut usize) -> Option<u32> {
    let mut n = 0u64;
    // Most gaps are short.
    if let Some(&byte) = data.get(*pos)
        && byte < 0x80
    {
        *pos += 1;
        return Some(u32::from(byte));
    }
    for shift in (0..35).step_by(7) {
        let byte = *data.get(*pos)?;
        *pos += 1;
        n |= u64::from(byte & 0x7f) << shift;
        if byte < 0x80 {
            return u32::try_from(n).ok();
        }
    }
    None
}

fn trigram(w: &[u8]) -> u32 {
    u32::from(w[0]) << 16 | u32::from(w[1]) << 8 | u32::from(w[2])
}

type Postings = HashMap<u32, Posting, BuildHasherDefault<GramHasher>>;

/// Finds the trigrams of one file after the other.
struct Grams {
    /// One bit per trigram: whether `found` has it.
    seen: Vec<u64>,
    found: Vec<u32>,
    raw: Vec<u8>,
    folded: Vec<u8>,
}

impl Grams {
    /// The longest text that folds to two bytes, less than a trigram, and then some. With as much of the last chunk in
    /// front of a chunk no trigram is lost between them. A sign that is cut can add a wrong one, which hides nothing.
    const OVERLAP: usize = 8;

    /// Puts the trigrams of the file before its first NUL byte in `found`, because the search stops there too. Returns
    /// the flags for it.
    fn read(&mut self, path: &Path) -> io::Result<u8> {
        let file = File::open(path)?;
        self.raw.clear();
        loop {
            let start = self.raw.len();
            // In chunks, so that one big file does not decide how much memory the build takes.
            let len = (&file).take(256 << 10).read_to_end(&mut self.raw)?;
            if start == 0 && (self.raw.starts_with(&[0xFF, 0xFE]) || self.raw.starts_with(&[0xFE, 0xFF])) {
                return Ok(FLAG_ALWAYS);
            }
            let nul = memchr::memchr(0, &self.raw[start..]);
            self.raw.truncate(nul.map_or(start + len, |nul| start + nul));
            self.folded.clear();
            fold(&self.raw, &mut self.folded);
            let non_ascii = (!self.raw.is_ascii()).then_some(NON_ASCII);
            self.folded.windows(3).map(trigram).chain(non_ascii).for_each(|gram| {
                let (word, bit) = ((gram >> 6) as usize, 1u64 << (gram & 63));
                if self.seen[word] & bit == 0 {
                    self.seen[word] |= bit;
                    self.found.push(gram);
                }
            });
            if nul.is_some() {
                return Ok(FLAG_BINARY);
            }
            if len == 0 {
                return Ok(0);
            }
            self.raw.drain(..self.raw.len().saturating_sub(Self::OVERLAP));
        }
    }
}

/// A very large file is mostly binary, like the packs of git, and is read up to its first NUL byte only.
fn weight(file: &Entry) -> u64 {
    file.stamp.size.min(MAX_WEIGHT)
}

/// Trigram postings of the files, one list for each range of ids, in the order of the ranges. Each list is sorted by
/// trigram. Sets `FLAG_ALWAYS` on files the trigrams cannot describe.
pub(super) fn build_postings(root: &Path, files: &mut [Entry]) -> Vec<Vec<(u32, Posting)>> {
    // Each worker takes a contiguous id range of about equal bytes, so its lists are ascending and
    // joining the workers' lists in order needs no sort.
    let threads = std::thread::available_parallelism().map_or(1, std::num::NonZero::get);
    let per_range = files.iter().map(weight).sum::<u64>() / threads as u64 + 1;
    let mut ranges = vec![0];
    let mut acc = 0;
    for (i, f) in files.iter().enumerate() {
        acc += weight(f);
        if acc >= per_range {
            ranges.push(i + 1);
            acc = 0;
        }
    }
    ranges.push(files.len());

    let parts: Vec<_> = std::thread::scope(|scope| {
        let files = &*files;
        let index_range = |range: Range<usize>| {
            let mut postings = Postings::default();
            let mut flags = Vec::new();
            let mut grams = Grams {
                seen: vec![0; (NON_ASCII as usize >> 6) + 1],
                found: Vec::new(),
                raw: Vec::new(),
                folded: Vec::new(),
            };
            for id in range {
                // What cannot be read now is for the search to report.
                let flag = match files[id].stamp.size {
                    0..=MAX_INDEXED => grams.read(&root.join(&files[id].path)).unwrap_or(FLAG_ALWAYS),
                    _ => FLAG_ALWAYS,
                };
                if flag != 0 {
                    flags.push((id, flag));
                }
                let id = u32::try_from(id).expect("build checked the file count");
                for gram in grams.found.drain(..) {
                    grams.seen[(gram >> 6) as usize] = 0;
                    let posting = postings.entry(gram).or_default();
                    push_varint(&mut posting.data, id - posting.last);
                    posting.last = id;
                }
            }
            let mut postings: Vec<_> = postings.into_iter().collect();
            postings.sort_unstable_by_key(|(gram, _)| *gram);
            (postings, flags)
        };
        let workers: Vec<_> =
            ranges.windows(2).map(|range| scope.spawn(move || index_range(range[0]..range[1]))).collect();
        workers.into_iter().map(|w| w.join().expect("index worker panicked")).collect()
    });

    for (id, flag) in parts.iter().flat_map(|(_, flags)| flags) {
        files[*id].flags |= flag;
    }
    parts.into_iter().map(|(postings, _)| postings).collect()
}

/// Joins the `lists` of `build_postings` into one posting list per trigram.
pub(super) fn join_postings(
    lists: &[Vec<(u32, Posting)>],
    mut write: impl FnMut(u32, &[u8]) -> io::Result<()>,
) -> io::Result<()> {
    let mut rest: Vec<&[(u32, Posting)]> = lists.iter().map(Vec::as_slice).collect();
    let mut joined = Vec::new();
    while let Some(gram) = rest.iter().filter_map(|list| Some(list.first()?.0)).min() {
        joined.clear();
        let mut last = 0;
        for list in &mut rest {
            let Some(((_, part), tail)) = list.split_first().filter(|((first, _), _)| *first == gram) else { continue };
            // The first id of a range is absolute; rebase it on the last id of the range before it.
            let mut pos = 0;
            let first = read_varint(&part.data, &mut pos).ok_or_else(|| invalid("empty posting list"))?;
            push_varint(&mut joined, first - last);
            joined.extend_from_slice(&part.data[pos..]);
            last = part.last;
            *list = tail;
        }
        write(gram, &joined)?;
    }
    Ok(())
}

/// The dict blocks that one query has read.
type Cache = HashMap<usize, Vec<u8>>;

/// Where the posting list of `gram` is.
struct Place {
    gram: u32,
    len: u32,
    offset: u64,
    sum: u32,
}

impl Place {
    fn read(entry: &[u8; DICT_ENTRY]) -> io::Result<Self> {
        let mut r = Reader(entry);
        Ok(Self { gram: r.u32()?, len: r.u32()?, offset: r.u64()?, sum: r.u32()? })
    }
}

impl Index {
    /// Where the posting list of `gram` is, or `None` when no file has it.
    fn place(&self, gram: u32, cache: &mut Cache) -> io::Result<Option<Place>> {
        let Some(block) = self.top.partition_point(|(first, _)| *first <= gram).checked_sub(1) else {
            return Ok(None);
        };
        if let hash_map::Entry::Vacant(vacant) = cache.entry(block) {
            vacant.insert(self.read_dict(block)?);
        }
        let entries = cache[&block].as_chunks::<DICT_ENTRY>().0;
        let key = |entry: &[u8; DICT_ENTRY]| u32::from_le_bytes([entry[0], entry[1], entry[2], entry[3]]);
        let Ok(found) = entries.binary_search_by_key(&gram, key) else { return Ok(None) };
        Place::read(&entries[found]).map(Some)
    }

    fn read_dict(&self, block: usize) -> io::Result<Vec<u8>> {
        let start = block * BLOCK;
        let len = BLOCK.min(self.dict_entries - start) * DICT_ENTRY;
        let dict = read_range(&self.file, self.dict_off + (start * DICT_ENTRY) as u64, len as u64, self.state.size)?;
        if checksum(block as u64, &dict) == self.top[block].1 {
            Ok(dict)
        } else {
            Err(invalid("damaged index dictionary"))
        }
    }

    /// Reads everything that a query reads only when it needs it.
    pub(super) fn check(&self) -> io::Result<()> {
        (0..self.blocks.len()).try_for_each(|block| self.read_block(block).map(drop))?;
        self.check_postings()
    }

    pub(super) fn check_postings(&self) -> io::Result<()> {
        for block in 0..self.top.len() {
            for entry in self.read_dict(block)?.as_chunks().0 {
                self.posting(&Place::read(entry)?, Some(Vec::new()))?;
            }
        }
        Ok(())
    }

    /// The file ids at `place`, ascending, or the ones of `among` that are there too: a list can be long and leave little.
    fn posting(&self, place: &Place, among: Option<Vec<u32>>) -> io::Result<Vec<u32>> {
        let at = self.post_off.saturating_add(place.offset);
        let data = read_range(&self.file, at, u64::from(place.len), self.dict_off)?;
        if posting_sum(place.gram, &data) != place.sum {
            return Err(invalid("damaged index posting"));
        }
        let (mut pos, mut last) = (0, None::<u32>);
        let mut next = || -> io::Result<Option<u32>> {
            if pos == data.len() {
                return Ok(None);
            }
            let id = read_varint(&data, &mut pos)
                .and_then(|delta| last.map_or(Some(delta), |last| last.checked_add(delta)))
                .filter(|id| *id < self.len && last.is_none_or(|last| last < *id));
            last = id;
            id.map(Some).ok_or_else(|| invalid("damaged index posting"))
        };
        let mut ids = Vec::new();
        if let Some(among) = among {
            let mut id = next()?;
            for wanted in among {
                while id.is_some_and(|id| id < wanted) {
                    id = next()?;
                }
                if id == Some(wanted) {
                    ids.push(wanted);
                }
            }
        } else {
            while let Some(id) = next()? {
                ids.push(id);
            }
        }
        Ok(ids)
    }

    /// Files that can satisfy `query`, ascending. `None` means "every file".
    pub fn candidates(&self, query: &LitQuery) -> io::Result<Option<Vec<u32>>> {
        self.matching(query, &mut Cache::default())
    }

    fn matching(&self, query: &LitQuery, cache: &mut Cache) -> io::Result<Option<Vec<u32>>> {
        match query {
            LitQuery::All => Ok(None),
            LitQuery::Lit(literal) => self.with_grams(literal.windows(3).map(trigram).collect(), cache),
            LitQuery::NonAscii => self.with_grams(vec![NON_ASCII], cache),
            LitQuery::And(queries) => {
                let mut ids: Option<Vec<u32>> = None;
                for query in queries {
                    if ids.as_ref().is_some_and(Vec::is_empty) {
                        break;
                    }
                    ids = match (ids, self.matching(query, cache)?) {
                        (Some(ids), Some(more)) => Some(intersect(ids, &more)),
                        (ids, more) => ids.or(more),
                    };
                }
                Ok(ids)
            }
            // An empty `Or` is a regex that cannot match: no candidates, not "every file".
            LitQuery::Or(queries) => {
                let mut ids = Vec::new();
                for query in queries {
                    let Some(more) = self.matching(query, cache)? else { return Ok(None) };
                    ids.extend(more);
                }
                ids.sort_unstable();
                ids.dedup();
                Ok(Some(ids))
            }
        }
    }

    /// Files that have all `grams`. `None` means "every file": a literal under three bytes has no trigram.
    fn with_grams(&self, mut grams: Vec<u32>, cache: &mut Cache) -> io::Result<Option<Vec<u32>>> {
        grams.sort_unstable();
        grams.dedup();
        let mut places = Vec::new();
        for gram in grams {
            let Some(place) = self.place(gram, cache)? else { return Ok(Some(Vec::new())) };
            places.push(place);
        }
        places.sort_unstable_by_key(|place| place.len);
        let mut ids: Option<Vec<u32>> = None;
        for place in &places {
            if ids.as_ref().is_some_and(Vec::is_empty) {
                break;
            }
            ids = Some(self.posting(place, ids)?);
        }
        Ok(ids)
    }
}
/// The ids in both ascending lists.
fn intersect(mut ids: Vec<u32>, other: &[u32]) -> Vec<u32> {
    let mut other = other.iter().peekable();
    ids.retain(|id| {
        while other.next_if(|o| *o < id).is_some() {}
        other.peek() == Some(&id)
    });
    ids
}
