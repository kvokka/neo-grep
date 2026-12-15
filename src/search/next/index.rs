//! What a query runs on: the current files in the order of their paths. A file comes from the index on disk when it is
//! unchanged, and is encoded in memory otherwise, which is the only source when there is no index.

use std::collections::HashMap;
use std::fs::File as DiskFile;
use std::io;
use std::os::unix::fs::FileExt;
use std::path::{Path, PathBuf};

use super::encode::{Encoded, MAX_FILE_BYTES, clean, encode};
use super::rank::Query;
use super::segment::{Chunk, Outline, Segment};
use super::store::Store;
use super::walk::{Found, Rules};
use crate::index::{Stamp, invalid, now_ns, spawn_build};
use crate::scope::trace;

/// More changed bytes than this are worth a rebuild: they are encoded again on every query.
const MAX_OVERLAY_BYTES: u64 = 256 << 10;
/// A rebuild for changed files waits until the index is this old: it writes the whole index.
const MIN_AGE_NS: u64 = 30_000_000_000;

pub struct Index {
    /// The ones with text.
    pub files: Vec<File>,
    pub segments: Vec<Segment>,
    pub root: PathBuf,
}

pub struct File {
    /// Relative to the searched directory, with `/`.
    pub path: String,
    /// The number of the segment that has it.
    pub segment: usize,
    pub encoded: Encoded,
    pub stamp: Stamp,
    /// Whether the segment describes the file as it was at `stamp`, and not as it is now.
    pub is_stored: bool,
}

impl Index {
    /// Everything in memory.
    pub fn in_memory(rules: &Rules) -> io::Result<Self> {
        let found = rules.walk()?;
        let (segments, places) = encode(rules, &found.iter().collect::<Vec<_>>());
        Ok(Self::new(rules, found, places, segments))
    }

    /// From the index on disk, with the files that have changed since in memory. `None` when there is no index.
    pub fn load(rules: &Rules, query: &Query) -> io::Result<Option<Self>> {
        // The freshness check waits for the kernel and needs nothing from this index, so both run at once.
        let (listed, store) = std::thread::scope(|scope| {
            let listed = scope.spawn(|| rules.list());
            let read = || {
                let store = Store::open(rules)?;
                if let Some(store) = &store {
                    trace("open the semantic index");
                    // The index keeps what it has read for the search.
                    for (term, _) in query.terms(&HashMap::new()) {
                        store.segment.lists(&term)?;
                    }
                    trace("read the semantic index");
                }
                Ok::<_, io::Error>(store)
            };
            let store = read();
            (listed.join().expect("the freshness check panicked"), store)
        });
        let Some(store) = store? else { return Ok(None) };
        trace("wait for the list of files");
        // Without a text index, then and now, a rebuild changes nothing.
        let in_doubt = listed.is_none() && (store.was_listed || rules.has_text_index());
        let found = listed.map_or_else(
            || {
                trace("walk: the text index has no list");
                rules.walk()
            },
            Ok,
        )?;

        let reused = store.reusable(&found);
        let missing: Vec<&Found> = found.iter().zip(&reused).filter(|(_, r)| r.is_none()).map(|(f, _)| f).collect();
        let overlay: u64 = missing.iter().map(|file| file.stamp.size.min(MAX_FILE_BYTES)).sum();
        if (in_doubt || overlay > MAX_OVERLAY_BYTES) && now_ns().saturating_sub(store.built) > MIN_AGE_NS {
            spawn_build(&rules.repo, Some(&rules.root));
        }
        let (mut segments, made) = encode(rules, &missing);
        let what = format!("chunk {} files", missing.len());
        let mut made = made.into_iter();
        let places = reused.iter().map(|record| match record {
            Some(record) => Some((0, store.records[*record].encoded)),
            None => made.next().flatten().map(|(segment, encoded)| (segment + 1, encoded)),
        });
        let places = places.collect();
        segments.insert(0, store.segment);
        let mut index = Self::new(rules, found, places, segments);
        for file in index.files.iter_mut().filter(|file| file.segment == 0) {
            file.is_stored = true;
        }
        trace(&what);
        Ok(Some(index))
    }

    fn new(rules: &Rules, found: Vec<Found>, places: Vec<Option<(usize, Encoded)>>, segments: Vec<Segment>) -> Self {
        let files = found.into_iter().zip(places).filter_map(|(file, place)| {
            let (segment, encoded) = place.filter(|(_, encoded)| encoded.count > 0)?;
            Some(File { path: file.path, segment, encoded, stamp: file.stamp, is_stored: false })
        });
        Self { files: files.collect(), segments, root: rules.root.clone() }
    }

    pub fn outline(&self, file: usize) -> io::Result<Outline> {
        let file = &self.files[file];
        self.segments[file.segment].outline(&file.encoded.outline)
    }
}

/// The text of a chunk of `file`, which is below `root`.
pub fn text(root: &Path, file: &File, chunk: &Chunk) -> io::Result<String> {
    let read = || {
        let on_disk = DiskFile::open(root.join(&file.path))?;
        if file.is_stored && Stamp::new(on_disk.metadata())? != file.stamp {
            return Err(invalid("a file changed during the search"));
        }
        let mut bytes = vec![0; (chunk.end - chunk.start) as usize];
        on_disk.read_exact_at(&mut bytes, u64::from(chunk.start))?;
        Ok(clean(bytes))
    };
    // Without an index there is nothing to fall back to: a file that has just changed shows nothing.
    if file.is_stored { read() } else { Ok(read().unwrap_or_default()) }
}
