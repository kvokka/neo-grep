//! The on-disk index: a file table to check freshness with `stat` alone, and trigram postings to pick the candidate
//! files of an exact search.
//!
//! Layout of the one index file (little endian):
//! header | file, dir and ignore-file tables | dict top (every 256th trigram) | dict | postings.
//! Only the header, the tables and the dict top are read on open; the rest is fetched with `read_at`
//! (experiments/006: reading a whole 64 MB index costs more than the whole query budget).

// File ids, table lengths and posting sizes are bounded by the format (u32), far above any real repository.
#![allow(clippy::cast_possible_truncation)]

use std::collections::HashMap;
use std::fs::File;
use std::hash::{BuildHasherDefault, Hasher};
use std::io::{self, Write};
use std::os::unix::fs::{FileExt, MetadataExt};
use std::path::{Path, PathBuf};
use std::sync::Mutex;

use ignore::{WalkBuilder, WalkState};

use crate::litquery::{LitQuery, fold};

const MAGIC: [u8; 8] = *b"ngidx001";
const HEADER_LEN: usize = 8 + 8 * 6;
/// Dict entries per block; the top level holds the first trigram of each block.
const BLOCK: usize = 256;
/// Dict entry: trigram u32, posting bytes u32, posting offset u64.
const DICT_ENTRY: usize = 16;
/// A file modified this close to the build can change again inside the same timestamp tick, so it stays dirty.
const RACY_NS: u64 = 2_000_000_000;
const IGNORE_FILES: [&str; 3] = [".gitignore", ".ignore", ".rgignore"];
/// Searched on every query: its content is not what the trigrams describe (UTF-16 is transcoded before search).
const FLAG_ALWAYS: u8 = 1;

#[derive(Clone, Debug, PartialEq)]
pub struct Entry {
    /// Relative to the index root; absolute for ignore files outside the root.
    pub path: String,
    pub mtime: u64,
    pub size: u64,
    pub flags: u8,
}

impl Entry {
    fn stat(path: &Path, shown: String) -> io::Result<Self> {
        let meta = std::fs::metadata(path)?;
        Ok(Self { path: shown, mtime: mtime_ns(&meta), size: meta.len(), flags: 0 })
    }
}

fn mtime_ns(meta: &std::fs::Metadata) -> u64 {
    meta.mtime().cast_unsigned().wrapping_mul(1_000_000_000).wrapping_add(meta.mtime_nsec().cast_unsigned())
}

pub struct Index {
    file: File,
    pub root: PathBuf,
    built: u64,
    pub files: Vec<Entry>,
    dirs: Vec<Entry>,
    ignores: Vec<Entry>,
    top: Vec<u32>,
    dict_entries: u64,
    dict_off: u64,
    post_off: u64,
}

/// What changed on disk since the index was built.
#[derive(Debug, Default)]
pub struct Delta {
    /// Ids of indexed files that are modified or gone. Sorted.
    pub stale: Vec<u32>,
    /// Files that the index does not know, relative to the root.
    pub added: Vec<String>,
}

/// The repository root above `dir` (the nearest directory with `.git`), or `dir` itself.
pub fn find_root(dir: &Path) -> PathBuf {
    dir.ancestors().find(|d| d.join(".git").exists()).unwrap_or(dir).to_path_buf()
}

/// Where the index of `root` lives. `NG_INDEX_DIR` overrides the cache directory.
pub fn index_path(root: &Path) -> PathBuf {
    let cache = || {
        let home = || PathBuf::from(std::env::var_os("HOME").unwrap_or_default()).join(".cache");
        std::env::var_os("XDG_CACHE_HOME").map_or_else(home, PathBuf::from).join("neo-grep")
    };
    let dir = std::env::var_os("NG_INDEX_DIR").map_or_else(cache, PathBuf::from);
    // FNV-1a: a stable name for the root that survives Rust upgrades, unlike `DefaultHasher`.
    let hash = root
        .as_os_str()
        .as_encoded_bytes()
        .iter()
        .fold(0xcbf2_9ce4_8422_2325_u64, |h, b| (h ^ u64::from(*b)).wrapping_mul(0x0100_0000_01b3));
    dir.join(format!("{hash:016x}.idx"))
}

