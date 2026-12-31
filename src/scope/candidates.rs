use std::borrow::Cow;
use std::collections::HashMap;
use std::ffi::OsStr;
use std::ops::Range;
use std::path::{Path, PathBuf};

use anyhow::Result;
use ignore::Match;
use ignore::overrides::Override;
use ignore::types::Types;

use super::{BigFile, Scope, Target, is_below, trace};
use crate::grep::SPLIT_MIN;
use crate::index::{self, FLAG_HIDDEN, FLAG_IGNORED, Index, Part, Stamp};
use crate::litquery::LitQuery;

/// The files to search in one part of the index, as targets one after the other.
struct Picks<'a> {
    index: &'a Index,
    rows: index::Files<'a>,
    /// Ascending.
    ids: Vec<u32>,
    changed: HashMap<u32, Stamp>,
    /// Where the ids of the current start directory are that are still to come, without the next one.
    rest: Range<usize>,
    next: Option<Target>,
}

impl Picks<'_> {
    fn start(&mut self, root: &Root) -> std::io::Result<()> {
        let below = self.index.below(&root.dir)?;
        let at = |id: u32| self.ids.partition_point(|other| *other < id);
        self.rest = at(below.start)..at(below.end);
        self.advance(root).map(drop)
    }

    fn next_path(&self) -> Option<&str> {
        self.next.as_ref().map(|target| &*target.path)
    }

    /// Takes the next target and reads the one after it.
    fn advance(&mut self, root: &Root) -> std::io::Result<Option<Target>> {
        let next = match self.rest.next() {
            Some(at) => Some(self.target(self.ids[at], root)?),
            None => None,
        };
        Ok(std::mem::replace(&mut self.next, next))
    }

    fn target(&mut self, id: u32, root: &Root) -> std::io::Result<Target> {
        let file = self.rows.at(id)?;
        let (stamp, changed) = (file.stamp(id), self.changed.get(&id));
        let is_known = changed.is_none() && stamp.size >= SPLIT_MIN && !stamp.is_racy(self.index.built);
        let big = || Box::new(BigFile { stamp, is_text: index::is_text(file.flags(id)) });
        let path = root.show(file.path(id));
        Ok(Target { path, size: changed.unwrap_or(&stamp).size, text: is_known.then(big) })
    }
}

/// A start directory of the search.
struct Root {
    /// Relative to the index root.
    dir: String,
    /// What ripgrep prints before a path below it.
    shown: String,
}

impl Root {
    fn show(&self, path: &str) -> String {
        [&self.shown, relative(path, &self.dir)].concat()
    }
}

impl Scope {
    /// The files that the walk finds in `dirs`. `None` when the walk of everything is better: there is an error to report,
    /// or so much to list that one thread is slow.
    /// shortcut: what the filters skip in there does not count, so one thread can have much to walk, count it when that
    /// shows up.
    fn walk_below(&self, mut dirs: Vec<PathBuf>, types: &Types) -> Result<Option<Vec<Target>>> {
        // It follows a link that it starts at, and the index may remember a directory that is something else by now.
        dirs.retain(|dir| dir.symlink_metadata().is_ok_and(|meta| meta.is_dir()));
        dirs.sort_unstable();
        dirs.dedup();
        let mut targets = Vec::new();
        if dirs.is_empty() {
            return Ok(Some(targets));
        }
        for (seen, entry) in self.walker_of(&dirs, types)?.build().enumerate() {
            let Some(entry) = entry.ok().filter(|_| seen < 1000) else { return Ok(None) };
            if entry.file_type().is_some_and(|kind| kind.is_file()) {
                let Some(path) = entry.path().to_str() else { return Ok(None) };
                targets.push(Target { path: path.to_owned(), size: 0, text: None });
            }
        }
        Ok(Some(targets))
    }

