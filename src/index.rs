//! The on-disk index: a file table to check freshness with `stat` alone, and trigram postings to pick the candidate
//! files of an exact search.
//!
//! What is in hidden directories has an index of its own next to the first, in the same format and built on demand, and
//! so has what is in ignored ones: only a query with `--hidden` or `--no-ignore` pays for it. See `Part`.
//!
//! Layout of an index file (little endian):
//! header | file, file-block, dir, pruned-dir and rule-file tables, each one as rows of a fixed width and then the
//! paths | postings | dict top (first trigram and checksum of every block) | dict.
//! Only the header, the tables but the first, and the dict top are read on open, the header with a checksum of its own:
//! a length in it decides how much memory the others get. The rest is fetched with `read_at`
//! (experiments/006: reading a whole 64 MB index costs more than the whole query budget). A query passes over the file
//! table a block at a time: whole, it was a third of the memory of most queries (experiments/038). Every part carries a
//! checksum that is verified when the part is read: a damaged index must not hide a match.

// `build` checks the number of files against u32; the format bounds the rest.
#![allow(clippy::cast_possible_truncation)]

use std::borrow::Cow;
use std::collections::HashSet;
use std::collections::hash_map::{self, HashMap};
use std::ffi::OsStr;
use std::fs::{File, Metadata, TryLockError};
use std::hash::{BuildHasherDefault, Hasher};
use std::io::{self, Read, Write};
use std::ops::Range;
use std::os::unix::fs::{FileExt, MetadataExt, OpenOptionsExt};
use std::path::{Path, PathBuf};
use std::sync::{Mutex, OnceLock, PoisonError};

use ignore::{WalkBuilder, WalkState};

use crate::litquery::{LitQuery, fold};
use crate::scope::{base_walker, is_below, trace};

const MAGIC: [u8; 8] = *b"ngidx009";
/// Magic, the rows and the path bytes of each table, dict entries, posting bytes, build time, the checksum of what is read
/// on open, the checksum of the header.
const HEADER_LEN: usize = 8 + 8 * 15;
/// Table row: device, inode, change time, modification time, size, all u64, then kind u8, flags u8 and the end of the
/// path in the path bytes u32.
const ROW: usize = 8 * 5 + 2 + 4;
/// Dict entries per block, and rows of the file table.
const BLOCK: usize = 256;
/// Dict entry: trigram u32, posting bytes u32, posting offset u64, posting checksum u32.
const DICT_ENTRY: usize = 20;
/// Top entry: first trigram of a block u32, checksum of the block u64.
const TOP_ENTRY: usize = 12;
/// In place of a trigram, for the files with a byte outside of ASCII.
const NON_ASCII: u32 = 1 << 24;
/// A file modified this close to the build can change again inside the same timestamp tick, so it stays dirty.
/// shortcut: the clock of a network file system must agree with ours within this, probe its clock when one does not.
const RACY_NS: u64 = 2_000_000_000;
/// The same for the change time, which no program can set: the kernel writes it with a tick of at most 10 ms. A longer
/// time would only make a tree dirty for no reason.
const TICK_NS: u64 = 20_000_000;
/// A larger file is not read into memory for the index, and is searched on every query that covers it.
const MAX_INDEXED: u64 = 256 << 20;

/// What a file counts at most when the threads of a build share the work.
const MAX_WEIGHT: u64 = 4 << 20;
/// With more than this in the ignored directories they get no index. A `node_modules` fits, data sets and what compilers
/// leave can take minutes: 180 s of CPU time and 674 MB for 490,000 files.
/// shortcut: `-u` is as slow as ripgrep in such a repository, let the user ask for the index when one needs it.
const MAX_IGNORED_FILES: usize = 100_000;
const MAX_IGNORED_BYTES: u64 = 1 << 30;

/// Searched on every query: its content is not what the trigrams describe (UTF-16 is transcoded before search).
const FLAG_ALWAYS: u8 = 1;
/// The filters skip the file because it is hidden, also when the search starts in its directory. A matching type or glob
/// brings it back.
pub const FLAG_HIDDEN: u8 = 2;
/// An ignore rule skips the file. Only a matching glob brings it back.
pub const FLAG_IGNORED: u8 = 4;
/// Has a NUL byte, and the trigrams cover only what is before it.
const FLAG_BINARY: u8 = 8;

/// What in a directory can change the file list. The position is the bit in the flags of the directory.
const RULE_INPUTS: [&str; 5] = [".gitignore", ".ignore", ".rgignore", ".git", ".jj"];
const IGNORE_FILES: [&str; 3] = [RULE_INPUTS[0], RULE_INPUTS[1], RULE_INPUTS[2]];
const RULES_MASK: u8 = 0x1f;
const DIR_GIT: u8 = 1 << 3;
/// An ignore file of this directory has an invalid line. ripgrep reports that, with exit code 2, when it starts below.
const DIR_BAD_RULE: u8 = 1 << 5;
/// The filters skip this directory because it is hidden, unless the search starts there.
const DIR_HIDDEN: u8 = 1 << 7;
/// Marks git's global excludes file in the rule table.
const RULE_GLOBAL: u8 = 1;
/// Marks an ignore file that matters only to what is below its directory.
const RULE_LOCAL: u8 = 2;

const KIND_FILE: u8 = 1;
const KIND_DIR: u8 = 2;
const KIND_OTHER: u8 = 3;

/// The identity and the state of a path. The default value, with kind 0, means that there is nothing at the path.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Stamp {
    kind: u8,
    dev: u64,
    ino: u64,
    ctime: u64,
    mtime: u64,
    pub size: u64,
}

impl Stamp {
    pub fn new(meta: io::Result<Metadata>) -> io::Result<Self> {
        let meta = match meta {
            Ok(meta) => meta,
            Err(err) if matches!(err.kind(), io::ErrorKind::NotFound | io::ErrorKind::NotADirectory) => {
                return Ok(Self::default());
            }
            Err(err) => return Err(err),
        };
        let kind = match meta.file_type() {
            t if t.is_file() => KIND_FILE,
            t if t.is_dir() => KIND_DIR,
            _ => KIND_OTHER,
        };
        let ns = |s: i64, ns: i64| s.cast_unsigned().wrapping_mul(1_000_000_000).wrapping_add(ns.cast_unsigned());
        Ok(Self {
            kind,
            dev: meta.dev(),
            ino: meta.ino(),
            ctime: ns(meta.ctime(), meta.ctime_nsec()),
            mtime: ns(meta.mtime(), meta.mtime_nsec()),
            size: meta.len(),
        })
    }

    pub fn lstat(path: &Path) -> io::Result<Self> {
        Self::new(std::fs::symlink_metadata(path))
    }

    /// For rule files, which are read through a symlink.
    fn stat(path: &Path) -> io::Result<Self> {
        Self::new(std::fs::metadata(path))
    }

    /// Whether a later change could have left the same stamp.
    pub fn is_racy(&self, built: u64) -> bool {
        self.mtime >= built.saturating_sub(RACY_NS) || self.changed_during(built)
    }

    fn changed_during(&self, built: u64) -> bool {
        self.ctime >= built.saturating_sub(TICK_NS)
    }
}

#[derive(Clone, Debug, PartialEq)]
pub struct Entry<P = String> {
    /// Relative to the index root; absolute for rule files.
    pub path: P,
    pub stamp: Stamp,
    pub flags: u8,
}

impl Entry {
    pub fn write(&self, out: &mut Vec<u8>) {
        let Self { path, stamp, flags } = self;
        write_row(out, stamp, *flags, path.len() as u32);
        out.extend_from_slice(path.as_bytes());
    }
}

fn write_row(out: &mut Vec<u8>, stamp: &Stamp, flags: u8, path: u32) {
    for n in [stamp.dev, stamp.ino, stamp.ctime, stamp.mtime, stamp.size] {
        out.extend_from_slice(&n.to_le_bytes());
    }
    out.extend_from_slice(&[stamp.kind, flags]);
    out.extend_from_slice(&path.to_le_bytes());
}

/// A list of paths with what is known about them, or a part of one, used as it is in the file: one allocation per path
/// would cost more than the rest of a query.
#[derive(Default)]
pub struct Table {
    /// The number of the first row.
    first: u32,
    /// Where its path starts in the paths of the whole list.
    base: usize,
    rows: Vec<u8>,
    paths: String,
}

impl Table {
    fn new(entries: &[Entry]) -> io::Result<Self> {
        let mut table = Self::default();
        for Entry { path, stamp, flags } in entries {
            table.paths.push_str(path);
            let end = u32::try_from(table.paths.len()).map_err(|_| invalid("too many files"))?;
            write_row(&mut table.rows, stamp, *flags, end);
        }
        Ok(table)
    }

    /// The table that names each block of this one by its first path, with the checksum as the size.
    fn blocks(&self) -> io::Result<Self> {
        let entries = (0..self.len()).step_by(BLOCK).map(|first| {
            let rows = &self.rows[first as usize * ROW..];
            let rows = &rows[..rows.len().min(BLOCK * ROW)];
            let start = if first == 0 { 0 } else { self.end(first - 1) };
            let end = self.end(first + (rows.len() / ROW) as u32 - 1);
            let sum = checksum(checksum(u64::from(first), rows), &self.paths.as_bytes()[start..end]);
            Entry { path: self.path(first).to_owned(), stamp: Stamp { size: sum, ..Stamp::default() }, flags: 0 }
        });
        Self::new(&entries.collect::<Vec<_>>())
    }