// ---------------------------------------------------------------------------------------------------------------
// Build

/// Lists what ripgrep would search under `dir` with default filters. Paths are relative to `root`.
fn walk(root: &Path, dir: &Path, max_depth: Option<usize>) -> (Vec<Entry>, Vec<Entry>) {
    let found = Mutex::new((Vec::new(), Vec::new()));
    WalkBuilder::new(dir).max_depth(max_depth).build_parallel().run(|| {
        Box::new(|entry| {
            let Ok(entry) = entry else { return WalkState::Continue };
            let Some(kind) = entry.file_type() else { return WalkState::Continue };
            // shortcut: a path that is not UTF-8 is left out of the index and so of indexed search results;
            // store paths as bytes when a user reports one.
            let Some(shown) = entry.path().strip_prefix(root).ok().and_then(Path::to_str) else {
                return WalkState::Continue;
            };
            let Ok(item) = Entry::stat(entry.path(), shown.to_owned()) else { return WalkState::Continue };
            let mut found = found.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
            if kind.is_dir() {
                found.1.push(item);
            } else if kind.is_file() {
                found.0.push(item);
            }
            WalkState::Continue
        })
    });
    found.into_inner().unwrap_or_else(std::sync::PoisonError::into_inner)
}

/// The ignore files whose change can alter the file list.
fn ignore_files(root: &Path, dirs: &[Entry]) -> Vec<Entry> {
    let mut out: Vec<Entry> = dirs
        .iter()
        .flat_map(|dir| IGNORE_FILES.iter().map(move |name| Path::new(&dir.path).join(name)))
        .chain(std::iter::once(PathBuf::from(".git/info/exclude")))
        .filter_map(|rel| Entry::stat(&root.join(&rel), rel.to_str()?.to_owned()).ok())
        .collect();
    if let Some(global) = ignore::gitignore::gitconfig_excludes_path()
        && let Some(shown) = global.to_str()
        && let Ok(entry) = Entry::stat(&global, shown.to_owned())
    {
        out.push(entry);
    }
    out
}

/// Marks a build in progress, so that two processes do not build the same index at once.
struct Lock(PathBuf);

impl Lock {
    /// `None` when another build holds the lock. A lock older than ten minutes was left by a crash.
    fn take(index: &Path) -> io::Result<Option<Self>> {
        let path = index.with_extension("lock");
        let abandoned = |path: &Path| {
            path.metadata().and_then(|m| m.modified()).is_ok_and(|t| t.elapsed().is_ok_and(|age| age.as_secs() > 600))
        };
        match File::create_new(&path) {
            Ok(_) => Ok(Some(Self(path))),
            Err(err) if err.kind() == io::ErrorKind::AlreadyExists && !abandoned(&path) => Ok(None),
            Err(err) if err.kind() == io::ErrorKind::AlreadyExists => Ok(Some(Self(path))),
            Err(err) => Err(err),
        }
    }
}

impl Drop for Lock {
    fn drop(&mut self) {
        let _ = std::fs::remove_file(&self.0);
    }
}

/// Starts `ng index` for the repository `root` in the background; the next queries find the index ready.
/// `NG_AUTO_INDEX=0` turns this off.
pub fn spawn_build(root: &Path) {
    // Only a repository is indexed unasked: the current directory could as well be `$HOME`.
    if std::env::var_os("NG_AUTO_INDEX").is_some_and(|v| v == "0") || !root.join(".git").exists() {
        return;
    }
    let null = std::process::Stdio::null;
    if let Ok(exe) = std::env::current_exe() {
        // Not waited for: the build outlives this query. A failure only means the next query walks again.
        let _ = std::process::Command::new(exe)
            .arg("index")
            .current_dir(root)
            .stdin(null())
            .stdout(null())
            .stderr(null())
            .spawn();
    }
}

