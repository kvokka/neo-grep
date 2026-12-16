//! Which files a search covers: ripgrep's filter flags, answered by the index when it can be and by a walk
//! of the tree otherwise.

use std::borrow::Cow;
use std::collections::HashMap;
use std::ffi::OsStr;
use std::ops::Range;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Mutex, PoisonError};
use std::time::Instant;

use anyhow::{Context, Result};
use clap::{Arg, ArgAction, ArgMatches};
use ignore::overrides::{Override, OverrideBuilder};
use ignore::types::{Types, TypesBuilder};
use ignore::{Match, WalkBuilder};

use crate::grep::SPLIT_MIN;
use crate::index::{self, FLAG_HIDDEN, FLAG_IGNORED, Index, Part, Stamp};
use crate::litquery::LitQuery;

/// Flags keep ripgrep's names and meaning.
#[derive(clap::Args)]
#[allow(clippy::struct_excessive_bools)] // one bool per ripgrep flag
pub struct Scope {
    #[command(flatten)]
    types: TypeFlags,
    /// Include or exclude (with a leading `!`) paths by glob
    #[arg(short = 'g', long = "glob", allow_hyphen_values = true)]
    globs: Vec<String>,
    /// --glob, case-insensitive. These count more than any --glob
    #[arg(long = "iglob", value_name = "GLOB", allow_hyphen_values = true)]
    iglobs: Vec<String>,
    /// Search hidden files
    #[arg(short = '.', long)]
    hidden: bool,
    /// Do not respect ignore files
    #[arg(long)]
    no_ignore: bool,
    /// Do not respect the ignore files of git
    #[arg(long)]
    no_ignore_vcs: bool,
    /// Do not respect ignore files in the directories above
    #[arg(long)]
    no_ignore_parent: bool,
    /// Follow symbolic links
    #[arg(short = 'L', long)]
    follow: bool,
    /// Descend at most this many directories
    #[arg(short = 'd', long, alias = "maxdepth", value_name = "NUM")]
    max_depth: Option<usize>,
    /// Skip files larger than this many bytes; K, M and G are allowed as a suffix
    #[arg(long, value_name = "SIZE", value_parser = parse_size)]
    max_filesize: Option<u64>,
    /// -u = --no-ignore, -uu adds --hidden, -uuu adds binary files
    #[arg(short = 'u', long, action = ArgAction::Count, value_parser = clap::value_parser!(u8).range(..=3))]
    pub unrestricted: u8,
    /// Worker threads (default and 0: number of cores, at most 8)
    #[arg(short = 'j', long)]
    threads: Option<usize>,
}

/// ripgrep's format of a size.
fn parse_size(text: &str) -> Result<u64, String> {
    let (digits, unit) = match text.strip_suffix(['K', 'M', 'G']) {
        Some(digits) if text.ends_with('K') => (digits, 1 << 10),
        Some(digits) if text.ends_with('M') => (digits, 1 << 20),
        Some(digits) => (digits, 1 << 30),
        None => (text, 1),
    };
    let size = digits.parse().ok().filter(|_| !digits.starts_with('+')).and_then(|size: u64| size.checked_mul(unit));
    size.ok_or_else(|| "expected digits and an optional K, M or G".to_owned())
}

/// `-t` (true) and `-T` (false) in the order given: the last one that matches a file decides.
struct TypeFlags(Vec<(String, bool)>);

impl clap::Args for TypeFlags {
    fn augment_args(command: clap::Command) -> clap::Command {
        let flag = |id, short, help| Arg::new(id).short(short).long(id).help(help).action(ArgAction::Append);
        command
            .arg(flag("type", 't', "Search only files of this type (e.g. ts, rust, md)").value_name("TYPE"))
            .arg(flag("type-not", 'T', "Skip files of this type").value_name("TYPE"))
    }

    fn augment_args_for_update(command: clap::Command) -> clap::Command {
        Self::augment_args(command)
    }
}

impl clap::FromArgMatches for TypeFlags {
    fn from_arg_matches(matches: &ArgMatches) -> Result<Self, clap::Error> {
        let given = |id, select| {
            let names = matches.get_many::<String>(id).into_iter().flatten().cloned();
            matches.indices_of(id).into_iter().flatten().zip(names.map(move |name| (name, select)))
        };
        let mut flags: Vec<_> = given("type", true).chain(given("type-not", false)).collect();
        flags.sort_unstable();
        Ok(Self(flags.into_iter().map(|(_, flag)| flag).collect()))
    }