    /// Reads a table whose size is checked, and advances `at` and `sum` over it.
    fn read(file: &File, at: &mut u64, sum: &mut u64, rows: u64, paths: u64) -> io::Result<Self> {
        let rows = read_section(file, at, sum, rows * ROW as u64)?;
        Self::checked(0, 0, rows, read_section(file, at, sum, paths)?)
    }

    fn checked(first: u32, base: usize, rows: Vec<u8>, paths: Vec<u8>) -> io::Result<Self> {
        let paths = String::from_utf8(paths).map_err(|_| invalid("path is not UTF-8"))?;
        let table = Self { first, base, rows, paths };
        let mut end = 0;
        for id in table.ids() {
            let start = std::mem::replace(&mut end, table.end(id).wrapping_sub(base));
            if table.paths.get(start..end).is_none() {
                return Err(invalid("wrong index tables"));
            }
        }
        if end == table.paths.len() { Ok(table) } else { Err(invalid("wrong index tables")) }
    }

    /// `build` and `open` check that it fits.
    pub fn len(&self) -> u32 {
        (self.rows.len() / ROW) as u32
    }

    fn ids(&self) -> Range<u32> {
        self.first..self.first + self.len()
    }

    fn row(&self, id: u32) -> &[u8; ROW] {
        &self.rows.as_chunks().0[(id - self.first) as usize]
    }

    fn end(&self, id: u32) -> usize {
        let [.., a, b, c, d] = *self.row(id);
        u32::from_le_bytes([a, b, c, d]) as usize
    }

    pub fn path(&self, id: u32) -> &str {
        let start = if id == self.first { self.base } else { self.end(id - 1) };
        &self.paths[start - self.base..self.end(id) - self.base]
    }

    pub fn flags(&self, id: u32) -> u8 {
        self.row(id)[41]
    }

    pub fn stamp(&self, id: u32) -> Stamp {
        let (numbers, rest) = self.row(id).as_chunks();
        let [dev, ino, ctime, mtime, size] = std::array::from_fn(|n| u64::from_le_bytes(numbers[n]));
        Stamp { kind: rest[0], dev, ino, ctime, mtime, size }
    }

    pub fn get(&self, id: u32) -> Option<Entry<&str>> {
        self.ids().contains(&id).then(|| Entry { path: self.path(id), stamp: self.stamp(id), flags: self.flags(id) })
    }

    pub fn iter(&self) -> impl Iterator<Item = Entry<&str>> {
        self.ids().filter_map(|id| self.get(id))
    }

    /// The first row for which `is_before` is false, in a table that is sorted by path.
    fn partition_point(&self, is_before: impl Fn(&str) -> bool) -> u32 {
        let Range { start: mut low, end: mut high } = self.ids();
        while low < high {
            let mid = u32::midpoint(low, high);
            if is_before(self.path(mid)) { low = mid + 1 } else { high = mid }
        }
        low
    }

    pub fn position(&self, path: &str) -> Option<u32> {
        let at = self.partition_point(|other| other < path);
        (self.ids().contains(&at) && self.path(at) == path).then_some(at)
    }

    /// What is inside the directory `dir`, at any depth.
    pub fn below(&self, dir: &str) -> Range<u32> {
        if dir.is_empty() {
            return self.ids();
        }
        let (start, end) = (format!("{dir}/"), format!("{dir}0")); // `0` comes right after the slash
        self.partition_point(|path| path < &*start)..self.partition_point(|path| path < &*end)
    }
}

/// Passes over the files of an index and holds one block of them.
pub struct Files<'a> {
    index: &'a Index,
    block: Table,
}

impl Files<'_> {
    /// The part of the file table that has the row `id`.
    pub fn at(&mut self, id: u32) -> io::Result<&Table> {
        if self.index.files.ids().contains(&id) {
            return Ok(&self.index.files);
        }
        if !self.block.ids().contains(&id) {
            self.block = self.index.read_block(id / BLOCK as u32)?;
        }
        Ok(&self.block)
    }
}

/// Reads the `len` bytes at `at`, which must end before `end`. The numbers can come from a damaged file, so a lack of
/// memory is an error here and does not end the process.
pub fn read_range(file: &File, at: u64, len: u64, end: u64) -> io::Result<Vec<u8>> {
    if at.checked_add(len).is_none_or(|last| last > end) {
        return Err(invalid("a range outside of the index"));
    }
    let len = usize::try_from(len).map_err(io::Error::other)?;
    let mut data = Vec::new();
    data.try_reserve_exact(len)?;
    data.resize(len, 0);
    file.read_exact_at(&mut data, at)?;
    Ok(data)
}

/// Reads the next `len` bytes, a range that is inside of the file.
fn read_section(file: &File, at: &mut u64, sum: &mut u64, len: u64) -> io::Result<Vec<u8>> {
    let data = read_range(file, *at, len, *at + len)?;
    *at += len;
    *sum = checksum(*sum, &data);
    Ok(data)
}

/// The current directory as a prefix of the paths below it, if it is in `root`.
fn here(root: &Path) -> Option<String> {
    let cwd = std::env::current_dir().ok()?;
    let here = cwd.strip_prefix(root).ok()?.to_str()?;
    Some(if here.is_empty() { String::new() } else { format!("{here}/") })
}

/// Each has an index of its own.
#[derive(Clone, Copy, PartialEq)]
pub enum Part {
    /// The directories that the default filters enter, with all their files.
    Visible,
    /// The directories that are skipped only for their name, and all that no ignore rule skips in them.
    Hidden,
    /// The directories that an ignore rule skips in the other two, with all that is in them.
    Ignored,
}

pub struct Index {
    file: File,
    /// A build replaces the file: one with another stamp is at the path then.
    state: Stamp,
    here: Option<String>,
    root: PathBuf,
    pub part: Part,
    pub built: u64,
    /// The number of files.
    len: u32,
    /// All of them, or empty after `open_lean`: `files()` finds them in both cases.
    pub files: Table,
    /// The first path of each block of the file table, and the checksum in place of a size.
    blocks: Table,
    files_off: u64,
    paths_len: u64,
    pub dirs: Table,
    /// Directories that the default filters skip, the ones that are only hidden with `FLAG_HIDDEN`. Nothing below them
    /// is known.
    pub pruned: Table,
    /// Every file that decides which files are ignored, also when it does not exist.
    rules: Table,
    /// First trigram and checksum of each dict block.
    top: Vec<(u32, u64)>,
    dict_entries: usize,
    dict_off: u64,
    post_off: u64,
}

/// What changed on disk since the index was built.
#[derive(Debug, Default, PartialEq)]
pub struct Delta {
    /// Ids of indexed files that are modified, with their stamp now.
    pub changed: HashMap<u32, Stamp>,
    /// Ids of indexed files that no longer exist or are no longer regular files.
    pub gone: HashSet<u32>,
    /// Files that the index does not know, with their flags.
    pub added: Vec<(String, u8)>,
    /// The skipped directories in the directories that have changed, with their flags.
    pub pruned: Vec<(String, u8)>,
}

/// Whether a file with these flags had no NUL byte, and is not UTF-16.
pub fn is_text(flags: u8) -> bool {
    flags & (FLAG_ALWAYS | FLAG_BINARY) == 0
}

/// Whether the trigrams do not describe all that the search of a file with these flags can find. With `past_nul` that
/// does not stop at a NUL byte, as they do.
pub fn is_unknown(flags: u8, past_nul: bool) -> bool {
    flags & FLAG_ALWAYS != 0 || past_nul && flags & FLAG_BINARY != 0
}

/// The repository root above `dir` (the nearest directory with `.git`), or `dir` itself.
pub fn find_root(dir: &Path) -> PathBuf {
    dir.ancestors().find(|d| d.join(".git").exists()).unwrap_or(dir).to_path_buf()
}

/// Where the index of the hidden directories is, next to the index at `path`.
pub fn hidden_path(path: &Path) -> PathBuf {
    path.with_extension("hidden")
}

/// The same for the ignored directories.
pub fn ignored_path(path: &Path) -> PathBuf {
    path.with_extension("ignored")
}

/// Where the index of `root` lives. `NG_INDEX_DIR` overrides the cache directory.
pub fn index_path(root: &Path) -> PathBuf {
    // Absolute and only once: a build changes the current directory, and the background build runs in another one.
    static DIR: OnceLock<PathBuf> = OnceLock::new();
    let cache = || {
        let home = || PathBuf::from(std::env::var_os("HOME").unwrap_or_default()).join(".cache");
        std::env::var_os("XDG_CACHE_HOME").map_or_else(home, PathBuf::from).join("neo-grep")
    };
    let dir = DIR.get_or_init(|| {
        let dir = std::env::var_os("NG_INDEX_DIR").map_or_else(cache, PathBuf::from);
        std::path::absolute(&dir).unwrap_or(dir)
    });
    // FNV-1a: a stable name for the root that survives Rust upgrades, unlike `DefaultHasher`.
    let hash = root
        .as_os_str()
        .as_encoded_bytes()
        .iter()
        .fold(0xcbf2_9ce4_8422_2325_u64, |h, b| (h ^ u64::from(*b)).wrapping_mul(0x0100_0000_01b3));
    dir.join(format!("{hash:016x}.idx"))
}