/// Builds the index of `root` at `path` and replaces the old one atomically. `Ok(false)`: another process
/// is building it right now.
pub fn build(root: &Path, path: &Path) -> io::Result<bool> {
    std::fs::create_dir_all(path.parent().unwrap_or(Path::new(".")))?;
    let Some(_lock) = Lock::take(path)? else { return Ok(false) };
    let built = now_ns();
    let (mut files, mut dirs) = walk(root, root, None);
    files.sort_unstable_by(|a, b| a.path.cmp(&b.path));
    dirs.sort_unstable_by(|a, b| a.path.cmp(&b.path));
    let ignores = ignore_files(root, &dirs);
    let postings = build_postings(root, &mut files);

    let mut tables = Vec::new();
    for table in [&files, &dirs, &ignores] {
        for e in table {
            tables.extend_from_slice(&e.mtime.to_le_bytes());
            tables.extend_from_slice(&e.size.to_le_bytes());
            tables.push(e.flags);
            tables.extend_from_slice(&(e.path.len() as u32).to_le_bytes());
            tables.extend_from_slice(e.path.as_bytes());
        }
    }
    let mut top = Vec::new();
    let mut dict = Vec::with_capacity(postings.len() * DICT_ENTRY);
    let mut offset = 0u64;
    for (i, (gram, data)) in postings.iter().enumerate() {
        if i % BLOCK == 0 {
            top.extend_from_slice(&gram.to_le_bytes());
        }
        dict.extend_from_slice(&gram.to_le_bytes());
        dict.extend_from_slice(&(data.len() as u32).to_le_bytes());
        dict.extend_from_slice(&offset.to_le_bytes());
        offset += data.len() as u64;
    }

    let tmp = path.with_extension(format!("tmp{}", std::process::id()));
    let mut out = io::BufWriter::new(File::create(&tmp)?);
    out.write_all(&MAGIC)?;
    for n in
        [built, files.len() as u64, dirs.len() as u64, ignores.len() as u64, tables.len() as u64, postings.len() as u64]
    {
        out.write_all(&n.to_le_bytes())?;
    }
    out.write_all(&tables)?;
    out.write_all(&top)?;
    out.write_all(&dict)?;
    for (_, data) in &postings {
        out.write_all(data)?;
    }
    out.into_inner()?.sync_data()?;
    std::fs::rename(&tmp, path)?;
    Ok(true)
}

fn now_ns() -> u64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.as_nanos() as u64)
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

fn push_varint(out: &mut Vec<u8>, mut n: u32) {
    while n >= 0x80 {
        out.push(n as u8 | 0x80);
        n >>= 7;
    }
    out.push(n as u8);
}

fn read_varint(data: &[u8], pos: &mut usize) -> u32 {
    let (mut n, mut shift) = (0u32, 0);
    while let Some(&b) = data.get(*pos) {
        *pos += 1;
        n |= u32::from(b & 0x7f) << shift;
        if b < 0x80 {
            break;
        }
        shift += 7;
    }
    n
}

fn trigram(w: &[u8]) -> u32 {
    u32::from(w[0]) << 16 | u32::from(w[1]) << 8 | u32::from(w[2])
}

type Postings = HashMap<u32, Posting, BuildHasherDefault<GramHasher>>;

