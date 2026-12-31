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

mod build;
mod freshness;
mod listing;
mod postings;
mod table;

use std::collections::HashMap;
use std::collections::HashSet;
use std::fs::File;
use std::io;
use std::ops::Range;
use std::os::unix::fs::FileExt;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;

pub use build::{
    build, build_hidden, build_ignored, create_private, is_current, is_damaged, is_refused, lock, spawn_build,
};
use listing::{global_excludes, has_same_excludes, is_cwd_free};
pub use postings::{push_varint, read_varint};
pub use table::{Entry, Files, Stamp, Table, find};

const MAGIC: [u8; 8] = *b"ngidx009";
/// Magic, the rows and the path bytes of each table, dict entries, posting bytes, build time, the checksum of what is read
/// on open, the checksum of the header.
const HEADER_LEN: usize = 8 + 8 * 15;
/// Table row: device, inode, change time, modification time, size, all u64, then kind u8, flags u8 and the end of the
/// path in the path bytes u32.
const ROW: usize = 8 * 5 + 2 + 4;
/// Dict entries per block, and rows of the file table.
const BLOCK_ROWS: u32 = 256;
const BLOCK: usize = BLOCK_ROWS as usize;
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

pub fn now_ns() -> u64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_or(0, |d| u64::try_from(d.as_nanos()).unwrap_or(u64::MAX))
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
        let first = block * BLOCK_ROWS;
        let len = (self.len - first).min(BLOCK_ROWS) as usize;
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
            Ok::<_, io::Error>(self.files().at(before * BLOCK_ROWS)?.partition_point(|path| path < start))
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
            len: u32::try_from(fields[0]).expect("validated table length"),
            files: Table::default(),
            blocks,
            files_off,
            paths_len: fields[1],
            dirs,
            pruned,
            rules,
            top,
            dict_entries: usize::try_from(dict_entries).map_err(|_| invalid("too many dictionary entries"))?,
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
}
#[cfg(test)]
mod tests;