// ---------------------------------------------------------------------------------------------------------------
// List

/// What one listing found. Paths are relative to the index root.
#[derive(Default)]
struct Listing {
    /// With `FLAG_HIDDEN` or `FLAG_IGNORED` on what the default filters skip.
    files: Vec<(String, u8)>,
    /// Directories that the default filters enter, with their flags.
    dirs: Vec<(String, u8)>,
    /// `FLAG_HIDDEN` on the ones that no ignore rule skips.
    pruned: Vec<(String, u8)>,
    /// An ignore file above a start directory has an invalid line.
    bad_outer_rule: bool,
    /// The walk fails when there are more.
    max_files: Option<usize>,
}

impl Listing {
    fn sort(&mut self) {
        for table in [&mut self.files, &mut self.dirs, &mut self.pruned] {
            table.sort_unstable();
            table.dedup();
        }
    }
}

fn utf8(path: &Path) -> io::Result<String> {
    // shortcut: a path that is not UTF-8 makes the index unusable for the whole tree, store paths as bytes when a user
    // has one.
    path.to_str().map(str::to_owned).ok_or_else(|| invalid(&format!("path is not UTF-8: {}", path.display())))
}

/// Lists the trees at `starts`, or with `shallow` only the direct children of `starts`. An error means that the result
/// would have a hole.
fn list(root: &Path, starts: &[PathBuf], shallow: bool, part: Part) -> io::Result<Listing> {
    let walker = |starts: &[PathBuf], hidden| {
        let mut walker = base_walker(starts, hidden, part != Part::Ignored);
        if shallow {
            // Most often the few directories that an edit or a git command has changed, not worth a thread per core.
            walker.max_depth(Some(1)).threads((starts.len() / 16 + 1).min(8));
        }
        walker
    };
    let mut listing = Listing::default();
    if part == Part::Ignored {
        listing.max_files = Some(MAX_IGNORED_FILES);
    }
    walk(root, &mut walker(starts, part != Part::Visible), None, &mut listing)?;
    if part == Part::Ignored {
        listing.sort();
        return Ok(listing);
    }
    let dirs: HashSet<PathBuf> = listing.dirs.iter().map(|(dir, _)| root.join(dir)).collect();
    if part == Part::Visible {
        // The same walk with hidden files shows what is skipped only for its name.
        let mut all = Listing::default();
        walk(root, &mut walker(starts, true), Some(&dirs), &mut all)?;
        let visible: HashSet<&str> = listing.files.iter().map(|(path, _)| path.as_str()).collect();
        all.files.retain(|(path, _)| !visible.contains(path.as_str()));
        listing.files.extend(all.files.into_iter().map(|(path, _)| (path, FLAG_HIDDEN)));
        listing.pruned = all.pruned;
    } else {
        // What a search without `--hidden` finds from here, then from the directories that this one skips, and so on.
        let (mut files, mut dirs) = (HashSet::new(), HashSet::new());
        let mut starts = starts.to_vec();
        while !starts.is_empty() {
            let mut visible = Listing::default();
            walk(root, &mut walker(&starts, false), None, &mut visible)?;
            files.extend(visible.files.into_iter().map(|(path, _)| path));
            dirs.extend(visible.dirs.into_iter().map(|(path, _)| path));
            starts.clear();
            for (dir, flags) in listing.dirs.iter_mut().filter(|(dir, _)| !dirs.contains(dir)) {
                if dir.rsplit_once('/').is_some_and(|(above, _)| dirs.contains(above)) {
                    *flags |= DIR_HIDDEN;
                    starts.push(root.join(dir));
                }
            }
            if shallow {
                break;
            }
        }
        for (_, flags) in listing.files.iter_mut().filter(|(path, _)| !files.contains(path)) {
            *flags = FLAG_HIDDEN;
        }
    }

    // What is left in each directory is ignored by a rule.
    let known: HashSet<&str> = listing.files.iter().map(|(path, _)| path.as_str()).collect();
    let only_hidden: HashSet<String> = listing.pruned.iter().map(|(dir, _)| dir.clone()).collect();
    let mut ignored = Vec::new();
    let starts: HashSet<&PathBuf> = starts.iter().collect();
    for (dir, flags) in &mut listing.dirs {
        let path = root.join(&*dir);
        if shallow && !starts.contains(&path) {
            continue;
        }
        for entry in std::fs::read_dir(&path)? {
            let entry = entry?;
            if let Some(bit) = RULE_INPUTS.iter().position(|name| entry.file_name() == *name) {
                *flags |= 1 << bit;
            }
            let (kind, path) = (entry.file_type()?, path.join(entry.file_name()));
            if kind.is_dir() && !dirs.contains(&path) {
                let path = shown(root, &path)?;
                if !only_hidden.contains(&path) {
                    listing.pruned.push((path, 0));
                }
            } else if kind.is_file() {
                let path = shown(root, &path)?;
                if !known.contains(path.as_str()) {
                    ignored.push((path, FLAG_IGNORED));
                }
            }
        }
    }
    listing.files.extend(ignored);
    listing.sort();
    Ok(listing)
}

/// `path` relative to `root`.
fn shown(root: &Path, path: &Path) -> io::Result<String> {
    utf8(path.strip_prefix(root).map_err(|_| invalid("path outside of the root"))?)
}

/// Adds the files and directories that `builder` yields to `listing`. A directory that is not in `enter` is pruned.
fn walk(
    root: &Path,
    builder: &mut WalkBuilder,
    enter: Option<&HashSet<PathBuf>>,
    listing: &mut Listing,
) -> io::Result<()> {
    let found = Mutex::new((listing, Ok(())));
    // Global ignore rules are relative to the current directory. The index answers for the root.
    builder.current_dir(root).build_parallel().run(|| {
        Box::new(|entry| {
            let item = match &entry {
                Ok(entry) => shown(root, entry.path()),
                Err(err) if !err.is_io() => {
                    found.lock().unwrap_or_else(PoisonError::into_inner).0.bad_outer_rule = true;
                    return WalkState::Continue;
                }
                Err(err) => Err(io::Error::other(err.to_string())),
            };
            let mut found = found.lock().unwrap_or_else(PoisonError::into_inner);
            match (item, entry) {
                (Ok(path), Ok(entry)) => match entry.file_type() {
                    Some(kind) if kind.is_dir() && enter.is_some_and(|dirs| !dirs.contains(entry.path())) => {
                        found.0.pruned.push((path, FLAG_HIDDEN));
                        return WalkState::Skip;
                    }
                    Some(kind) if kind.is_dir() => {
                        found.0.dirs.push((path, if entry.error().is_some() { DIR_BAD_RULE } else { 0 }));
                    }
                    Some(kind) if kind.is_file() => {
                        found.0.files.push((path, 0));
                        if found.0.max_files.is_some_and(|max| found.0.files.len() > max) {
                            found.1 = Err(too_large());
                            return WalkState::Quit;
                        }
                    }
                    _ => {}
                },
                (item, _) => {
                    found.1 = item.map(drop);
                    return WalkState::Quit;
                }
            }
            WalkState::Continue
        })
    });
    found.into_inner().unwrap_or_else(PoisonError::into_inner).1
}

/// Git's global excludes file. Empty when there is no place for one.
fn global_excludes() -> PathBuf {
    ignore::gitignore::gitconfig_excludes_path().unwrap_or_default()
}

/// The files that decide which `info/exclude` applies to the repository at `dir`, the way the `ignore` crate finds it in
/// a process that runs in `cwd`: the crate resolves a relative `gitdir:` against that. The exclude file is the last one.
fn git_rules(cwd: &Path, dir: &Path) -> Vec<PathBuf> {
    let first_line = |path: &Path| Some(std::fs::read_to_string(path).ok()?.lines().next()?.to_owned());
    let git = dir.join(".git");
    if !git.is_file() {
        let exclude = git.join("info/exclude");
        return vec![git, exclude];
    }
    let Some(git_dir) = first_line(&git).and_then(|line| line.strip_prefix("gitdir: ").map(PathBuf::from)) else {
        return vec![git];
    };
    let link = cwd.join(&git_dir).join("commondir");
    let Some(common) = first_line(&link) else { return vec![git, link] };
    let common = if common.starts_with('.') { git_dir.join(common) } else { PathBuf::from(common) };
    let exclude = cwd.join(common).join("info/exclude");
    vec![git, link, exclude]
}