    fn update_from_arg_matches(&mut self, matches: &ArgMatches) -> Result<(), clap::Error> {
        *self = Self::from_arg_matches(matches)?;
        Ok(())
    }
}

/// A file to search, relative to the current directory and spelled as ripgrep shows it.
pub struct Target {
    pub path: String,
    /// 0 when unknown.
    pub size: u64,
    /// For a big file that can be searched in pieces.
    pub text: Option<Box<BigFile>>,
}

/// What is known of a file as long as it is in the state `stamp`.
pub struct BigFile {
    pub stamp: Stamp,
    /// Else it has a NUL byte, or nobody has looked.
    pub is_text: bool,
}

/// What the index knows about a query.
pub struct Found {
    /// The files that can match, sorted by path.
    pub targets: Vec<Target>,
    /// Whether the filters select any file at all, also one that cannot match.
    pub any: bool,
}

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

/// ripgrep's walk over `paths`. The index lists files with this too, so that both see the same tree.
pub fn base_walker(paths: &[PathBuf], hidden: bool, respect_ignore: bool) -> WalkBuilder {
    let mut builder = WalkBuilder::from_iter(paths);
    builder
        .hidden(!hidden)
        .parents(respect_ignore)
        .ignore(respect_ignore)
        .git_ignore(respect_ignore)
        .git_global(respect_ignore)
        .git_exclude(respect_ignore);
    if respect_ignore {
        builder.add_custom_ignore_filename(".rgignore");
    }
    builder
}

impl Scope {
    pub fn threads(&self) -> usize {
        let default = || std::thread::available_parallelism().map_or(1, |n| n.get().min(8));
        self.threads.filter(|&n| n > 0).unwrap_or_else(default)
    }

    /// Whether hidden files are searched.
    pub fn hidden(&self) -> bool {
        self.hidden || self.unrestricted >= 2
    }

    fn no_ignore(&self) -> bool {
        self.no_ignore || self.unrestricted >= 1
    }

    fn types(&self) -> Result<Types> {
        if self.types.0.is_empty() {
            return Ok(Types::empty());
        }
        let mut types = TypesBuilder::new();
        types.add_defaults();
        for (name, select) in &self.types.0 {
            if *select {
                types.select(name)
            } else {
                types.negate(name)
            };
        }
        types.build().context("unknown file type")
    }

    fn overrides(&self) -> Result<Override> {
        let mut overrides = OverrideBuilder::new(std::env::current_dir()?);
        for glob in &self.globs {
            overrides.add(glob)?;
        }
        overrides.case_insensitive(true)?; // for the globs from here on
        for glob in &self.iglobs {
            overrides.add(glob)?;
        }
        Ok(overrides.build()?)
    }

    /// The walk over `paths` that ripgrep would do with these flags. No path means the current directory.
    pub fn walker(&self, paths: &[PathBuf]) -> Result<WalkBuilder> {
        let here = [PathBuf::from("./")];
        let paths = if paths.is_empty() { &here } else { paths };
        let mut builder = base_walker(paths, self.hidden(), !self.no_ignore());
        builder.threads(self.threads()).types(self.types()?).overrides(self.overrides()?);
        builder.follow_links(self.follow).max_depth(self.max_depth).max_filesize(self.max_filesize);
        if self.no_ignore_vcs {
            builder.git_ignore(false).git_global(false).git_exclude(false);
        }
        if self.no_ignore_parent {
            builder.parents(false);
        }
        Ok(builder)
    }

    /// `walker` for a search in files of `types`, unless `-t` says otherwise.
    pub fn walker_of(&self, paths: &[PathBuf], types: &Types) -> Result<WalkBuilder> {
        let mut builder = self.walker(paths)?;
        if self.types.0.is_empty() {
            builder.types(types.clone());
        }
        Ok(builder)
    }