    /// Calls `each` with the files that can satisfy `query`, sorted by path. Returns whether the filters select any file.
    pub(super) fn candidates(
        &self,
        paths: &[PathBuf],
        query: &LitQuery,
        types: &Types,
        past_nul: bool,
        each: impl FnMut(Target),
    ) -> Result<Option<bool>> {
        // What some of the ignore files skip is not known, only what all of them do.
        let widened = self.follow || !self.no_ignore() && (self.ignore.vcs || self.ignore.parent);
        let narrowed = self.max_depth.is_some() || self.max_filesize.is_some();
        if widened || narrowed || std::env::var_os("NG_NO_INDEX").is_some() {
            return Ok(None);
        }
        let cwd = std::env::current_dir()?;
        // The repository that holds the search; `components` leaves out a slash at the end.
        let absolute = paths.first().filter(|path| path.is_absolute());
        let root = index::find_root(&absolute.map_or(cwd.clone(), |path| path.components().collect()));
        let Some(mut roots) = search_roots(paths, &cwd, &root) else { return Ok(None) };
        let Some(parts) = self.covered(&root, &roots, &cwd) else { return Ok(None) };
        let wanted: Vec<Part> = parts.iter().map(|part| part.part).collect();
        // `None` when the walk shows the globs absolute paths.
        let base = cwd.strip_prefix(&root).ok().and_then(Path::to_str);
        let base = base.filter(|base| roots.iter().all(|root| root.dir == *base || is_below(&root.dir, base)));
        let filters = Filters {
            overrides: self.overrides()?,
            types,
            root: &root,
            base,
            hidden: self.hidden(),
            no_ignore: self.no_ignore(),
            hidden_dirs: parts.iter().find(|part| part.part == Part::Hidden),
        };
        let dirs: Vec<&str> = roots.iter().map(|root| &*root.dir).collect();
        let shown = |path: &str| Some(roots.iter().find(|root| is_below(path, &root.dir))?.show(path));
        // The files of each part, and the ones that no part has.
        let (mut picks, mut more, mut any, mut is_outdated) = (Vec::new(), Vec::new(), false, false);
        // Directories that the filters select and the index knows nothing about.
        let (mut to_walk, mut has_new) = (Vec::new(), false);
        for index in &parts {
            let mut rows = index.files();
            let (mut ids, skipped) = match filters.pick(index, &mut rows, &dirs, query, past_nul) {
                Ok(picked) => picked,
                Err(err) => {
                    unusable(&root, &err);
                    return Ok(None);
                }
            };
            trace("pick");
            // The file list itself is in doubt.
            let Some(delta) = index.delta_below(&dirs, &skipped) else {
                rebuild(&root, &wanted);
                return Ok(None);
            };
            if !filters.hidden && !filters.no_ignore && index.part == Part::Hidden {
                // Whether an ignore rule shows a new directory although its name starts with a dot is not known.
                let is_unknown = |dir: &str| is_dot(dir) && index.dirs.position(dir).is_none();
                if delta.added.iter().any(|(path, _)| dirs_above(path, "").any(is_unknown)) {
                    rebuild(&root, &wanted);
                    return Ok(None);
                }
            }
            is_outdated |= index.is_outdated(&delta);
            ids.extend(delta.changed.keys().filter(|id| skipped.binary_search(id).is_ok()));
            ids.sort_unstable();
            let added = delta.added.iter().filter_map(|(path, flags)| {
                let root = dirs.iter().find(|root| is_below(path, root))?;
                let selected = filters.select(path, *flags, root, &mut (String::new(), true));
                selected.then(|| Some(Target { path: shown(path)?, size: 0, text: None }))?
            });
            let is_there = |id: &u32| !delta.gone.contains(id);
            any |= skipped.iter().any(is_there);
            more.extend(added);
            ids.retain(is_there);
            any |= !ids.is_empty();
            picks.push(Picks { index, rows, ids, changed: delta.changed, rest: 0..0, next: None });
            if filters.overrides.num_whitelists() == 0 && !filters.hidden && !filters.no_ignore {
                continue;
            }
            let now = delta.pruned.iter().map(|(dir, flags)| (&**dir, *flags));
            for (dir, flags) in index.pruned.iter().map(|dir| (dir.path, dir.flags)).chain(now) {
                let Some(root) = dirs.iter().find(|root| is_below(dir, root)) else { continue };
                let glob = filters.overrides.matched(&*filters.glob_path(dir), true);
                // Newer than the index of such directories, or else that has its files.
                let is_new = glob.is_none()
                    && (filters.hidden || flags != FLAG_HIDDEN && !is_dot(dir))
                    && (filters.no_ignore || flags == FLAG_HIDDEN);
                // A glob that selects a directory brings back all of it.
                if (is_new || glob.is_whitelist()) && !knows(&parts, dir) && filters.enters_parent(dir, root) {
                    to_walk.extend(shown(dir).map(PathBuf::from));
                    has_new |= is_new;
                }
            }
        }
        let walked = self.walk_below(to_walk, types)?;
        if is_outdated || walked.is_none() && has_new {
            rebuild(&root, &wanted);
        }
        let Some(walked) = walked else { return Ok(None) };
        more.extend(walked);
        more.sort_unstable_by(|a, b| a.path.cmp(&b.path));
        any |= !more.is_empty();
        trace("candidates");
        merge(&mut roots, &mut picks, more, each)?;
        Ok(Some(any))
    }