/// Whether the same `info/exclude` rules apply to the repository at `dir` for a process in `a` and for one in `b`.
fn has_same_excludes(dir: &Path, a: &Path, b: &Path) -> bool {
    let (a, b) = (git_rules(a, dir), git_rules(b, dir));
    let rules = |paths: &[PathBuf]| {
        let text = paths.get(2).and_then(|exclude| std::fs::read(exclude).ok()).unwrap_or_default();
        let lines = text.split(|&b| b == b'\n').filter(|line| !line.is_empty() && !line.starts_with(b"#"));
        lines.map(<[u8]>::to_vec).collect::<Vec<_>>()
    };
    a == b || rules(&a) == rules(&b)
}

// ---------------------------------------------------------------------------------------------------------------
// Build

/// Starts `ng index` with `args` in the background, for the repository `root`, which the current directory or `args` is
/// in; the next queries find the index ready. `NG_AUTO_INDEX=0` turns this off.
pub fn spawn_build(root: &Path, args: &[&OsStr]) {
    // Only a repository is indexed unasked: the current directory could as well be `$HOME`.
    if std::env::var_os("NG_AUTO_INDEX").is_some_and(|v| v == "0") || !root.join(".git").exists() {
        return;
    }
    let null = std::process::Stdio::null;
    if let Ok(exe) = std::env::current_exe() {
        // From here: the current directory decides which ignore files above a directory in `args` count.
        let mut command = std::process::Command::new(exe);
        command.arg("index").args(args).env("NG_INDEX_DIR", index_path(root).with_file_name(""));
        // The build outlives this query. A failure only means the next query walks again.
        if let Ok(mut build) = command.stdin(null()).stdout(null()).stderr(null()).spawn() {
            // Only for `ng mcp`, where it would stay a zombie.
            std::thread::spawn(move || build.wait());
        }
    }
}

/// The right to write the indexes of the repository whose index is at `path`, until the file is dropped. `None`: another
/// process is building right now.
pub fn lock(path: &Path) -> io::Result<Option<File>> {
    std::fs::create_dir_all(path.parent().unwrap_or(Path::new(".")))?;
    let lock = File::options().create(true).truncate(false).write(true).open(path.with_extension("lock"))?;
    match lock.try_lock() {
        Ok(()) => Ok(Some(lock)),
        Err(TryLockError::WouldBlock) => Ok(None),
        Err(TryLockError::Error(err)) => Err(err),
    }
}

/// Creates a file to write that only the user can read: the index of a private file tells its content. Never writes to
/// what is at `path` already: that can have another mode, or be a link to somewhere else.
pub fn create_private(path: &Path) -> io::Result<File> {
    if let Err(err) = std::fs::remove_file(path)
        && err.kind() != io::ErrorKind::NotFound
    {
        return Err(err);
    }
    File::options().create_new(true).read(true).write(true).mode(0o600).open(path)
}

/// Whether the index of `root` at `path` still serves well enough to keep. The semantic indexes of the repository are
/// bound to it, so a new one makes all of them slower until they are built again.
pub fn is_current(root: &Path, path: &Path) -> bool {
    let index = Index::open_lean(root, path).unwrap_or_default();
    index.is_some_and(|index| {
        index.delta().is_some_and(|delta| !index.is_outdated(&delta)) && index.check_postings().is_ok()
    })
}

/// Whether the index at `path` is there and damaged, so that each query that needs it walks the tree.
pub fn is_damaged(root: &Path, path: &Path, part: Part) -> bool {
    Index::open_part(root, path, part).and_then(|index| index.map_or(Ok(()), |index| index.check())).is_err()
}

/// Builds the index of `root` at `path` and replaces the old one. The caller holds the lock.
pub fn build(root: &Path, path: &Path) -> io::Result<()> {
    build_part(root, path, &[root.to_path_buf()], Part::Visible)
}

/// Builds the index of the hidden directories that the index of `root` at `path` skips.
pub fn build_hidden(root: &Path, path: &Path) -> io::Result<()> {
    let index = Index::open_lean(root, path)?.ok_or_else(|| invalid("no index"))?;
    build_part(root, &hidden_path(path), &index.skipped(|flags| flags == FLAG_HIDDEN), Part::Hidden)
}

/// Builds the index of the ignored directories that the index of `root` at `path` skips, and the one of the hidden
/// directories if there is one.
pub fn build_ignored(root: &Path, path: &Path) -> io::Result<()> {
    let index = Index::open_lean(root, path)?.ok_or_else(|| invalid("no index"))?;
    let hidden = index.open_lean_part(path, Part::Hidden)?;
    let starts: Vec<PathBuf> =
        [Some(index), hidden].iter().flatten().flat_map(|index| index.skipped(|flags| flags != FLAG_HIDDEN)).collect();
    let path = ignored_path(path);
    let built = build_part(root, &path, &starts, Part::Ignored);
    if built.as_ref().is_err_and(|err| err.kind() == io::ErrorKind::FileTooLarge) {
        // Empty: no query asks for it again. Not emptied in place, where a search can be reading the old one.
        let tmp = path.with_added_extension("tmp");
        create_private(&tmp)?;
        std::fs::rename(&tmp, &path)?;
    }
    built
}

/// Whether the ignored directories next to the index at `path` are too large for an index.
pub fn is_refused(path: &Path) -> bool {
    ignored_path(path).metadata().is_ok_and(|meta| meta.len() == 0)
}

fn too_large() -> io::Error {
    io::Error::new(io::ErrorKind::FileTooLarge, "there is too much in them")
}

/// Writes one index file for the trees at `starts`.
fn build_part(root: &Path, path: &Path, starts: &[PathBuf], part: Part) -> io::Result<()> {
    let built = now_ns();

    let rule = |path: PathBuf, flags| Ok(Entry { stamp: Stamp::stat(&path)?, path: utf8(&path)?, flags });
    // Stamped before the walk reads them. The walk finds the rule files below the root: an edit of one, and a change of
    // a directory, after `built` shows in the change time.
    let above = root
        .ancestors()
        .skip(1)
        .flat_map(|dir| [IGNORE_FILES.as_slice(), &[".jj"]].concat().into_iter().map(|name| dir.join(name)));
    let mut rules: Vec<Entry> = Vec::new();
    if part != Part::Ignored {
        rules = above.chain(git_rules(root, root)).map(|path| rule(path, 0)).collect::<io::Result<_>>()?;
        rules.push(rule(global_excludes(), RULE_GLOBAL)?);
    }

    let mut listing = list(root, starts, false, part)?;
    if part == Part::Hidden {
        for (dir, flags) in &mut listing.dirs {
            // The walk started there, so it did not skip them.
            *flags |= if starts.binary_search(&root.join(dir)).is_ok() { DIR_HIDDEN } else { 0 };
        }
    }
    // Above a hidden directory it can be one that the walk from the root does not report.
    if listing.bad_outer_rule && part == Part::Visible {
        return Err(invalid("an ignore file above the root has an invalid line"));
    }
    if u32::try_from(listing.files.len()).is_err() {
        return Err(invalid("too many files"));
    }
    for (dir, flags) in &mut listing.dirs {
        let dir = root.join(dir);
        for (_, name) in IGNORE_FILES.iter().enumerate().filter(|(bit, _)| *flags & 1 << bit != 0) {
            rules.push(rule(dir.join(name), RULE_LOCAL)?);
        }
        if *flags & DIR_GIT != 0 {
            // shortcut: an exclude file of a nested repository that is deleted between the walk and this stamp goes
            // unseen, stamp it in the walk if that ever matters.
            if dir != root.join("") {
                rules.extend(
                    git_rules(root, &dir).into_iter().map(|path| rule(path, 0)).collect::<io::Result<Vec<_>>>()?,
                );
            }
        }
    }
    let stamped = |items: &[(String, u8)]| {
        let entry = |(path, flags): &(String, u8)| {
            Ok(Entry { stamp: Stamp::lstat(&root.join(path))?, path: path.clone(), flags: *flags })
        };
        par_filter_map(items, || (), |(), item| Some(entry(item))).into_iter().collect::<io::Result<Vec<_>>>()
    };
    let (mut files, dirs) = (stamped(&listing.files)?, stamped(&listing.dirs)?);
    if part == Part::Ignored && files.iter().map(|file| file.stamp.size).sum::<u64>() > MAX_IGNORED_BYTES {
        return Err(too_large());
    }
    let pruned: Vec<Entry> =
        listing.pruned.into_iter().map(|(path, flags)| Entry { path, stamp: Stamp::default(), flags }).collect();
    let lists = build_postings(root, &mut files);
    let files = Table::new(&files)?;
    let tables = [files.blocks()?, Table::new(&dirs)?, Table::new(&pruned)?, Table::new(&rules)?];

    let tmp = path.with_added_extension("tmp");
    let mut out = create_private(&tmp).map(io::BufWriter::new)?;
    out.write_all(&[0; HEADER_LEN])?;
    let sections = || tables.iter().flat_map(|table| [&*table.rows, table.paths.as_bytes()]);
    [&*files.rows, files.paths.as_bytes()].into_iter().chain(sections()).try_for_each(|part| out.write_all(part))?;
    // Written as they are joined: all of them in memory would double what the build takes.
    let mut dict = Vec::new();
    let mut offset = 0u64;
    join_postings(&lists, |gram, data| {
        let len = u32::try_from(data.len()).map_err(|_| invalid("posting list is too long"))?;
        dict.extend_from_slice(&gram.to_le_bytes());
        dict.extend_from_slice(&len.to_le_bytes());
        dict.extend_from_slice(&offset.to_le_bytes());
        dict.extend_from_slice(&(checksum(u64::from(gram), data) as u32).to_le_bytes());
        offset += data.len() as u64;
        out.write_all(data)
    })?;
    let mut top = Vec::new();
    for (n, block) in (0u64..).zip(dict.chunks(BLOCK * DICT_ENTRY)) {
        top.extend_from_slice(&block[..4]);
        top.extend_from_slice(&checksum(n, block).to_le_bytes());
    }
    out.write_all(&top)?;
    out.write_all(&dict)?;

    let mut header = MAGIC.to_vec();
    let lens = [&files].into_iter().chain(&tables).flat_map(|table| [u64::from(table.len()), table.paths.len() as u64]);
    for n in lens.chain([(dict.len() / DICT_ENTRY) as u64, offset, built]) {
        header.extend_from_slice(&n.to_le_bytes());
    }
    header.extend_from_slice(&sections().chain([&*top]).fold(0, checksum).to_le_bytes());
    header.extend_from_slice(&checksum(0, &header).to_le_bytes());
    let out = out.into_inner()?;
    out.write_all_at(&header, 0)?;
    out.sync_data()?;
    std::fs::rename(&tmp, path)
}

