//! Which files a search covers: ripgrep's filter flags, answered by the index when it can be and by a walk
//! of the tree otherwise.

mod candidates;

use std::path::PathBuf;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Mutex, PoisonError};
use std::time::Instant;

use anyhow::{Context, Result};
use clap::{Arg, ArgAction, ArgMatches};
use ignore::WalkBuilder;
use ignore::overrides::{Override, OverrideBuilder};
use ignore::types::{Types, TypesBuilder};

use crate::index::Stamp;
use crate::litquery::LitQuery;

/// Flags keep ripgrep's names and meaning.
#[derive(clap::Args)]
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
    #[command(flatten)]
    ignore: IgnoreFlags,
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

#[derive(clap::Args)]
struct IgnoreFlags {
    /// Do not respect ignore files
    #[arg(long = "no-ignore")]
    all: bool,
    /// Do not respect the ignore files of git
    #[arg(long = "no-ignore-vcs")]
    vcs: bool,
    /// Do not respect ignore files in the directories above
    #[arg(long = "no-ignore-parent")]
    parent: bool,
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
        self.ignore.all || self.unrestricted >= 1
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
        if self.ignore.vcs {
            builder.git_ignore(false).git_global(false).git_exclude(false);
        }
        if self.ignore.parent {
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
}

/// Whether `path` is inside the directory `dir`. Both are relative to the index root, which is the empty path.
pub fn is_below(path: &str, dir: &str) -> bool {
    dir.is_empty() || path.strip_prefix(dir).is_some_and(|rest| rest.starts_with('/'))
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