    /// Calls `each` with every file under `paths` according to the index, sorted by path. Returns `None` when the index
    /// cannot answer; the caller then walks the tree as ripgrep does. No path means the current directory, shown without
    /// the `./` prefix that an explicit `.` gets. There can be many, so that they are not held at once.
    pub fn list(&self, paths: &[PathBuf], each: impl FnMut(Target)) -> Result<Option<()>> {
        Ok(self.candidates(paths, &LitQuery::All, &self.types()?, false, each)?.map(drop))
    }

    /// The files under `paths` that can satisfy `query`, and whether the filters select any file. With `past_nul` for a
    /// search that does not stop at NUL bytes. `None` as in `list`.
    pub fn find(&self, paths: &[PathBuf], query: &LitQuery, past_nul: bool) -> Result<Option<Found>> {
        let mut targets = Vec::new();
        let any = self.candidates(paths, query, &self.types()?, past_nul, |target| targets.push(target))?;
        Ok(any.map(|any| Found { targets, any }))
    }

    /// `find` for a search that does not stop at NUL bytes, as ripgrep does. `types` holds when there is no `-t`.
    pub fn indexed_past_nul(&self, paths: &[PathBuf], query: &LitQuery, types: &Types) -> Result<Option<Vec<Target>>> {
        let own = self.types()?;
        let types = if own.is_empty() { types } else { &own };
        let mut targets = Vec::new();
        Ok(self.candidates(paths, query, types, true, |target| targets.push(target))?.map(|_| targets))
    }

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
    #[allow(clippy::too_many_lines)] // one decision, with many ways to say no
    fn candidates(
        &self,
        paths: &[PathBuf],
        query: &LitQuery,
        types: &Types,
        past_nul: bool,
        mut each: impl FnMut(Target),
    ) -> Result<Option<bool>> {
        // What some of the ignore files skip is not known, only what all of them do.
        let widened = self.follow || !self.no_ignore() && (self.no_ignore_vcs || self.no_ignore_parent);
        let narrowed = self.max_depth.is_some() || self.max_filesize.is_some();
        if widened || narrowed || std::env::var_os("NG_NO_INDEX").is_some() {
            return Ok(None);
        }
        let cwd = std::env::current_dir()?;
        // The repository that holds the search; `components` leaves out a slash at the end.
        let absolute = paths.first().filter(|path| path.is_absolute());
        let root = index::find_root(&absolute.map_or(cwd.clone(), |path| path.components().collect()));
        let Some(mut roots) = search_roots(paths, &cwd, &root) else { return Ok(None) };
        let unusable = |err: &std::io::Error| {
            eprintln!("ng: the index is not used: {err}");
            rebuild(&root, &[]);
        };
        let (parts, missing) = match self.open(&root, &roots) {
            Ok(Some(opened)) => opened,
            Ok(None) => return Ok(None),
            Err(err) => {
                unusable(&err);
                return Ok(None);
            }
        };
        if !missing.is_empty() {
            // Walk this time and have the index ready for the next query.
            rebuild(&root, &missing);
            return Ok(None);
        }
        let wanted: Vec<Part> = parts.iter().map(|part| part.part).collect();
        trace("index open");
        // No ignore rule counts, so it does not matter where the search starts.
        let is_covered =
            |dir: &str| if self.no_ignore() { knows(&parts, dir) } else { Index::covers(&parts, &cwd, dir) };
        if !roots.iter().all(|root| is_covered(&root.dir)) {
            return Ok(None);
        }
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
            // `ids` are searched, whatever is in them now, and `skipped` only if they have changed.
            let mut pick = || {
                let picked = index.candidates(query)?;
                let (mut ids, mut skipped) = (Vec::new(), Vec::new());
                for dir in &dirs {
                    let mut last = (String::new(), true);
                    for id in index.below(dir)? {
                        let file = rows.at(id)?;
                        let flags = file.flags(id);
                        if filters.select(file.path(id), flags, dir, &mut last) {
                            let is_picked = picked.as_ref().is_none_or(|picked| picked.binary_search(&id).is_ok());
                            let is_searched = is_picked || index::is_unknown(flags, past_nul);
                            if is_searched { &mut ids } else { &mut skipped }.push(id);
                        }
                    }
                }
                ids.sort_unstable();
                skipped.sort_unstable();
                Ok((ids, skipped))
            };
            let (mut ids, skipped) = match pick() {
                Ok(picked) => picked,
                Err(err) => {
                    unusable(&err);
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
        // No start directory is inside of another, so what is below one comes before all that is below the next.
        roots.sort_unstable_by(|a, b| a.shown.cmp(&b.shown));
        let mut more = more.into_iter().peekable();
        for root in &roots {
            for part in &mut picks {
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
        Ok(Some(any))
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

/// Whether `path` is inside the directory `dir`. Both are relative to the index root, which is the empty path.
pub fn is_below(path: &str, dir: &str) -> bool {
    dir.is_empty() || path.strip_prefix(dir).is_some_and(|rest| rest.starts_with('/'))
}

/// The part of `path` below the directory `dir` that holds it.
fn relative<'a>(path: &'a str, dir: &str) -> &'a str {
    if dir.is_empty() { path } else { &path[dir.len() + 1..] }
}

/// Runs `work` on every target on up to `threads` threads and returns its results in the order of `targets`.
/// Each thread owns one state from `init`. The work must be worth a thread even for one file.
pub fn par_targets<S, T: Send>(
    threads: usize,
    targets: &[Target],
    init: impl Fn() -> S + Sync,
    work: impl Fn(&mut S, &Target) -> Option<T> + Sync,
) -> Vec<T> {
    run_workers(threads.min(targets.len()), targets, |target| target.size, init, work)
}

/// `par_targets` for any work items, also light ones; `weight` estimates the cost of an item.
pub fn par_map<I: Sync, S, T: Send>(
    threads: usize,
    items: &[I],
    weight: impl Fn(&I) -> u64,
    init: impl Fn() -> S + Sync,
    work: impl Fn(&mut S, &I) -> Option<T> + Sync,
) -> Vec<T> {
    // A thread costs more to start than a handful of small files costs to search.
    run_workers(threads.clamp(1, items.len() / 16 + 1), items, weight, init, work)
}

/// So many workers take the heaviest items first. With one, the items of middle size are left for the end.
const HEAVY: usize = 2;

fn run_workers<I: Sync, S, T: Send>(
    threads: usize,
    items: &[I],
    weight: impl Fn(&I) -> u64,
    init: impl Fn() -> S + Sync,
    work: impl Fn(&mut S, &I) -> Option<T> + Sync,
) -> Vec<T> {
    // The one huge item must not start last, when it alone decides the wall time. If all began with the heaviest, they would
    // hold the most memory at once, so the others take the lightest first.
    let mut schedule: Vec<usize> = (0..items.len()).collect();
    schedule.sort_by_key(|&i| std::cmp::Reverse(weight(&items[i])));
    let (taken, light, heavy) = (AtomicUsize::new(0), AtomicUsize::new(0), AtomicUsize::new(0));
    let mut results: Vec<(usize, T)> = std::thread::scope(|scope| {
        let (taken, light, heavy, schedule, init, work) = (&taken, &light, &heavy, &schedule, &init, &work);
        let workers: Vec<_> = (0..threads)
            .map(|worker| {
                scope.spawn(move || {
                    let mut state = init();
                    let mut results = Vec::new();
                    while taken.fetch_add(1, Ordering::Relaxed) < schedule.len() {
                        let at = if worker < HEAVY {
                            heavy.fetch_add(1, Ordering::Relaxed)
                        } else {
                            schedule.len() - 1 - light.fetch_add(1, Ordering::Relaxed)
                        };
                        let order = schedule[at];
                        results.extend(work(&mut state, &items[order]).map(|result| (order, result)));
                    }
                    results
                })
            })
            .collect();
        workers.into_iter().flat_map(|w| w.join().expect("search worker panicked")).collect()
    });
    results.sort_unstable_by_key(|(order, _)| *order);
    results.into_iter().map(|(_, result)| result).collect()
}

/// With `NG_TRACE` set, prints the time since the previous call to stderr.
pub fn trace(what: &str) {
    static LAST: Mutex<Option<Instant>> = Mutex::new(None);
    if std::env::var_os("NG_TRACE").is_some() {
        let mut last = LAST.lock().unwrap_or_else(PoisonError::into_inner);
        let now = Instant::now();
        eprintln!("ng trace: {what}: {:.2} ms", last.map_or(0.0, |t| (now - t).as_secs_f64() * 1e3));
        *last = Some(now);
    }
}