    /// An index can answer only if it covers every requested root.
    fn covered(&self, root: &Path, roots: &[Root], cwd: &Path) -> Option<Vec<Index>> {
        let (parts, missing) = match self.open(root, roots) {
            Ok(Some(opened)) => opened,
            Ok(None) => return None,
            Err(err) => {
                unusable(root, &err);
                return None;
            }
        };
        if !missing.is_empty() {
            // Walk this time and have the index ready for the next query.
            rebuild(root, &missing);
            return None;
        }
        trace("index open");
        // No ignore rule counts, so it does not matter where the search starts.
        let is_covered =
            |dir: &str| if self.no_ignore() { knows(&parts, dir) } else { Index::covers(&parts, cwd, dir) };
        roots.iter().all(|root| is_covered(&root.dir)).then_some(parts)
    }

    /// The parts of the index of the repository `root` that a search in `roots` needs, and the ones that are missing.
    /// `None` when one will never be there.
    fn open(&self, root: &Path, roots: &[Root]) -> std::io::Result<Option<(Vec<Index>, Vec<Part>)>> {
        let path = index::index_path(root);
        let Some(index) = Index::open_lean(root, &path)? else {
            let wider = [(self.hidden(), Part::Hidden), (self.no_ignore(), Part::Ignored)];
            let wider = wider.into_iter().filter_map(|(is_wanted, part)| is_wanted.then_some(part));
            return Ok(Some((Vec::new(), [Part::Visible].into_iter().chain(wider).collect())));
        };
        let (mut parts, mut missing) = (vec![index], Vec::new());
        for part in [Part::Ignored, Part::Hidden] {
            let is_wanted = match part {
                Part::Ignored => self.no_ignore(),
                // A search can start in a hidden directory without the flag.
                _ => {
                    self.hidden()
                        || roots.iter().any(|root| !knows(&parts, &root.dir) && parts[0].is_in_hidden(&root.dir))
                }
            };
            if is_wanted {
                if part == Part::Ignored && index::is_refused(&path) {
                    return Ok(None);
                }
                match parts[0].open_lean_part(&path, part)? {
                    Some(index) => parts.push(index),
                    None => missing.push(part),
                }
            }
        }
        Ok(Some((parts, missing)))
    }
}

fn unusable(root: &Path, err: &std::io::Error) {
    eprintln!("ng: the index is not used: {err}");
    rebuild(root, &[]);
}

