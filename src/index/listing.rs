use std::collections::HashSet;
use std::io;
use std::path::{Path, PathBuf};
use std::sync::{Mutex, PoisonError};

use ignore::{WalkBuilder, WalkState};

use super::build::too_large;
use super::{DIR_BAD_RULE, DIR_HIDDEN, FLAG_HIDDEN, FLAG_IGNORED, MAX_IGNORED_FILES, Part, RULE_INPUTS, invalid};
use crate::scope::base_walker;

/// What one listing found. Paths are relative to the index root.
#[derive(Default)]
pub(super) struct Listing {
    /// With `FLAG_HIDDEN` or `FLAG_IGNORED` on what the default filters skip.
    pub(super) files: Vec<(String, u8)>,
    /// Directories that the default filters enter, with their flags.
    pub(super) dirs: Vec<(String, u8)>,
    /// `FLAG_HIDDEN` on the ones that no ignore rule skips.
    pub(super) pruned: Vec<(String, u8)>,
    /// An ignore file above a start directory has an invalid line.
    pub(super) bad_outer_rule: bool,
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

pub(super) fn utf8(path: &Path) -> io::Result<String> {
    // shortcut: a path that is not UTF-8 makes the index unusable for the whole tree, store paths as bytes when a user
    // has one.
    path.to_str().map(str::to_owned).ok_or_else(|| invalid(&format!("path is not UTF-8: {}", path.display())))
}

/// Lists the trees at `starts`, or with `shallow` only the direct children of `starts`. An error means that the result
/// would have a hole.
pub(super) fn list(root: &Path, starts: &[PathBuf], shallow: bool, part: Part) -> io::Result<Listing> {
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
pub(super) fn global_excludes() -> PathBuf {
    ignore::gitignore::gitconfig_excludes_path().unwrap_or_default()
}

/// The files that decide which `info/exclude` applies to the repository at `dir`, the way the `ignore` crate finds it in
/// a process that runs in `cwd`: the crate resolves a relative `gitdir:` against that. The exclude file is the last one.
pub(super) fn git_rules(cwd: &Path, dir: &Path) -> Vec<PathBuf> {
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
pub(super) fn has_same_excludes(dir: &Path, a: &Path, b: &Path) -> bool {
    let (a, b) = (git_rules(a, dir), git_rules(b, dir));
    let rules = |paths: &[PathBuf]| {
        let text = paths.get(2).and_then(|exclude| std::fs::read(exclude).ok()).unwrap_or_default();
        let lines = text.split(|&b| b == b'\n').filter(|line| !line.is_empty() && !line.starts_with(b"#"));
        lines.map(<[u8]>::to_vec).collect::<Vec<_>>()
    };
    a == b || rules(&a) == rules(&b)
}

/// Whether a global ignore rule selects the same files for a process in `cwd`, a path relative to the root, as for one
/// in the root. A rule with a slash is relative to the current directory. `exists` looks for a path in `cwd`.
pub(super) fn is_cwd_free(rule: &str, cwd: &str, exists: impl Fn(&str) -> bool) -> bool {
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
