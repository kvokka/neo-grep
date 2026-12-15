//! What a query runs on: the current files in the order of their paths. A file comes from the index on disk when it is
//! unchanged, and is encoded in memory otherwise, which is the only source when there is no index.

use std::cmp::Ordering;
use std::collections::HashMap;
use std::fs::File as DiskFile;
use std::io;
use std::os::unix::fs::FileExt;
use std::path::{Path, PathBuf};

use super::encode::{Encoded, MAX_FILE_BYTES, clean, definer_terms, encode};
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
    /// In the order of their paths.
    pub files: Vec<File>,
    pub segments: Vec<Segment>,
    /// How many files that a segment has in `definers` for a term are no longer as it says.
    pub gone: HashMap<String, usize>,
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
        let mut index =
            Self { files: Vec::new(), segments: Vec::new(), gone: HashMap::new(), root: rules.root.clone() };
        index.replace(found, &vec![None; places.len()], segments, places)?;
        Ok(index)
    }

    /// Runs `work` on the index on disk, with the files that have changed since in memory. `None` when there is no
    /// index.
    pub fn with_stored<T>(rules: &Rules, work: impl Fn(&Self) -> io::Result<T>) -> io::Result<Option<T>> {
        std::thread::scope(|scope| {
            // The freshness check takes as long as a search. Most often nothing has changed, so both run at once.
            let listed = scope.spawn(|| rules.list());
            let Some(Store { segment, built, files }) = Store::open(rules)? else { return Ok(None) };
            trace("open the semantic index");
            let mut index = Self { files, segments: vec![segment], gone: HashMap::new(), root: rules.root.clone() };
            let result = work(&index);
            trace("read the semantic index");
            let listed = listed.join().expect("the freshness check panicked");
            trace("wait for the list of files");
            let in_doubt = listed.is_none();
            let found = listed.map_or_else(
                || {
                    trace("walk: the text index has no list");
                    rules.walk()
                },
                Ok,
            )?;

            let reused = reusable(&index.files, &found, built);
            let missing: Vec<&Found> = found.iter().zip(&reused).filter(|(_, r)| r.is_none()).map(|(f, _)| f).collect();
            let overlay: u64 = missing.iter().map(|file| file.stamp.size.min(MAX_FILE_BYTES)).sum();
            if (in_doubt || overlay > MAX_OVERLAY_BYTES) && now_ns().saturating_sub(built) > MIN_AGE_NS {
                spawn_build(&rules.repo, Some(&rules.root));
            }
            trace(&format!("chunk {} files", missing.len()));
            let result = if missing.is_empty() && found.len() == index.files.len() {
                result
            } else {
                let (segments, places) = encode(rules, &missing);
                index.replace(found, &reused, segments, places)?;
                trace("encode files");
                work(&index)
            };
            // Not freed: the process is about to end.
            std::mem::forget(index);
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
            Some(File { path, segment, encoded, stamp, is_stored })
        });
        self.files = files.collect();
        self.segments.extend(segments);
        Ok(())
    }

    pub fn outline(&self, file: usize) -> io::Result<Outline> {
        let file = &self.files[file];
        self.segments[file.segment].outline(&file.encoded.outline)
    }
}

/// For every file of `found` the one of `files` that still describes it. Both are in the order of the paths.
pub fn reusable(files: &[File], found: &[Found], built: u64) -> Vec<Option<usize>> {
    let mut next = 0;
    let mut place_of = |wanted: &Found| {
        while let Some(file) = files.get(next) {
            match file.path.cmp(&wanted.path) {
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