/// Merge the sorted results of the index parts and the walk in path order.
fn merge(
    roots: &mut [Root],
    picks: &mut [Picks<'_>],
    more: Vec<Target>,
    mut each: impl FnMut(Target),
) -> std::io::Result<()> {
    // No start directory is inside of another, so what is below one comes before all that is below the next.
    roots.sort_unstable_by(|a, b| a.shown.cmp(&b.shown));
    let mut more = more.into_iter().peekable();
    for root in roots {
        for part in &mut *picks {
            part.start(root)?;
        }
        while let Some(first) =
            picks.iter_mut().filter(|part| part.next.is_some()).min_by(|a, b| a.next_path().cmp(&b.next_path()))
        {
            let Some(target) = first.advance(root)? else { break };
            while let Some(more) = more.next_if(|more| more.path <= target.path) {
                // The walk below a hidden directory also finds the ignored ones there that a part has.
                if more.path != target.path {
                    each(more);
                }
            }
            each(target);
        }
    }
    more.for_each(each);
    Ok(())
}

/// Whether one of the `parts` has what is in the directory `dir`.
fn knows(parts: &[Index], dir: &str) -> bool {
    parts.iter().any(|part| part.dirs.position(dir).is_some())
}

/// Whether the name of the file or directory at `path` makes it hidden.
fn is_dot(path: &str) -> bool {
    path.rsplit('/').next().is_some_and(|name| name.starts_with('.'))
}

/// The directories on the way from `root` to `path`, without both.
fn dirs_above<'a>(path: &'a str, root: &str) -> impl Iterator<Item = &'a str> {
    let below = relative(path, root);
    let skipped = path.len() - below.len();
    below.match_indices('/').map(move |(at, _)| &path[..skipped + at])
}

/// Starts a build of the text index in the background, and of the semantic one if there is one: that costs much more, so
/// only `ng search` starts the first. If one of the other `parts` is wanted, it builds that, and the text index only if it
/// is out of date.
fn rebuild(root: &Path, parts: &[Part]) {
    let (hidden, ignored) = (parts.contains(&Part::Hidden), parts.contains(&Part::Ignored));
    let mut args: Vec<&OsStr> = vec![root.as_ref()];
    if hidden || ignored || !index::index_path(root).with_extension("sem").exists() {
        args.extend(["--only".as_ref(), "text".as_ref()] as [&OsStr; 2]);
    }
    args.extend(hidden.then_some::<&OsStr>("--hidden".as_ref()));
    args.extend(ignored.then_some::<&OsStr>("--no-ignore".as_ref()));
    index::spawn_build(root, &args);
}

/// The filter flags, for paths relative to the index root.
struct Filters<'a> {
    overrides: Override,
    types: &'a Types,
    /// The index root.
    root: &'a Path,
    /// The current directory, which globs are relative to, when the search stays inside of it.
    base: Option<&'a str>,
    /// `--hidden`
    hidden: bool,
    /// `--no-ignore`
    no_ignore: bool,
    /// The part of the index that knows which hidden directories are in others.
    hidden_dirs: Option<&'a Index>,
}

