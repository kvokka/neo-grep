//! What a query runs on: the current files in the order of their paths. A file comes from the index on disk when it is
//! unchanged, and is encoded in memory otherwise, which is the only source when there is no index.

use std::cmp::Ordering;
use std::collections::HashMap;
use std::fs::File as DiskFile;
use std::io;
use std::os::unix::fs::FileExt;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;

use super::encode::{Encoded, MAX_FILE_BYTES, clean, definer_terms, encode};
use super::rank::Totals;
use super::segment::{Chunk, Outline, Segment};
use super::store::{Store, store_path};
use super::walk::{Found, List, Listed, Rules};
use crate::index::{Stamp, invalid, now_ns};
use crate::scope::trace;

/// More changed bytes than this are worth a rebuild: they are encoded again on every query.
const MAX_OVERLAY_BYTES: u64 = 256 << 10;
/// A rebuild for changed files waits until the index is this old: it writes the whole index.
const MIN_AGE_NS: u64 = 30_000_000_000;

pub struct Index {
    /// In the order of their paths.
    pub files: Vec<File>,
    pub segments: Vec<Segment>,
    /// How many files that a segment has in `definers` for a term are no longer as it says.
    pub gone: HashMap<String, usize>,
    pub root: PathBuf,
    /// Set by the first query.
    pub totals: OnceLock<Totals>,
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
    fn new(rules: &Rules, files: Vec<File>, segments: Vec<Segment>) -> Self {
        Self { files, segments, gone: HashMap::new(), root: rules.root.clone(), totals: OnceLock::new() }
    }

    /// Everything in memory.
    pub fn in_memory(rules: &Rules) -> io::Result<Self> {
        let found = rules.walk()?;
        let (segments, places) = encode(rules, &found.iter().collect::<Vec<_>>());
        let mut index = Self::new(rules, Vec::new(), Vec::new());
        index.replace(found, &vec![None; places.len()], segments, places)?;
        Ok(index)
    }

    /// Runs `work` on the index on disk, with the files that have changed since in memory. `None` when there is no
    /// index. `kept` is what the last call in this process has left. `warm_up` can read ahead from a segment.
    pub fn with_stored<T>(
        rules: &Rules,
        kept: &mut Kept,
        warm_up: impl Fn(&Segment) + Sync,
        work: impl Fn(&Self) -> io::Result<T>,
    ) -> io::Result<Option<T>> {
        let Kept { text, opened } = kept;
        // Taken out: after an error the next call starts anew.
        let last = opened.take().filter(|last| last.is_at(&store_path(rules)));
        if last.as_ref().is_none_or(|last| !last.is_settled) {
            text.forget_last();
        }
        std::thread::scope(|scope| {
            // The freshness check takes as long as a search. Most often nothing has changed, so both run at once.
            let listed = scope.spawn(|| rules.list(text));
            let Some(mut current) = last.map_or_else(|| Opened::new(rules, &warm_up), |last| Ok(Some(last)))? else {
                return Ok(None);
            };
            trace("open the semantic index");
            let mut result = work(&current.index);
            trace("read the semantic index");
            let listed = listed.join().expect("the freshness check panicked");
            trace("wait for the list of files");
            let in_doubt = listed.is_none();
            let found = match listed {
                Some(List::Same) => None,
                Some(List::Files(found)) => Some(found),
                None => {
                    trace("walk: the text index has no list");
                    Some(rules.walk()?)
                }
            };

            if let Some(found) = found.filter(|found| !current.describes(found)) {
                if current.index.segments.len() > 1 {
                    // It has the changed files of the last call. Those of this one go on top of the index as it is on disk.
                    let Some(stored) = Opened::new(rules, &warm_up)? else { return Ok(None) };
                    current = stored;
                }
                current.update(rules, found)?;
                trace("encode files");
                result = work(&current.index);
                // For the next call it is as with the index on disk: they can have changed since.
                current.index.files.iter_mut().for_each(|file| file.is_stored = true);
            }
            if (in_doubt || current.overlay > MAX_OVERLAY_BYTES) && now_ns().saturating_sub(current.built) > MIN_AGE_NS
            {
                rules.spawn_build();
            }
            current.index.segments.iter().for_each(Segment::forget);
            *opened = Some(current);
            result.map(Some)
        })
    }