/// Trigram postings of all files, sorted by trigram. Sets `FLAG_ALWAYS` on files the trigrams cannot describe.
fn build_postings(root: &Path, files: &mut [Entry]) -> Vec<(u32, Vec<u8>)> {
    // Each worker takes a contiguous id range of about equal bytes, so its lists are ascending and
    // joining the workers' lists in order needs no sort.
    let threads = std::thread::available_parallelism().map_or(1, std::num::NonZero::get);
    let per_range = files.iter().map(|f| f.size).sum::<u64>() / threads as u64 + 1;
    let mut ranges = vec![0];
    let mut acc = 0;
    for (i, f) in files.iter().enumerate() {
        acc += f.size;
        if acc >= per_range {
            ranges.push(i + 1);
            acc = 0;
        }
    }
    ranges.push(files.len());

    let parts: Vec<(Postings, Vec<u32>)> = std::thread::scope(|scope| {
        let files = &*files;
        let workers: Vec<_> = ranges
            .windows(2)
            .map(|range| {
                scope.spawn(move || {
                    let mut postings = Postings::default();
                    let mut always = Vec::new();
                    let mut seen = vec![0u64; 1 << 18]; // one bit per trigram
                    let (mut grams, mut folded) = (Vec::new(), Vec::new());
                    for (id, file) in files.iter().enumerate().take(range[1]).skip(range[0]) {
                        let Ok(mut content) = std::fs::read(root.join(&file.path)) else {
                            always.push(id as u32); // unreadable now; let the search report it
                            continue;
                        };
                        if content.starts_with(&[0xFF, 0xFE]) || content.starts_with(&[0xFE, 0xFF]) {
                            always.push(id as u32);
                            continue;
                        }
                        // The search stops at the first NUL byte (binary detection), so nothing after it can match.
                        if let Some(nul) = content.iter().position(|&b| b == 0) {
                            content.truncate(nul);
                        }
                        folded.clear();
                        fold(&content, &mut folded);
                        for w in folded.windows(3) {
                            let gram = trigram(w);
                            let (word, bit) = ((gram >> 6) as usize, 1u64 << (gram & 63));
                            if seen[word] & bit == 0 {
                                seen[word] |= bit;
                                grams.push(gram);
                            }
                        }
                        for gram in grams.drain(..) {
                            seen[(gram >> 6) as usize] = 0;
                            let posting = postings.entry(gram).or_default();
                            push_varint(&mut posting.data, id as u32 - posting.last);
                            posting.last = id as u32;
                        }
                    }
                    (postings, always)
                })
            })
            .collect();
        workers.into_iter().map(|w| w.join().expect("index worker panicked")).collect()
    });

    for (_, always) in &parts {
        for &id in always {
            files[id as usize].flags |= FLAG_ALWAYS;
        }
    }
    let mut grams: Vec<u32> = parts.iter().flat_map(|(p, _)| p.keys().copied()).collect();
    grams.sort_unstable();
    grams.dedup();
    grams
        .into_iter()
        .map(|gram| {
            let mut joined = Posting::default();
            for part in parts.iter().filter_map(|(p, _)| p.get(&gram)) {
                // A worker's first id is absolute; rebase it on the last id of the previous worker.
                let mut pos = 0;
                let first = read_varint(&part.data, &mut pos);
                push_varint(&mut joined.data, first - joined.last);
                joined.data.extend_from_slice(&part.data[pos..]);
                joined.last = part.last;
            }
            (gram, joined.data)
        })
        .collect()
}

// ---------------------------------------------------------------------------------------------------------------
// Open and query

fn invalid(what: &str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, format!("index: {what}"))
}

struct Reader<'a>(&'a [u8]);

impl Reader<'_> {
    fn take(&mut self, n: usize) -> io::Result<&[u8]> {
        let (head, tail) = self.0.split_at_checked(n).ok_or_else(|| invalid("truncated"))?;
        self.0 = tail;
        Ok(head)
    }
    fn u64(&mut self) -> io::Result<u64> {
        Ok(u64::from_le_bytes(self.take(8)?.try_into().map_err(|_| invalid("truncated"))?))
    }
    fn u32(&mut self) -> io::Result<u32> {
        Ok(u32::from_le_bytes(self.take(4)?.try_into().map_err(|_| invalid("truncated"))?))
    }
    fn table(&mut self, n: u64) -> io::Result<Vec<Entry>> {
        (0..n)
            .map(|_| {
                let (mtime, size, flags) = (self.u64()?, self.u64()?, self.take(1)?[0]);
                let len = self.u32()? as usize;
                let path = String::from_utf8(self.take(len)?.to_vec()).map_err(|_| invalid("path is not UTF-8"))?;
                Ok(Entry { path, mtime, size, flags })
            })
            .collect()
    }
}

