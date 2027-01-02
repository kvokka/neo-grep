use std::ffi::OsStr;
use std::fs::{File, TryLockError};
use std::io::{self, Write};
use std::os::unix::fs::{FileExt, MetadataExt};
use std::path::{Path, PathBuf};

use super::freshness::par_filter_map;
use super::listing::{git_rules, global_excludes, list, utf8};
use super::postings::{build_postings, join_postings, posting_sum};
use super::table::{Entry, Stamp, Table};
use super::{
    BLOCK, DICT_ENTRY, DIR_GIT, DIR_HIDDEN, FLAG_HIDDEN, HEADER_LEN, IGNORE_FILES, Index, MAGIC, MAX_IGNORED_BYTES,
    Part, RULE_GLOBAL, RULE_LOCAL, checksum, hidden_path, ignored_path, index_path, invalid, now_ns,
};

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

/// Keep the launch lock until publication. With a bare filename a text build changes to the root, so
/// different launch locks can guard the same output. All writers there also lock the root directory
/// itself, including those that name it explicitly as their cache. Other repositories keep their own locks.
pub fn lock(root: &Path, path: &Path, build_text: bool) -> io::Result<Option<(File, Option<File>)>> {
    let cache = path.parent().unwrap_or(Path::new("."));
    std::fs::create_dir_all(cache)?;
    let launch = File::options().create(true).truncate(false).write(true).open(path.with_extension("lock"))?;
    let at_root = if cache.as_os_str().is_empty() {
        build_text || std::env::current_dir()? == root
    } else {
        cache.canonicalize()? == root
    };
    let shared = at_root.then(|| File::open(root)).transpose()?;
    for file in std::iter::once(&launch).chain(&shared) {
        match file.try_lock() {
            Ok(()) => {}
            Err(TryLockError::WouldBlock) => return Ok(None),
            Err(TryLockError::Error(err)) => return Err(err),
        }
    }
    Ok(Some((launch, shared)))
}

/// Write beside the destination, under the writer lock. Check that the directory entry still
/// points to our open file before either publishing it or removing it after an error.
pub fn publish(path: &Path, write: impl FnOnce(&File) -> io::Result<()>) -> io::Result<()> {
    let directory = path.parent().unwrap_or(Path::new("."));
    let temp = tempfile::Builder::new().prefix(".ng-").rand_bytes(16).tempfile_in(directory)?;
    let (file, name) = temp.keep()?;
    let check = || {
        let owned = file.metadata()?;
        let entry = name.symlink_metadata()?;
        if (owned.dev(), owned.ino()) != (entry.dev(), entry.ino()) {
            return Err(invalid("temporary index was replaced"));
        }
        Ok(())
    };
    let cleanup = |error: io::Error| match check().and_then(|()| std::fs::remove_file(&name)) {
        Ok(()) => error,
        Err(problem) => io::Error::new(error.kind(), format!("{error}; cannot clean up {}: {problem}", name.display())),
    };
    write(&file).map_err(cleanup)?;
    check()?;
    std::fs::rename(&name, path).map_err(cleanup)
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
    if let Err(error) = &built
        && let Some(cause) = error.get_ref()
        && cause.is::<IgnoredLimit>()
    {
        // Empty: no query asks for it again. Not emptied in place, where a search can be reading the old one.
        if let Err(problem) = publish(&path, |_| Ok(())) {
            return Err(io::Error::new(error.kind(), format!("{error}; cannot write refusal marker: {problem}")));
        }
    }
    built
}

/// Whether the ignored directories next to the index at `path` are too large for an index.
pub fn is_refused(path: &Path) -> bool {
    ignored_path(path).metadata().is_ok_and(|meta| meta.len() == 0)
}

// A filesystem can also report FileTooLarge (EFBIG). Only our own limit merits a marker.
#[derive(Debug)]
struct IgnoredLimit;

impl std::fmt::Display for IgnoredLimit {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        f.write_str("there is too much in them")
    }
}

impl std::error::Error for IgnoredLimit {}

pub(super) fn too_large() -> io::Error {
    io::Error::new(io::ErrorKind::FileTooLarge, IgnoredLimit)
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

    publish(path, |file| {
        let mut out = io::BufWriter::new(file);
        out.write_all(&[0; HEADER_LEN])?;
        let sections = || tables.iter().flat_map(|table| [&*table.rows, table.paths.as_bytes()]);
        [&*files.rows, files.paths.as_bytes()]
            .into_iter()
            .chain(sections())
            .try_for_each(|part| out.write_all(part))?;
        // Written as they are joined: all of them in memory would double what the build takes.
        let mut dict = Vec::new();
        let mut offset = 0u64;
        join_postings(&lists, |gram, data| {
            let len = u32::try_from(data.len()).map_err(|_| invalid("posting list is too long"))?;
            dict.extend_from_slice(&gram.to_le_bytes());
            dict.extend_from_slice(&len.to_le_bytes());
            dict.extend_from_slice(&offset.to_le_bytes());
            dict.extend_from_slice(&posting_sum(gram, data).to_le_bytes());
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
        let lens =
            [&files].into_iter().chain(&tables).flat_map(|table| [u64::from(table.len()), table.paths.len() as u64]);
        for n in lens.chain([(dict.len() / DICT_ENTRY) as u64, offset, built]) {
            header.extend_from_slice(&n.to_le_bytes());
        }
        header.extend_from_slice(&sections().chain([&*top]).fold(0, checksum).to_le_bytes());
        header.extend_from_slice(&checksum(0, &header).to_le_bytes());
        let out = out.into_inner()?;
        out.write_all_at(&header, 0)?;
        out.sync_data()
    })
}