pub fn now_ns() -> u64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_nanos() as u64)
}

/// Finds damage, not attacks. Every step maps the state one to one, so data with one changed word never has the same
/// 64-bit sum. `seed` binds the data to its place in the file.
pub fn checksum(seed: u64, data: &[u8]) -> u64 {
    let step = |state: u64, word: u64| (state ^ word).wrapping_mul(0x9e37_79b9_7f4a_7c15).rotate_left(29);
    let (words, tail) = data.as_chunks::<8>();
    let state = words.iter().fold(step(seed, data.len() as u64), |state, word| step(state, u64::from_le_bytes(*word)));
    let mut last = [0; 8];
    last[..tail.len()].copy_from_slice(tail);
    let state = step(state, u64::from_le_bytes(last));
    state ^ state >> 32
}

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
struct Posting {
    last: u32,
    data: Vec<u8>,
}

pub fn push_varint(out: &mut Vec<u8>, mut n: u32) {
    while n >= 0x80 {
        out.push(n as u8 | 0x80);
        n >>= 7;
    }
    out.push(n as u8);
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
fn build_postings(root: &Path, files: &mut [Entry]) -> Vec<Vec<(u32, Posting)>> {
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
                let id = id as u32;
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
fn join_postings(lists: &[Vec<(u32, Posting)>], mut write: impl FnMut(u32, &[u8]) -> io::Result<()>) -> io::Result<()> {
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

// ---------------------------------------------------------------------------------------------------------------
// Open and query

pub fn invalid(what: &str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, what)
}

pub struct Reader<'a>(pub &'a [u8]);

impl Reader<'_> {
    fn take<const N: usize>(&mut self) -> io::Result<[u8; N]> {
        let (head, tail) = self.0.split_first_chunk().ok_or_else(|| invalid("truncated index"))?;
        self.0 = tail;
        Ok(*head)
    }
    pub fn u64(&mut self) -> io::Result<u64> {
        self.take().map(u64::from_le_bytes)
    }
    pub fn u32(&mut self) -> io::Result<u32> {
        self.take().map(u32::from_le_bytes)
    }
    pub fn entry(&mut self) -> io::Result<Entry> {
        let (dev, ino, ctime, mtime, size) = (self.u64()?, self.u64()?, self.u64()?, self.u64()?, self.u64()?);
        let ([kind, flags], len) = (self.take()?, self.u32()? as usize);
        let (path, tail) = self.0.split_at_checked(len).ok_or_else(|| invalid("truncated index"))?;
        let path = str::from_utf8(path).map_err(|_| invalid("path is not UTF-8"))?.to_owned();
        self.0 = tail;
        Ok(Entry { path, stamp: Stamp { kind, dev, ino, ctime, mtime, size }, flags })
    }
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
    /// Opens the index of `root` stored at `path`, for a process that asks it more than once. `Ok(None)` when there is
    /// none yet.
    pub fn open(root: &Path, path: &Path) -> io::Result<Option<Self>> {
        Self::open_lean(root, path)?.map(Self::load).transpose()
    }

    /// `open` without the file table, which is then read where it is needed.
    pub fn open_lean(root: &Path, path: &Path) -> io::Result<Option<Self>> {
        Self::open_part(root, path, Part::Visible)
    }

    /// Opens another part, next to the index at `path`. An older one than that index does not count: only the index knows
    /// the ignore rules above these directories, and it has seen them change.
    pub fn open_lean_part(&self, path: &Path, part: Part) -> io::Result<Option<Self>> {
        let path = if part == Part::Hidden { hidden_path(path) } else { ignored_path(path) };
        Ok(Self::open_part(&self.root, &path, part)?.filter(|part| part.built >= self.built))
    }

    fn load(mut self) -> io::Result<Self> {
        for block in 0..self.blocks.len() {
            let Table { rows, paths, .. } = self.read_block(block)?;
            self.files.rows.extend(rows);
            self.files.paths += &paths;
        }
        Ok(self)
    }

    pub fn files(&self) -> Files<'_> {
        Files { index: self, block: Table::default() }
    }

    fn read_block(&self, block: u32) -> io::Result<Table> {
        let first = block * BLOCK as u32;
        let len = (self.len - first).min(BLOCK as u32) as usize;
        // With the end of the row in front: there the paths of this block start.
        let at = self.files_off + u64::from(first) * ROW as u64 - 4;
        let mut rows = read_range(&self.file, at, (4 + len * ROW) as u64, self.state.size)?;
        let end = |at: usize| u32::from_le_bytes([rows[at], rows[at + 1], rows[at + 2], rows[at + 3]]);
        let (base, end) = (if first == 0 { 0 } else { end(0) }, end(len * ROW));
        let paths = end.checked_sub(base).filter(|_| u64::from(end) <= self.paths_len);
        let paths = paths.ok_or_else(|| invalid("damaged index tables"))?;
        let at = self.files_off + u64::from(self.len) * ROW as u64 + u64::from(base);
        let paths = read_range(&self.file, at, u64::from(paths), self.state.size)?;
        rows.drain(..4);
        if checksum(checksum(u64::from(first), &rows), &paths) != self.blocks.stamp(block).size {
            return Err(invalid("damaged index tables"));
        }
        Table::checked(first, base as usize, rows, paths)
    }

    /// The ids of the files inside the directory `dir`, at any depth.
    pub fn below(&self, dir: &str) -> io::Result<Range<u32>> {
        if dir.is_empty() {
            return Ok(0..self.len);
        }
        let from = |start: &str| {
            let block = self.blocks.partition_point(|first| first < start);
            let Some(before) = block.checked_sub(1) else { return Ok(0) };
            Ok::<_, io::Error>(self.files().at(before * BLOCK as u32)?.partition_point(|path| path < start))
        };
        Ok(from(&format!("{dir}/"))?..from(&format!("{dir}0"))?)
    }

    /// Whether this is the index that is at `path` now. A build puts a new file there, and a current directory that
    /// was renamed is another start for the paths.
    pub fn is_at(&self, path: &Path) -> bool {
        Stamp::lstat(path).is_ok_and(|now| now == self.state) && here(&self.root) == self.here
    }

    /// Opens the index of the hidden directories, next to the index at `path`.
    pub fn open_hidden(&self, path: &Path) -> io::Result<Option<Self>> {
        self.open_lean_part(path, Part::Hidden)?.map(Self::load).transpose()
    }

    /// The directories that this index knows nothing about, with flags for which `is_wanted` is true.
    fn skipped(&self, is_wanted: impl Fn(u8) -> bool) -> Vec<PathBuf> {
        // The index is not always new: some can be gone by now, and others are not in it.
        let new = self.delta().unwrap_or_default().pruned;
        let all =
            self.pruned.iter().map(|dir| (dir.path, dir.flags)).chain(new.iter().map(|(dir, flags)| (&**dir, *flags)));
        let dirs = all.filter(|(_, flags)| is_wanted(*flags)).map(|(dir, _)| self.root.join(dir));
        let mut dirs: Vec<PathBuf> =
            dirs.filter(|dir| dir.symlink_metadata().is_ok_and(|meta| meta.is_dir())).collect();
        dirs.sort_unstable();
        dirs.dedup();
        dirs
    }

    /// Whether `dir` is in a directory that the index skips only for its name, or is one.
    pub fn is_in_hidden(&self, dir: &str) -> bool {
        let mut dirs = dir.match_indices('/').map(|(at, _)| &dir[..at]).chain([dir]);
        dirs.any(|dir| self.pruned.position(dir).is_some_and(|at| self.pruned.flags(at) == FLAG_HIDDEN))
    }

    /// Whether a search without `--hidden` skips `dir`, unless it starts there.
    pub fn hides(&self, dir: &str) -> bool {
        self.dirs.position(dir).is_some_and(|at| self.dirs.flags(at) & DIR_HIDDEN != 0)
    }

    fn open_part(root: &Path, path: &Path, part: Part) -> io::Result<Option<Self>> {
        let file = match File::open(path) {
            Ok(file) => file,
            Err(err) if err.kind() == io::ErrorKind::NotFound => return Ok(None),
            Err(err) => return Err(err),
        };
        let state = Stamp::new(file.metadata())?;
        let mut header = [0u8; HEADER_LEN];
        file.read_exact_at(&mut header, 0)?;
        if header[..8] != MAGIC {
            return Ok(None); // another format version: rebuild
        }
        let mut r = Reader(&header[8..]);
        let mut fields = [0; 15];
        for field in &mut fields {
            *field = r.u64()?;
        }
        let [.., dict_entries, post_len, built, sum, header_sum] = fields;
        if checksum(0, &header[..HEADER_LEN - 8]) != header_sum {
            return Err(invalid("damaged index header"));
        }
        let top_len = dict_entries.div_ceil(BLOCK as u64).saturating_mul(TOP_ENTRY as u64);
        // The lengths are checked against the file before anything is allocated for them.
        let tables = fields[..10]
            .as_chunks::<2>()
            .0
            .iter()
            .flat_map(|[rows, paths]| [rows.checked_mul(ROW as u64), Some(*paths)]);
        let dict_len = dict_entries.checked_mul(DICT_ENTRY as u64);
        let sections = [Some(HEADER_LEN as u64), Some(top_len), dict_len, Some(post_len)].into_iter().chain(tables);
        let total = sections.into_iter().try_fold(0u64, |total, len| total.checked_add(len?));
        let too_many = |[rows, _]: &[u64; 2]| u32::try_from(*rows).is_err();
        if total != Some(state.size) || fields[..10].as_chunks().0.iter().any(too_many) {
            return Err(invalid("wrong index size"));
        }
        let files_off = HEADER_LEN as u64;
        let mut at = files_off + fields[0] * ROW as u64 + fields[1];
        let mut found = 0;
        let mut table = |n: usize| Table::read(&file, &mut at, &mut found, fields[2 * n], fields[2 * n + 1]);
        let (blocks, dirs, pruned, rules) = (table(1)?, table(2)?, table(3)?, table(4)?);
        if fields[0].div_ceil(BLOCK as u64) != fields[2] {
            return Err(invalid("wrong index tables"));
        }
        let post_off = at;
        at += post_len;
        let top = read_section(&file, &mut at, &mut found, top_len)?;
        if sum != found {
            return Err(invalid("damaged index tables"));
        }
        let mut r = Reader(&top);
        let top =
            (0..dict_entries.div_ceil(BLOCK as u64)).map(|_| Ok((r.u32()?, r.u64()?))).collect::<io::Result<_>>()?;
        Ok(Some(Self {
            file,
            state,
            here: here(root),
            root: root.to_path_buf(),
            part,
            built,
            len: fields[0] as u32,
            files: Table::default(),
            blocks,
            files_off,
            paths_len: fields[1],
            dirs,
            pruned,
            rules,
            top,
            dict_entries: dict_entries as usize,
            dict_off: at,
            post_off,
        }))
    }

    /// Whether ripgrep, started in `cwd`, finds the same files below `dir` as the walk from the root did for `parts`, the
    /// index and maybe that of the hidden directories. `dir` is relative to the root.
    pub fn covers(parts: &[Self], cwd: &Path, dir: &str) -> bool {
        let flags = |dir: &str| parts.iter().find_map(|part| Some(part.dirs.flags(part.dirs.position(dir)?)));
        // ripgrep reads the rules above the start directory on their own, and fails on an invalid line there.
        let mut above = dir.match_indices('/').map(|(at, _)| &dir[..at]).chain((!dir.is_empty()).then_some(""));
        if flags(dir).is_none() || above.any(|dir| flags(dir).is_none_or(|flags| flags & DIR_BAD_RULE != 0)) {
            return false;
        }
        let root = &parts[0].root;
        if cwd == root {
            return true;
        }
        // Where `cwd` is in the root, when all of `dir` is below it. Else the global rules see absolute paths, without `cwd`
        // in front where that is.
        let inside = cwd.strip_prefix(root).ok().filter(|cwd| root.join(dir).starts_with(root.join(cwd)));
        let from = inside.map_or_else(|| vec![cwd, root.as_path()], |cwd| vec![cwd]);
        let exists = |path: &str| {
            let is_in = |dir: &Path| dir.join(path).symlink_metadata().is_ok();
            is_in(cwd) || inside.is_none() && is_in(root)
        };
        let rules = std::fs::read(global_excludes()).unwrap_or_default();
        let rules = String::from_utf8_lossy(&rules);
        let has_same_excludes = |part: &Self| {
            let mut repositories = (0..part.dirs.len()).filter(|id| part.dirs.flags(*id) & DIR_GIT != 0);
            repositories.all(|id| has_same_excludes(&root.join(part.dirs.path(id)), root, cwd))
        };
        parts.iter().all(has_same_excludes)
            && from.iter().all(|from| {
                let Some(from) = from.to_str() else { return false };
                let from = from.strip_prefix('/').unwrap_or(from);
                rules.lines().all(|rule| is_cwd_free(rule, from, exists))
            })
    }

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
    fn check(&self) -> io::Result<()> {
        (0..self.blocks.len()).try_for_each(|block| self.read_block(block).map(drop))?;
        self.check_postings()
    }

    fn check_postings(&self) -> io::Result<()> {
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
        if checksum(u64::from(place.gram), &data) as u32 != place.sum {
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

    /// Compares the index with the disk. `None`: a rule that selects files may have changed, or something could not be
    /// read, so the file list itself is in doubt and the index must be rebuilt.
    pub fn delta(&self) -> Option<Delta> {
        self.delta_below(&[""], &(0..self.len).collect::<Vec<_>>())
    }

    /// `delta` for a search in the directories `roots`, with no more `stat` calls than that needs. `files` are the ids
    /// of the files whose content matters, ascending. A file that is searched in any case is not one of them: that it
    /// is still there, and still a regular file, shows in the directory.
    pub fn delta_below(&self, roots: &[&str], files: &[u32]) -> Option<Delta> {
        let is_relevant =
            |dir: &str| roots.iter().any(|root| dir == *root || is_below(dir, root) || is_below(root, dir));
        let mut global = None;
        for rule in self.rules.iter() {
            let path = Path::new(rule.path);
            let dir = || path.parent()?.strip_prefix(&self.root).ok()?.to_str();
            if rule.flags == RULE_LOCAL && dir().is_some_and(|dir| !is_relevant(dir)) {
                continue;
            }
            let now = Stamp::stat(path).ok()?;
            let same = now == rule.stamp && (now.kind == 0 || !now.is_racy(self.built));
            // Of a directory like `.git` only the presence matters.
            let same = same || now.kind == KIND_DIR && rule.stamp.kind == KIND_DIR;
            if !same || rule.flags == RULE_GLOBAL && path != global.get_or_insert_with(global_excludes) {
                return None;
            }
        }
        trace("stat rule files");
        // `None` for a directory that puts the list in doubt.
        let stat_dirs = || {
            let dirs: Vec<u32> = (0..self.dirs.len()).filter(|id| is_relevant(self.dirs.path(*id))).collect();
            let dirs = par_filter_map(
                &dirs,
                || (),
                |(), &id| {
                    let (then, flags) = (self.dirs.stamp(id), self.dirs.flags(id));
                    let now = Stamp::lstat(&self.on_disk(self.dirs.path(id))).ok();
                    match now {
                        Some(now) if now.kind == 0 => Some(Some((id, false))),
                        Some(now) if now.kind == KIND_DIR => {
                            // A rule file can have come and gone while the build was walking.
                            let in_doubt =
                                then.changed_during(self.built) || then.is_racy(self.built) && flags & RULES_MASK != 0;
                            (in_doubt || now != then || now.is_racy(self.built))
                                .then_some((!in_doubt).then_some((id, true)))
                        }
                        _ => Some(None),
                    }
                },
            );
            trace("stat dirs");
            dirs.into_iter().collect::<Option<Vec<(u32, bool)>>>()
        };
        let stat = |rows: &mut Files, id| {
            let rows = rows.at(id)?;
            let now = Stamp::lstat(&self.on_disk(rows.path(id)))?;
            Ok::<_, io::Error>(match now {
                _ if now.kind != KIND_FILE => Some((id, None)),
                _ if now == rows.stamp(id) && !now.is_racy(self.built) => None,
                _ => Some((id, Some(now))),
            })
        };
        let stat_files = |files: &[u32]| par_filter_map(files, || self.files(), |rows, &id| stat(rows, id).transpose());
        let (dirs, mut states) = std::thread::scope(|scope| {
            let dirs = scope.spawn(stat_dirs);
            let states = stat_files(files);
            (dirs.join().expect("stat worker panicked"), states)
        });
        let dirs = dirs?;
        // Only there can a file be gone or have become something else.
        let (mut more, mut rows) = (Vec::new(), self.files());
        for &(id, _) in &dirs {
            let dir = self.dirs.path(id);
            let skip = if dir.is_empty() { 0 } else { dir.len() + 1 };
            for id in self.below(dir).ok()? {
                if files.binary_search(&id).is_err() && !rows.at(id).ok()?.path(id)[skip..].contains('/') {
                    more.push(id);
                }
            }
        }
        states.extend(stat_files(&more));
        let mut delta = Delta::default();
        for state in states {
            match state.ok()? {
                (id, Some(now)) => drop(delta.changed.insert(id, now)),
                (id, None) => drop(delta.gone.insert(id)),
            }
        }
        trace("stat files");
        // A directory that is gone has changed the one above it.
        let changed: Vec<Entry<&str>> =
            dirs.into_iter().filter(|(_, exists)| *exists).filter_map(|(id, _)| self.dirs.get(id)).collect();
        if !changed.is_empty() {
            self.relist(&changed, &mut delta)?;
            trace("list changed dirs");
        }
        Some(delta)
    }

    /// Where `path` is. A path from the current directory is shorter to resolve, and there are thousands of them.
    fn on_disk<'a>(&self, path: &'a str) -> Cow<'a, Path> {
        match self.here.as_ref().and_then(|here| path.strip_prefix(here.as_str())) {
            Some(path) if !path.is_empty() => Cow::Borrowed(Path::new(path)),
            _ => Cow::Owned(self.root.join(path)),
        }
    }

    /// Whether a rebuild pays off: changed files are searched directly, which is right but slow once there are many.
    pub fn is_outdated(&self, delta: &Delta) -> bool {
        delta.changed.len() + delta.added.len() > (self.len as usize / 20).max(256)
    }

    /// Lists the changed directories `dirs`, sorted by path, again and adds what is new in them to `delta`.
    fn relist(&self, dirs: &[Entry<&str>], delta: &mut Delta) -> Option<()> {
        let at = |dir: &str| self.root.join(dir);
        let starts: Vec<PathBuf> = dirs.iter().map(|dir| at(dir.path)).collect();
        let mut children = list(&self.root, &starts, true, self.part).ok()?;
        for (path, flags) in &children.dirs {
            let known = dirs.binary_search_by(|dir| dir.path.cmp(path));
            if known.is_ok_and(|at| (dirs[at].flags ^ flags) & RULES_MASK != 0) {
                return None; // an ignore file or a repository boundary came or went
            }
        }
        // A new directory is not in `dirs`, so it is listed whole.
        children.dirs.retain(|(path, _)| find(&self.dirs, path).is_none());
        let starts: Vec<PathBuf> = children.dirs.iter().map(|(path, _)| at(path)).collect();
        if !starts.is_empty() {
            let new = list(&self.root, &starts, false, self.part).ok()?;
            children.files.extend(new.files);
            children.pruned.extend(new.pruned);
        }
        let mut rows = self.files();
        for (path, flags) in children.files {
            let block = self.blocks.partition_point(|first| first <= &*path).checked_sub(1);
            let known = match block {
                Some(block) => find(rows.at(block * BLOCK as u32).ok()?, &path),
                None => None,
            };
            match known {
                None => delta.added.push((path, flags)),
                Some(known) if known.flags & !(FLAG_ALWAYS | FLAG_BINARY) == flags => {}
                Some(_) => return None,
            }
        }
        delta.added.sort_unstable();
        delta.added.dedup();
        delta.pruned = children.pruned;
        Some(())
    }
}

