use std::fs::{File, Metadata};
use std::io;
use std::ops::Range;
use std::os::unix::fs::MetadataExt;
use std::path::Path;

use super::{
    BLOCK, BLOCK_ROWS, Index, KIND_DIR, KIND_FILE, KIND_OTHER, RACY_NS, ROW, TICK_NS, checksum, invalid, read_section,
};

/// The identity and the state of a path. The default value, with kind 0, means that there is nothing at the path.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Stamp {
    pub(super) kind: u8,
    pub(super) dev: u64,
    pub(super) ino: u64,
    pub(super) ctime: u64,
    pub(super) mtime: u64,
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
    pub(super) fn stat(path: &Path) -> io::Result<Self> {
        Self::new(std::fs::metadata(path))
    }

    /// Whether a later change could have left the same stamp.
    pub fn is_racy(&self, built: u64) -> bool {
        self.mtime >= built.saturating_sub(RACY_NS) || self.changed_during(built)
    }

    pub(super) fn changed_during(&self, built: u64) -> bool {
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
    pub fn write(&self, out: &mut Vec<u8>) -> io::Result<()> {
        let Self { path, stamp, flags } = self;
        write_row(out, stamp, *flags, u32::try_from(path.len()).map_err(|_| invalid("path too long"))?);
        out.extend_from_slice(path.as_bytes());
        Ok(())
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
    pub(super) rows: Vec<u8>,
    pub(super) paths: String,
}

impl Table {
    pub(super) fn new(entries: &[Entry]) -> io::Result<Self> {
        u32::try_from(entries.len()).map_err(|_| invalid("too many rows"))?;
        let mut table = Self::default();
        for Entry { path, stamp, flags } in entries {
            table.paths.push_str(path);
            let end = u32::try_from(table.paths.len()).map_err(|_| invalid("too many files"))?;
            write_row(&mut table.rows, stamp, *flags, end);
        }
        Ok(table)
    }

    /// The table that names each block of this one by its first path, with the checksum as the size.
    pub(super) fn blocks(&self) -> io::Result<Self> {
        let entries = (0..self.len()).step_by(BLOCK).map(|first| {
            let rows = &self.rows[first as usize * ROW..];
            let rows = &rows[..rows.len().min(BLOCK * ROW)];
            let start = if first == 0 { 0 } else { self.end(first - 1) };
            let end = self.end(first + u32::try_from(rows.len() / ROW).expect("one block") - 1);
            let sum = checksum(checksum(u64::from(first), rows), &self.paths.as_bytes()[start..end]);
            Entry { path: self.path(first).to_owned(), stamp: Stamp { size: sum, ..Stamp::default() }, flags: 0 }
        });
        Self::new(&entries.collect::<Vec<_>>())
    }

    /// Reads a table whose size is checked, and advances `at` and `sum` over it.
    pub(super) fn read(file: &File, at: &mut u64, sum: &mut u64, rows: u64, paths: u64) -> io::Result<Self> {
        let rows = read_section(file, at, sum, rows * ROW as u64)?;
        Self::checked(0, 0, rows, read_section(file, at, sum, paths)?)
    }

    pub(super) fn checked(first: u32, base: usize, rows: Vec<u8>, paths: Vec<u8>) -> io::Result<Self> {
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
        u32::try_from(self.rows.len() / ROW).expect("validated row count")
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
    pub(super) fn partition_point(&self, is_before: impl Fn(&str) -> bool) -> u32 {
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
    pub(super) index: &'a Index,
    pub(super) block: Table,
}

impl Files<'_> {
    /// The part of the file table that has the row `id`.
    pub fn at(&mut self, id: u32) -> io::Result<&Table> {
        if self.index.files.ids().contains(&id) {
            return Ok(&self.index.files);
        }
        if !self.block.ids().contains(&id) {
            self.block = self.index.read_block(id / BLOCK_ROWS)?;
        }
        Ok(&self.block)
    }
}

/// The entry for `path` in a table that is sorted by path.
pub fn find<'a>(table: &'a Table, path: &str) -> Option<Entry<&'a str>> {
    table.get(table.position(path)?)
}