impl Filters<'_> {
    /// Search the first list unconditionally and the second only if a file changed.
    fn pick(
        &self,
        index: &Index,
        rows: &mut index::Files<'_>,
        dirs: &[&str],
        query: &LitQuery,
        past_nul: bool,
    ) -> std::io::Result<(Vec<u32>, Vec<u32>)> {
        let picked = index.candidates(query)?;
        let (mut ids, mut skipped) = (Vec::new(), Vec::new());
        for dir in dirs {
            let mut last = (String::new(), true);
            for id in index.below(dir)? {
                let file = rows.at(id)?;
                let flags = file.flags(id);
                if self.select(file.path(id), flags, dir, &mut last) {
                    let is_picked = picked.as_ref().is_none_or(|picked| picked.binary_search(&id).is_ok());
                    let is_searched = is_picked || index::is_unknown(flags, past_nul);
                    if is_searched { &mut ids } else { &mut skipped }.push(id);
                }
            }
        }
        ids.sort_unstable();
        skipped.sort_unstable();
        Ok((ids, skipped))
    }

    /// `path` as the globs see it. They cut the current directory off an absolute path themselves.
    fn glob_path<'a>(&self, path: &'a str) -> Cow<'a, Path> {
        match self.base {
            Some(base) => Cow::Borrowed(Path::new(relative(path, base))),
            None => Cow::Owned(self.root.join(path)),
        }
    }

    /// Whether the walk from `root` finds the file `path`. `last` is a directory and whether the walk enters it, for the
    /// next file in it: globs cost more than everything else here.
    fn select(&self, path: &str, flags: u8, root: &str, last: &mut (String, bool)) -> bool {
        // The same decision as `ignore::dir::Ignore::matched`: globs, then ignore rules, then types, then hidden.
        let by_glob = if self.overrides.is_empty() {
            Match::None
        } else {
            self.overrides.matched(&*self.glob_path(path), false).map(drop)
        };
        let selected = match by_glob {
            Match::Whitelist(()) => true,
            Match::Ignore(()) => false,
            Match::None => {
                (self.no_ignore || flags & FLAG_IGNORED == 0)
                    && match self.types.matched(path, false) {
                        Match::Whitelist(_) => true,
                        Match::Ignore(_) => false,
                        // An ignore rule can show a hidden file, and the flag knows that.
                        Match::None if !self.no_ignore => self.hidden || flags & FLAG_HIDDEN == 0,
                        Match::None => self.hidden || !is_dot(path),
                    }
            }
        };
        let enters_all = self.hidden || !self.no_ignore && self.hidden_dirs.is_none();
        if !selected || enters_all && self.overrides.is_empty() {
            return selected;
        }
        let dir = &path[..path.rfind('/').unwrap_or(0)];
        if last.0 != dir {
            dir.clone_into(&mut last.0);
            last.1 = self.enters_parent(path, root);
        }
        last.1
    }

    /// Whether the walk from `root` gets to the directory that holds `path`.
    fn enters_parent(&self, path: &str, root: &str) -> bool {
        dirs_above(path, root).all(|dir| {
            let glob = if self.overrides.is_empty() {
                Match::None
            } else {
                self.overrides.matched(&*self.glob_path(dir), true).map(drop)
            };
            match glob {
                Match::Whitelist(()) => true,
                Match::Ignore(()) => false,
                Match::None if self.hidden || !is_dot(dir) => true,
                Match::None => !self.no_ignore && self.hidden_dirs.is_none_or(|part| !part.hides(dir)),
            }
        })
    }
}

/// The start directories in the index root for `paths`, or `None` for a path that only a walk gets right: a file, a path
/// outside the root, one that is gone, an unusual spelling, or overlapping directories, whose files ripgrep searches twice.
fn search_roots(paths: &[PathBuf], cwd: &Path, root: &Path) -> Option<Vec<Root>> {
    let in_root = |path: &Path| Some(path.strip_prefix(root).ok()?.to_str()?.to_owned());
    if paths.is_empty() {
        return Some(vec![Root { dir: in_root(cwd)?, shown: String::new() }]);
    }
    let mut roots: Vec<Root> = Vec::new();
    for path in paths {
        let text = path.to_str().filter(|_| path.is_dir())?;
        let dir = if text == "." || text == "./" {
            in_root(cwd)?
        } else {
            let name = text.strip_prefix(if path.is_absolute() { "/" } else { "./" }).unwrap_or(text);
            let name = name.strip_suffix('/').unwrap_or(name);
            if name.split('/').any(|part| matches!(part, "" | "." | "..")) {
                return None;
            }
            if path.is_absolute() {
                // shortcut: through a symbolic link it walks, find its place in the index when that gets common.
                in_root(&path.canonicalize().ok().filter(|real| real == path)?)?
            } else {
                in_root(&cwd.join(name))?
            }
        };
        if roots.iter().any(|other| other.dir == dir || is_below(&other.dir, &dir) || is_below(&dir, &other.dir)) {
            return None;
        }
        roots.push(Root { dir, shown: format!("{}/", text.strip_suffix('/').unwrap_or(text)) });
    }
    Some(roots)
}

/// The part of `path` below the directory `dir` that holds it.
fn relative<'a>(path: &'a str, dir: &str) -> &'a str {
    if dir.is_empty() { path } else { &path[dir.len() + 1..] }
}