    /// Makes `found` the list of files. The ones that are not `reused` are in `segments`.
    fn replace(
        &mut self,
        found: Vec<Found>,
        reused: &[Option<usize>],
        segments: Vec<Segment>,
        places: Vec<Option<(usize, Encoded)>>,
    ) -> io::Result<()> {
        let mut is_gone = vec![true; self.files.len()];
        for &file in reused.iter().flatten() {
            is_gone[file] = false;
        }
        for file in (0..self.files.len()).filter(|&file| is_gone[file]) {
            // A file without chunks is in no list.
            if self.files[file].encoded.count > 0 {
                for term in definer_terms(&self.files[file].path, &self.outline(file)?) {
                    *self.gone.entry(term).or_default() += 1;
                }
            }
        }
        let mut places = places.into_iter();
        let files = found.into_iter().zip(reused).filter_map(|(Found { path, stamp }, reused)| {
            let (segment, encoded, is_stored) = match reused {
                Some(file) => (0, self.files[*file].encoded, true),
                None => places.next().flatten().map(|(i, encoded)| (self.segments.len() + i, encoded, false))?,
            };
            Some(File { path: path.into_owned(), segment, encoded, stamp, is_stored })
        });
        self.files = files.collect();
        self.segments.extend(segments);
        self.totals = OnceLock::new();
        Ok(())
    }

    pub fn outline(&self, file: usize) -> io::Result<Outline> {
        let file = &self.files[file];
        self.segments[file.segment].outline(&file.encoded.outline)
    }
}

/// What a process that answers many queries keeps of a directory between them. Every query compares it with the disk.
#[derive(Default)]
pub struct Kept {
    text: Listed,
    opened: Option<Opened>,
}

/// The index of `ng search` on disk with the files that have changed since.
struct Opened {
    index: Index,
    /// Of the index on disk.
    state: Stamp,
    built: u64,
    /// The time before the files that have changed were read.
    updated: u64,
    /// The size of these files.
    overlay: u64,
    /// Whether `index` is right for as long as the list of files stays the same.
    is_settled: bool,
}

impl Opened {
    fn new(rules: &Rules, warm_up: impl Fn(&Segment) + Sync) -> io::Result<Option<Self>> {
        Ok(Store::open(rules, &warm_up)?.map(|Store { state, segment, built, files }| Self {
            index: Index::new(rules, files, vec![segment]),
            state,
            built,
            updated: built,
            overlay: 0,
            is_settled: false,
        }))
    }

    /// Whether the index on disk is still the one at `path`.
    fn is_at(&self, path: &Path) -> bool {
        Stamp::lstat(path).is_ok_and(|now| now == self.state)
    }

    /// Whether a later change of the file can have left the same stamp.
    fn is_racy(&self, file: &File) -> bool {
        file.stamp.is_racy(if file.segment == 0 { self.built } else { self.updated })
    }

    /// Whether `found` are the files in here, in the same state.
    fn describes(&mut self, found: &[Found]) -> bool {
        let same = |(file, found): (&File, &Found)| {
            file.stamp == found.stamp && file.path == found.path && !self.is_racy(file)
        };
        self.is_settled = self.index.files.len() == found.len() && self.index.files.iter().zip(found).all(same);
        self.is_settled
    }

    /// Makes `found` the files in here. Only for the index as it is on disk.
    fn update(&mut self, rules: &Rules, found: Vec<Found>) -> io::Result<()> {
        self.updated = now_ns();
        let reused = reusable(&self.index.files, &found, self.built);
        let missing: Vec<&Found> = found.iter().zip(&reused).filter(|(_, r)| r.is_none()).map(|(f, _)| f).collect();
        trace(&format!("chunk {} files", missing.len()));
        let (segments, places) = encode(rules, &missing);
        self.index.replace(found, &reused, segments, places)?;
        let files = &self.index.files;
        self.overlay = files.iter().filter(|f| f.segment > 0).map(|f| f.stamp.size.min(MAX_FILE_BYTES)).sum();
        // One that could not be read is missing here, and the next call tries again.
        self.is_settled = files.len() == reused.len() && !files.iter().any(|file| self.is_racy(file));
        Ok(())
    }
}

/// For every file of `found` the one of `files` that still describes it. Both are in the order of the paths.
pub fn reusable(files: &[File], found: &[Found], built: u64) -> Vec<Option<usize>> {
    let mut next = 0;
    let mut place_of = |wanted: &Found| {
        while let Some(file) = files.get(next) {
            match file.path.as_str().cmp(&wanted.path) {
                Ordering::Less => next += 1,
                Ordering::Equal => return (file.stamp == wanted.stamp && !file.stamp.is_racy(built)).then_some(next),
                Ordering::Greater => break,
            }
        }
        None
    };
    found.iter().map(&mut place_of).collect()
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