impl Index {
    /// Opens the index of `root` stored at `path`. `Ok(None)` when there is none yet.
    pub fn open(root: &Path, path: &Path) -> io::Result<Option<Self>> {
        let file = match File::open(path) {
            Ok(file) => file,
            Err(err) if err.kind() == io::ErrorKind::NotFound => return Ok(None),
            Err(err) => return Err(err),
        };
        let mut header = [0u8; HEADER_LEN];
        file.read_exact_at(&mut header, 0)?;
        if header[..8] != MAGIC {
            return Ok(None); // another format version: rebuild
        }
        let mut r = Reader(&header[8..]);
        let (built, n_files, n_dirs, n_ignores, tables_len, dict_entries) =
            (r.u64()?, r.u64()?, r.u64()?, r.u64()?, r.u64()?, r.u64()?);
        let top_len = (dict_entries as usize).div_ceil(BLOCK) * 4;
        let mut head = vec![0u8; tables_len as usize + top_len];
        file.read_exact_at(&mut head, HEADER_LEN as u64)?;
        let mut r = Reader(&head);
        let (files, dirs, ignores) = (r.table(n_files)?, r.table(n_dirs)?, r.table(n_ignores)?);
        let top = r.0.as_chunks::<4>().0.iter().map(|c| u32::from_le_bytes(*c)).collect();
        let dict_off = HEADER_LEN as u64 + head.len() as u64;
        let post_off = dict_off + dict_entries * DICT_ENTRY as u64;
        Ok(Some(Self {
            file,
            root: root.to_path_buf(),
            built,
            files,
            dirs,
            ignores,
            top,
            dict_entries,
            dict_off,
            post_off,
        }))
    }

    /// File ids whose folded content has `gram`, ascending.
    fn posting(&self, gram: u32) -> io::Result<Vec<u32>> {
        let block = self.top.partition_point(|&first| first <= gram);
        if block == 0 {
            return Ok(Vec::new());
        }
        let start = (block - 1) * BLOCK;
        let len = BLOCK.min(self.dict_entries as usize - start);
        let mut dict = vec![0u8; len * DICT_ENTRY];
        self.file.read_exact_at(&mut dict, self.dict_off + (start * DICT_ENTRY) as u64)?;
        let entry = |i: usize| &dict[i * DICT_ENTRY..(i + 1) * DICT_ENTRY];
        let key = |i: usize| u32::from_le_bytes([entry(i)[0], entry(i)[1], entry(i)[2], entry(i)[3]]);
        let Ok(found) = (0..len).collect::<Vec<_>>().binary_search_by_key(&gram, |&i| key(i)) else {
            return Ok(Vec::new());
        };
        let mut r = Reader(&entry(found)[4..]);
        let (bytes, offset) = (r.u32()? as usize, r.u64()?);
        let mut data = vec![0u8; bytes];
        self.file.read_exact_at(&mut data, self.post_off + offset)?;
        let (mut ids, mut pos, mut last) = (Vec::new(), 0, 0);
        while pos < data.len() {
            last += read_varint(&data, &mut pos);
            ids.push(last);
        }
        Ok(ids)
    }