/// The entry for `path` in a table that is sorted by path.
pub fn find<'a>(table: &'a Table, path: &str) -> Option<Entry<&'a str>> {
    table.get(table.position(path)?)
}

/// Whether a global ignore rule selects the same files for a process in `cwd`, a path relative to the root, as for one
/// in the root. A rule with a slash is relative to the current directory. `exists` looks for a path in `cwd`.
fn is_cwd_free(rule: &str, cwd: &str, exists: impl Fn(&str) -> bool) -> bool {
    let rule = rule.strip_prefix('!').unwrap_or(rule).trim_end().trim_end_matches('/');
    if rule.starts_with('#') || !rule.contains('/') {
        return true;
    }
    let is_pattern = |part: &str| part.contains(['*', '?', '[', '{', '\\']);
    let anywhere = rule.strip_prefix("**/");
    let parts: Vec<&str> = anywhere.unwrap_or(rule.strip_prefix('/').unwrap_or(rule)).split('/').collect();
    if anywhere.is_some() && parts.len() == 1 {
        return true;
    }
    if is_pattern(parts[0]) {
        return false;
    }
    let dirs: Vec<&str> = cwd.split('/').collect();
    if anywhere.is_some() {
        // `**/a/b` can only tell the difference when the current directory is an `a`, and `**/a/**` when it is inside one.
        let is_end = |len: usize| {
            let end = dirs.iter().rev().take(len).rev();
            len <= dirs.len() && end.zip(&parts).all(|(dir, part)| dir == part || is_pattern(part))
        };
        if parts.contains(&"**") { !dirs.contains(&parts[0]) } else { !(1..parts.len()).any(is_end) }
    } else {
        // `a/b` is about the `a` of the root for one, and about the `a` of the current directory for the other.
        let known: Vec<&str> = parts.iter().copied().take_while(|part| !is_pattern(part)).collect();
        dirs[0] != parts[0] && !exists(&known.join("/"))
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

/// Calls `work` with each item and the state of the thread from `init`, and keeps the results in order. `work` is a
/// `stat` or two.
fn par_filter_map<T: Sync, S, R: Send>(
    items: &[T],
    init: impl Fn() -> S + Sync,
    work: impl Fn(&mut S, &T) -> Option<R> + Sync,
) -> Vec<R> {
    // A thread takes as long to start as 50 `stat` calls, and 2 MB of memory where its heap gets a huge page.
    let threads = std::thread::available_parallelism().map_or(1, |n| n.get().min(8)).min(items.len() / 2048 + 1);
    let run = |part: &[T]| {
        let mut state = init();
        part.iter().filter_map(|item| work(&mut state, item)).collect::<Vec<_>>()
    };
    std::thread::scope(|scope| {
        let mut parts = items.chunks(items.len().div_ceil(threads).max(1));
        let own = parts.next().unwrap_or_default();
        let workers: Vec<_> = parts.map(|part| scope.spawn(|| run(part))).collect();
        let mut results = run(own);
        results.extend(workers.into_iter().flat_map(|w| w.join().expect("stat worker panicked")));
        results
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Files with an old modification time: a file written now counts as changed, and the search would find it even if
    /// the index had lost it.
    fn temp_repo(name: &str) -> PathBuf {
        let root = std::env::temp_dir().join(format!("ng-index-test-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        std::fs::create_dir_all(root.join("src/deep")).unwrap();
        std::fs::write(root.join("src/a.rs"), "fn useEffect() {}\n").unwrap();
        std::fs::write(root.join("src/deep/b.rs"), "const KELVIN: &str = \"\u{212A}iss\";\n").unwrap();
        std::fs::write(root.join("c.txt"), "nothing here\0useEffect after a NUL byte\n").unwrap();
        std::fs::write(root.join("utf16.txt"), [0xFF, 0xFE, b'u', 0, b's', 0, b'e', 0]).unwrap();
        for path in ["src/a.rs", "src/deep/b.rs", "c.txt", "utf16.txt", "src/deep", "src", ""] {
            age(&root.join(path));
        }
        root
    }

    fn age(path: &Path) {
        let old = std::time::UNIX_EPOCH + std::time::Duration::from_secs(1_000_000_000);
        File::open(path).unwrap().set_modified(old).unwrap();
    }

    fn open(root: &Path) -> Index {
        // The change time cannot be set, only outwaited.
        std::thread::sleep(std::time::Duration::from_nanos(2 * TICK_NS));
        let at = root.with_extension("idx");
        build(root, &at).unwrap();
        let index = Index::open(root, &at).unwrap().unwrap();
        std::fs::remove_file(&at).unwrap();
        index
    }

    fn names(index: &Index, ids: impl IntoIterator<Item = u32>) -> Vec<String> {
        let mut names: Vec<_> = ids.into_iter().map(|id| index.files.path(id).to_owned()).collect();
        names.sort_unstable();
        names
    }

    fn literal(index: &Index, literal: &str) -> Option<Vec<String>> {
        let ids = index.candidates(&LitQuery::Lit(literal.into())).unwrap();
        ids.map(|ids| names(index, ids))
    }

    #[test]
    fn literal_candidates_fold_case_and_stop_at_nul() {
        let root = temp_repo("literal");
        let index = open(&root);
        assert_eq!(literal(&index, "useeffect").unwrap(), ["src/a.rs"]);
        assert_eq!(literal(&index, "kiss").unwrap(), ["src/deep/b.rs"]);
        assert_eq!(literal(&index, "zzzz").unwrap(), [""; 0]);
        assert_eq!(literal(&index, "ab"), None);
        assert_eq!(
            index.candidates(&LitQuery::NonAscii).unwrap().map(|ids| names(&index, ids)).unwrap(),
            ["src/deep/b.rs"]
        );
        let always = (0..index.len).filter(|id| is_unknown(index.files.flags(*id), false));
        assert_eq!(names(&index, always), ["utf16.txt"]);
        std::fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn trigrams_between_two_chunks() {
        let root = temp_repo("chunks");
        for cut in 0..12 {
            // The end of a chunk cuts this at every place.
            let text = format!("{}ab\u{212A}\u{17F}cd\n", "x".repeat((256 << 10) - cut));
            std::fs::write(root.join(format!("src/{cut:02}")), text).unwrap();
        }
        let expected: Vec<String> = (0..12).map(|cut| format!("src/{cut:02}")).collect();
        assert_eq!(literal(&open(&root), "xabkscd").unwrap(), expected);
        std::fs::remove_dir_all(root).unwrap();
    }

    /// What is outside of the searched directory does not count, except for the rules on the way to it.
    #[test]
    fn delta_of_one_directory() {
        let root = temp_repo("below");
        std::fs::create_dir_all(root.join("other")).unwrap();
        std::fs::write(root.join("other/.ignore"), "x\n").unwrap();
        for path in ["other/.ignore", "other", ""] {
            age(&root.join(path));
        }
        let index = open(&root);
        std::fs::write(root.join("other/.ignore"), "y\n").unwrap();
        std::fs::write(root.join("c.txt"), "changed\n").unwrap();
        std::fs::write(root.join("src/a.rs"), "changed\n").unwrap();
        assert!(index.delta().is_none());
        let files: Vec<u32> = index.files.below("src").collect();
        let delta = index.delta_below(&["src"], &files).unwrap();
        assert_eq!(names(&index, delta.changed.into_keys()), ["src/a.rs"]);
        let delta = index.delta_below(&["src"], &[]).unwrap();
        assert!(delta.changed.is_empty(), "a file that is searched anyway needs no look");
        std::fs::write(root.join(".ignore"), "src/a.rs\n").unwrap();
        assert!(index.delta_below(&["src"], &files).is_none());
        std::fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn delta_sees_modified_removed_and_added_files() {
        let root = temp_repo("delta");
        let index = open(&root);
        let delta = index.delta().unwrap();
        assert!(delta.changed.is_empty() && delta.gone.is_empty() && delta.added.is_empty(), "{delta:?}");

        std::fs::write(root.join("src/a.rs"), "fn changed_and_longer() {}\n").unwrap();
        std::fs::remove_file(root.join("c.txt")).unwrap();
        std::fs::write(root.join("src/deep/new.rs"), "new\n").unwrap();
        std::fs::write(root.join("src/deep/.hidden.rs"), "new\n").unwrap();
        std::fs::create_dir_all(root.join("fresh/.hidden")).unwrap();
        std::fs::write(root.join("fresh/x.rs"), "x\n").unwrap();
        let delta = index.delta().unwrap();
        assert_eq!(names(&index, delta.changed.into_keys()), ["src/a.rs"]);
        assert_eq!(names(&index, delta.gone), ["c.txt"]);
        let added = [("fresh/x.rs", 0), ("src/deep/.hidden.rs", FLAG_HIDDEN), ("src/deep/new.rs", 0)];
        assert_eq!(delta.added, added.map(|(path, flags)| (path.to_owned(), flags)));
        assert_eq!(delta.pruned, [("fresh/.hidden".to_owned(), FLAG_HIDDEN)]);

        std::fs::write(root.join(".ignore"), "fresh/\n").unwrap();
        assert!(index.delta().is_none(), "a new ignore file can hide any file below it");
        std::fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn records_why_a_file_is_skipped() {
        let root = temp_repo("flags");
        std::fs::write(root.join(".ignore"), "c.txt\n/src/deep/\n").unwrap();
        std::fs::write(root.join(".hidden.rs"), "").unwrap();
        let index = open(&root);
        let flags: Vec<_> =
            index.files.iter().map(|file| (file.path, file.flags & !(FLAG_ALWAYS | FLAG_BINARY))).collect();
        let expected = [
            (".hidden.rs", FLAG_HIDDEN),
            (".ignore", FLAG_HIDDEN),
            ("c.txt", FLAG_IGNORED),
            ("src/a.rs", 0),
            ("utf16.txt", 0),
        ];
        assert_eq!(flags, expected);
        assert_eq!(index.pruned.iter().map(|dir| dir.path).collect::<Vec<_>>(), ["src/deep"]);
        std::fs::remove_dir_all(root).unwrap();
    }

    /// A damaged index must give the right answer or none. Every byte is damaged once, and every length is tried.
    #[test]
    fn damage_never_changes_an_answer() {
        let root = temp_repo("damage");
        std::fs::remove_file(root.join("src/a.rs")).unwrap();
        std::fs::write(root.join("src/a.rs"), "abc abd\n").unwrap();
        let sound = open(&root);
        let at = root.with_extension("idx");
        build(&root, &at).unwrap();
        let bytes = std::fs::read(&at).unwrap();
        let answers = |index: &Index| {
            ["abc", "abd", "kiss", "zzz", "nothing here"]
                .map(|text| index.candidates(&LitQuery::Lit(text.into())).map_err(|err| err.to_string()))
        };
        let expected = answers(&sound);
        let mut used = 0;
        let mut check = |bytes: &[u8], what: &str| {
            std::fs::write(&at, bytes).unwrap();
            let Ok(Some(index)) = Index::open(&root, &at) else { return };
            used += 1;
            let paths = |index: &Index| index.files.iter().map(|file| file.path.to_owned()).collect::<Vec<_>>();
            assert_eq!(paths(&index), paths(&sound), "{what}");
            for (answer, expected) in answers(&index).iter().zip(&expected) {
                assert!(answer.is_err() || answer == expected, "{what}: {answer:?} instead of {expected:?}");
            }
        };
        for at in 0..bytes.len() {
            let mut damaged = bytes.clone();
            damaged[at] ^= 1 << (at % 8);
            check(&damaged, &format!("bit flip in byte {at}"));
            damaged[at] = !bytes[at];
            check(&damaged, &format!("byte {at} inverted"));
        }
        for len in 0..bytes.len() {
            check(&bytes[..len], &format!("cut to {len} bytes"));
        }
        // A wrong length in a header whose own sum is right.
        for field in (8..HEADER_LEN - 8).step_by(8) {
            let old = u64::from_le_bytes(bytes[field..field + 8].try_into().unwrap());
            for value in [0, old.wrapping_sub(1), old + 1, old + (1 << 30), u64::MAX / ROW as u64, u64::MAX] {
                let mut damaged = bytes.clone();
                damaged[field..field + 8].copy_from_slice(&value.to_le_bytes());
                let sum = checksum(0, &damaged[..HEADER_LEN - 8]);
                damaged[HEADER_LEN - 8..HEADER_LEN].copy_from_slice(&sum.to_le_bytes());
                check(&damaged, &format!("{value} at {field}"));
            }
        }
        assert!(used > 0, "damage in the dictionary or the postings shows only when they are read");
        std::fs::remove_file(&at).unwrap();
        std::fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn a_wrong_posting_is_not_trusted() {
        let mut pos = 0;
        assert_eq!(read_varint(&[0xff, 0xff, 0xff, 0xff, 0x0f], &mut pos), Some(u32::MAX));
        assert_eq!(read_varint(&[0xff, 0xff, 0xff, 0xff, 0x1f], &mut 0), None, "more than 32 bits");
        assert_eq!(read_varint(&[0x80; 6], &mut 0), None, "more than 5 bytes");
        assert_eq!(read_varint(&[0x80], &mut 0), None, "cut short");
    }

    #[test]
    fn one_build_at_a_time() {
        let at = std::env::temp_dir().join(format!("ng-index-test-lock-{}.idx", std::process::id()));
        let held = lock(&at).unwrap();
        assert!(held.is_some() && lock(&at).unwrap().is_none());
        drop(held);
        assert!(lock(&at).unwrap().is_some(), "a lock file without an owner does not block");
        std::fs::remove_file(at.with_extension("lock")).unwrap();
    }

    #[test]
    fn global_rules_that_depend_on_the_current_directory() {
        for (rule, cwd, expected) in [
            ("*.log", "src", true),
            ("# a/b", "src", true),
            ("tmp/", "src", true),
            ("**/node_modules/", "src", true),
            ("**/.claude/settings.json", "src", true),
            ("**/a/b", "x/a", false),
            ("**/a/b", "a/x", true),
            ("**/a/b/c", "x/a/b", false),
            ("**/a/*/c", "x/a/b", false),
            ("**/a/b/c", "x/b", true),
            ("**/a/**", "a/x", false),
            ("**/a/**/c", "a/x", false),
            ("**/*/b", "src", false),
            ("**/a/", "x/a", true),
            ("/tmp", "src", true),
            ("/there", "src", false),
            ("there/b", "src", true),
            ("there/*.b", "src", false),
            ("a/b", "src", true),
            ("a/b", "a/src", false),
            ("a/b", "src/a", true),
            ("!there/", "src", true),
            ("!/there/", "src", false),
            (".claude/worktrees/", "src", true),
            ("a*/b", "src", false),
        ] {
            assert_eq!(is_cwd_free(rule, cwd, |name| name == "there"), expected, "{rule} in {cwd}");
        }
    }
}
