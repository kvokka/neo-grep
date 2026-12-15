//! Which files a search covers: ripgrep's filter flags, answered by the index when it can be and by a walk
//! of the tree otherwise.

use std::path::{Path, PathBuf};
use std::sync::Mutex;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::Instant;

use anyhow::{Context, Result};
use ignore::WalkBuilder;
use ignore::overrides::{Override, OverrideBuilder};
use ignore::types::{Types, TypesBuilder};

use crate::index::{self, Index};
use crate::litquery::LitQuery;

/// Flags keep ripgrep's names and meaning.
#[derive(clap::Args)]
pub struct Scope {
    /// Search only files of this type (e.g. ts, rust, md)
    #[arg(short = 't', long = "type")]
    types: Vec<String>,
    /// Skip files of this type
    #[arg(short = 'T', long = "type-not")]
    types_not: Vec<String>,
    /// Include or exclude (with a leading `!`) paths by glob
    #[arg(short = 'g', long = "glob")]
    globs: Vec<String>,
    /// Search hidden files
    #[arg(short = '.', long)]
    hidden: bool,
    /// Do not respect ignore files
    #[arg(long)]
    no_ignore: bool,
    /// -u = --no-ignore, -uu adds --hidden, -uuu adds binary files
    #[arg(short = 'u', long, action = clap::ArgAction::Count)]
    pub unrestricted: u8,
    /// Worker threads (default: number of cores, at most 12)
    #[arg(short = 'j', long)]
    threads: Option<usize>,
}

/// A file to search, relative to the current directory.
pub struct Target {
    pub path: String,
    /// 0 when unknown.
    pub size: u64,
}

impl Scope {
    pub fn threads(&self) -> usize {
        self.threads.unwrap_or_else(|| std::thread::available_parallelism().map_or(1, |n| n.get().min(12)))
    }

    fn types(&self) -> Result<Option<Types>> {
        if self.types.is_empty() && self.types_not.is_empty() {
            return Ok(None);
        }
        let mut types = TypesBuilder::new();
        types.add_defaults();
        for name in &self.types {
            types.select(name);
        }
        for name in &self.types_not {
            types.negate(name);
        }
        Ok(Some(types.build().context("unknown file type")?))
    }

    fn overrides(&self) -> Result<Option<Override>> {
        if self.globs.is_empty() {
            return Ok(None);
        }
        let mut overrides = OverrideBuilder::new(std::env::current_dir()?);
        for glob in &self.globs {
            overrides.add(glob)?;
        }
        Ok(Some(overrides.build()?))
    }

    /// The walk over `paths` that ripgrep would do with these flags.
    pub fn walker(&self, paths: &[PathBuf]) -> Result<WalkBuilder> {
        let mut builder = WalkBuilder::new(&paths[0]);
        for path in &paths[1..] {
            builder.add(path);
        }
        let respect_ignore = !(self.no_ignore || self.unrestricted >= 1);
        builder
            .threads(self.threads())
            .hidden(!(self.hidden || self.unrestricted >= 2))
            .parents(respect_ignore)
            .ignore(respect_ignore)
            .git_ignore(respect_ignore)
            .git_global(respect_ignore)
            .git_exclude(respect_ignore);
        if let Some(types) = self.types()? {
            builder.types(types);
        }
        if let Some(overrides) = self.overrides()? {
            builder.overrides(overrides);
        }
        Ok(builder)
    }