    /// Files that can satisfy `query`, ascending. `None` means "every file".
    pub fn candidates(&self, query: &LitQuery) -> io::Result<Option<Vec<u32>>> {
        let parts = |queries: &[LitQuery]| queries.iter().map(|q| self.candidates(q)).collect::<io::Result<Vec<_>>>();
        Ok(match query {
            LitQuery::All => None,
            LitQuery::Lit(literal) => self.with_literal(literal)?,
            LitQuery::And(queries) => parts(queries)?.into_iter().flatten().reduce(intersect),
            // An empty `Or` is a regex that cannot match: no candidates, not "every file".
            LitQuery::Or(queries) => parts(queries)?.into_iter().collect::<Option<Vec<_>>>().map(|lists| {
                let mut ids = lists.concat();
                ids.sort_unstable();
                ids.dedup();
                ids
            }),
        })
    }

    /// Files whose folded content can contain the folded `literal`: the ones that have all its trigrams.
    /// `None` means "every file" (a literal under three bytes has no trigram).
    fn with_literal(&self, literal: &[u8]) -> io::Result<Option<Vec<u32>>> {
        let mut grams: Vec<u32> = literal.windows(3).map(trigram).collect();
        grams.sort_unstable();
        grams.dedup();
        let mut lists = grams.into_iter().map(|g| self.posting(g)).collect::<io::Result<Vec<_>>>()?;
        lists.sort_by_key(Vec::len);
        Ok(lists.into_iter().reduce(intersect))
    }

    pub fn all(&self) -> impl Iterator<Item = u32> {
        0..self.files.len() as u32
    }

    /// Ids of the files that are searched on every query, whatever the trigrams say.
    pub fn always(&self) -> impl Iterator<Item = u32> + '_ {
        (0u32..).zip(&self.files).filter(|(_, f)| f.flags & FLAG_ALWAYS != 0).map(|(id, _)| id)
    }

    /// Compares the index with the disk using `stat` only. `None`: an ignore file changed, so the file list
    /// itself is in doubt and the index must be rebuilt.
    pub fn delta(&self) -> Option<Delta> {
        let same = |e: &Entry| {
            Entry::stat(&self.root.join(&e.path), String::new())
                .is_ok_and(|now| now.mtime == e.mtime && now.size == e.size)
        };
        if !self.ignores.iter().all(same) {
            return None;
        }
        crate::scope::trace("stat ignore files");
        let racy = self.built.saturating_sub(RACY_NS);
        let stale = par_filter(&self.files, |f| f.mtime >= racy || !same(f));
        crate::scope::trace("stat files");
        let mut added = Vec::new();
        for dir in par_filter(&self.dirs, |d| d.mtime >= racy || !same(d)) {
            let dir = &self.dirs[dir as usize].path;
            // A new entry appeared in or vanished from this directory. List it again; a new subdirectory is
            // not in `dirs`, so walk it whole.
            let (files, subdirs) = walk(&self.root, &self.root.join(dir), Some(1));
            let known = |table: &[Entry], path: &str| table.binary_search_by(|e| e.path.as_str().cmp(path)).is_ok();
            added.extend(files.into_iter().filter(|f| !known(&self.files, &f.path)).map(|f| f.path));
            for sub in subdirs.iter().filter(|s| s.path != *dir && !known(&self.dirs, &s.path)) {
                added.extend(walk(&self.root, &self.root.join(&sub.path), None).0.into_iter().map(|f| f.path));
            }
        }
        added.sort_unstable();
        added.dedup();
        crate::scope::trace("stat dirs");
        Some(Delta { stale, added })
    }
}

/// The ids in both ascending lists.
fn intersect(mut ids: Vec<u32>, other: Vec<u32>) -> Vec<u32> {
    let mut other = other.into_iter().peekable();
    ids.retain(|id| {
        while other.next_if(|o| o < id).is_some() {}
        other.peek() == Some(id)
    });
    ids
}

/// Indexes of the items that pass `keep`, ascending. `stat`-bound, so it runs on all cores.
fn par_filter<T: Sync>(items: &[T], keep: impl Fn(&T) -> bool + Sync) -> Vec<u32> {
    let threads = std::thread::available_parallelism().map_or(1, std::num::NonZero::get);
    let chunk = items.len().div_ceil(threads).max(512);
    std::thread::scope(|scope| {
        let keep = &keep;
        let workers: Vec<_> = items
            .chunks(chunk)
            .enumerate()
            .map(|(n, part)| {
                scope.spawn(move || {
                    (0u32..)
                        .zip(part)
                        .filter(|(_, item)| keep(item))
                        .map(|(i, _)| (n * chunk) as u32 + i)
                        .collect::<Vec<_>>()
                })
            })
            .collect();
        workers.into_iter().flat_map(|w| w.join().expect("stat worker panicked")).collect()
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn temp_repo(name: &str) -> PathBuf {
        let root = std::env::temp_dir().join(format!("ng-index-test-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        std::fs::create_dir_all(root.join("src/deep")).unwrap();
        std::fs::write(root.join("src/a.rs"), "fn useEffect() {}\n").unwrap();
        std::fs::write(root.join("src/deep/b.rs"), "const KELVIN: &str = \"\u{212A}iss\";\n").unwrap();
        std::fs::write(root.join("c.txt"), "nothing here\0useEffect after a NUL byte\n").unwrap();
        std::fs::write(root.join("utf16.txt"), [0xFF, 0xFE, b'u', 0, b's', 0, b'e', 0]).unwrap();
        root
    }

    fn open(root: &Path) -> Index {
        let at = root.with_extension("idx");
        build(root, &at).unwrap();
        let index = Index::open(root, &at).unwrap().unwrap();
        std::fs::remove_file(at).unwrap();
        index
    }

    fn names(index: &Index, ids: &[u32]) -> Vec<String> {
        ids.iter().map(|&id| index.files[id as usize].path.clone()).collect()
    }

    #[test]
    fn literal_candidates_fold_case_and_stop_at_nul() {
        let root = temp_repo("literal");
        let index = open(&root);
        assert_eq!(names(&index, &index.with_literal(b"useeffect").unwrap().unwrap()), ["src/a.rs"]);
        assert_eq!(names(&index, &index.with_literal(b"kiss").unwrap().unwrap()), ["src/deep/b.rs"]);
        assert_eq!(index.with_literal(b"zzzz").unwrap(), Some(Vec::new()));
        assert_eq!(index.with_literal(b"ab").unwrap(), None);
        assert_eq!(names(&index, &index.always().collect::<Vec<_>>()), ["utf16.txt"]);
        std::fs::remove_dir_all(root).unwrap();
    }

    #[test]
    fn delta_sees_modified_removed_and_added_files() {
        let root = temp_repo("delta");
        let mut index = open(&root);
        // Pretend the index is old, or every file counts as racy and so as stale.
        index.built += 10 * RACY_NS;
        let delta = index.delta().unwrap();
        assert_eq!((delta.stale.len(), delta.added.len()), (0, 0), "{delta:?}");

        std::fs::write(root.join("src/a.rs"), "fn changed_and_longer() {}\n").unwrap();
        std::fs::remove_file(root.join("c.txt")).unwrap();
        std::fs::write(root.join("src/deep/new.rs"), "new\n").unwrap();
        std::fs::create_dir(root.join("fresh")).unwrap();
        std::fs::write(root.join("fresh/x.rs"), "x\n").unwrap();
        let delta = index.delta().unwrap();
        assert_eq!(names(&index, &delta.stale), ["c.txt", "src/a.rs"]);
        assert_eq!(delta.added, ["fresh/x.rs", "src/deep/new.rs"]);

        std::fs::write(root.join(".ignore"), "fresh/\n").unwrap();
        // A new ignore file shows as a changed directory, not as an ignore-file change: the walk applies it.
        assert_eq!(index.delta().unwrap().added, ["src/deep/new.rs"]);
        let index = open(&root);
        std::fs::write(root.join(".ignore"), "fresh/\nsrc/deep/\n").unwrap();
        assert!(index.delta().is_none());
        std::fs::remove_dir_all(root).unwrap();
    }
}