    /// The files under `paths` that can satisfy `query` according to the index, sorted by path. `None` when
    /// the index cannot answer; the caller then walks the tree as ripgrep does.
    pub fn indexed(&self, paths: &[PathBuf], query: &LitQuery) -> Result<Option<Vec<Target>>> {
        // The index holds what the default filters select.
        if self.hidden || self.no_ignore || self.unrestricted > 0 || std::env::var_os("NG_NO_INDEX").is_some() {
            return Ok(None);
        }
        let cwd = std::env::current_dir()?;
        let root = index::find_root(&cwd);
        let Some(base) = cwd.strip_prefix(&root).ok().and_then(Path::to_str) else { return Ok(None) };
        // Directories below the current one, as path prefixes. An explicit file is searched even when it is
        // ignored, which the index cannot know, so that goes the ripgrep way too.
        let mut prefixes = Vec::new();
        for path in paths {
            let Some(text) = path.to_str().filter(|t| !path.is_absolute() && !t.contains("..") && path.is_dir()) else {
                return Ok(None);
            };
            prefixes.push(text.trim_start_matches("./").trim_end_matches('/'));
        }
        // No index yet, or its file list is in doubt: walk this time and have the index ready for the next query.
        let Some(index) = Index::open(&root, &index::index_path(&root))? else {
            index::spawn_build(&root);
            return Ok(None);
        };
        trace("index open");
        let Some(delta) = index.delta() else {
            index::spawn_build(&root);
            return Ok(None);
        };
        trace("freshness");
        // Changed files are searched directly, which is right but slow once there are many of them.
        if delta.stale.len() + delta.added.len() > (index.files.len() / 20).max(256) {
            index::spawn_build(&root);
        }

        let ids: Vec<u32> = match index.candidates(query)? {
            Some(mut ids) => {
                ids.extend(index.always());
                ids.extend(&delta.stale);
                ids.sort_unstable();
                ids.dedup();
                ids
            }
            None => index.all().collect(),
        };
        let (types, overrides) = (self.types()?, self.overrides()?);
        let keep = |shown: &str| {
            prefixes.iter().any(|p| p.is_empty() || shown.strip_prefix(p).is_some_and(|rest| rest.starts_with('/')))
                && types.as_ref().is_none_or(|t| !t.matched(shown, false).is_ignore())
                && overrides.as_ref().is_none_or(|o| {
                    // The walk tests a glob on each directory on the way down; do the same.
                    let mut dirs = Path::new(shown).ancestors().skip(1).filter(|d| !d.as_os_str().is_empty());
                    !o.matched(shown, false).is_ignore() && dirs.all(|d| !o.matched(d, true).is_ignore())
                })
        };
        let known = ids.iter().map(|&id| &index.files[id as usize]).map(|file| (file.path.as_str(), file.size));
        let mut targets: Vec<Target> = known
            .chain(delta.added.iter().map(|path| (path.as_str(), 0)))
            .filter_map(|(path, size)| {
                let shown = if base.is_empty() { path } else { path.strip_prefix(base)?.strip_prefix('/')? };
                keep(shown).then(|| Target { path: shown.to_owned(), size })
            })
            .collect();
        targets.sort_unstable_by(|a, b| a.path.cmp(&b.path));
        trace("candidates");
        Ok(Some(targets))
    }
}

/// Runs `work` on every target on `threads` threads and returns its results in the order of `targets`.
/// Each thread owns one state from `init`.
#[allow(dead_code)] // for `ng ast`, which is in the works
pub fn par_targets<S, T: Send>(
    threads: usize,
    targets: &[Target],
    init: impl Fn() -> S + Sync,
    work: impl Fn(&mut S, &Target) -> Option<T> + Sync,
) -> Vec<T> {
    par_map(threads, targets, |target| target.size, init, work)
}

/// `par_targets` for any work items; `weight` estimates the cost of an item.
pub fn par_map<I: Sync, S, T: Send>(
    threads: usize,
    items: &[I],
    weight: impl Fn(&I) -> u64,
    init: impl Fn() -> S + Sync,
    work: impl Fn(&mut S, &I) -> Option<T> + Sync,
) -> Vec<T> {
    // Heaviest first: the one huge item must not start last, when it alone decides the wall time.
    let mut schedule: Vec<usize> = (0..items.len()).collect();
    schedule.sort_by_key(|&i| std::cmp::Reverse(weight(&items[i])));
    let next = AtomicUsize::new(0);
    // A thread costs more to start than a handful of small files costs to search.
    let threads = threads.min(items.len() / 16 + 1);
    let mut results: Vec<(usize, T)> = std::thread::scope(|scope| {
        let (next, schedule, init, work) = (&next, &schedule, &init, &work);
        let workers: Vec<_> = (0..threads)
            .map(|_| {
                scope.spawn(move || {
                    let mut state = init();
                    let mut results = Vec::new();
                    while let Some(&order) = schedule.get(next.fetch_add(1, Ordering::Relaxed)) {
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
        let mut last = LAST.lock().unwrap_or_else(std::sync::PoisonError::into_inner);
        let now = Instant::now();
        eprintln!("ng trace: {what}: {:.2} ms", last.map_or(0.0, |t| (now - t).as_secs_f64() * 1e3));
        *last = Some(now);
    }
}
