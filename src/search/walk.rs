//! Which files are searched: the ones of `ng grep`, hidden ones too, and what is in the hidden directories where
//! projects keep their settings. No lock files and other output of tools.
//!
//! The list comes from a walk, or from the tables of the text index with what has changed since: the rules are the same.

use std::borrow::Cow;
use std::collections::BTreeSet;
use std::ffi::OsStr;
use std::path::{Path, PathBuf};

use crate::index::{self, Delta, FLAG_HIDDEN, FLAG_IGNORED, Index, Stamp, find};
use crate::scope::{base_walker, trace};

/// Searched without `--hidden`. A vendored tree like `.repos/` can be larger than the project.
const HIDDEN_DIRS: [&str; 11] = [
    ".agents",
    ".cargo",
    ".circleci",
    ".claude",
    ".config",
    ".cursor",
    ".devcontainer",
    ".github",
    ".gitlab",
    ".husky",
    ".vscode",
];
/// Claude Code keeps whole copies of the repository in this directory of that one.
const COPIES: (&str, &str) = (".claude", "worktrees");
/// Never searched.
const VERSION_CONTROL: [&str; 4] = [".git", ".hg", ".svn", ".jj"];
const NOISE: [&str; 9] =
    ["pnpm-lock.yaml", "package-lock.json", ".lock", ".svg", ".ndjson", ".snap", ".map", ".min.js", ".min.css"];

/// A file to search.
#[derive(Clone, Debug, PartialEq)]
pub struct Found<'a> {
    /// Relative to the searched directory, with `/`.
    // Borrowed from the text index: ten thousand allocations take as long as a stage of the ranking.
    pub path: Cow<'a, str>,
    pub stamp: Stamp,
}

/// What a process that searches a directory many times keeps of `Rules::list`.
#[derive(Default)]
pub struct Listed {
    /// The text index, and that of the hidden directories.
    parts: Vec<Index>,
    /// Per part, the files that are searched.
    selected: Vec<Vec<u32>>,
    /// Per part, how the disk was different at the last call, and the files that no part has: with the other two, that is
    /// the whole list.
    last: Option<(Vec<Delta>, Vec<Found<'static>>)>,
}

impl Listed {
    /// Makes the next call return the files.
    pub fn forget_last(&mut self) {
        self.last = None;
    }
}

pub enum List<'a> {
    /// What the last call has returned.
    Same,
    Files(Vec<Found<'a>>),
}

/// The rules for the files below `root`, an absolute path without symlinks.
#[derive(Clone, PartialEq)]
pub struct Rules {
    pub root: PathBuf,
    /// The repository that holds it. Global ignore rules are relative to that.
    pub repo: PathBuf,
    /// Whether all hidden directories are searched.
    pub hidden: bool,
}

impl Rules {
    pub fn new(root: &Path, hidden: bool) -> Self {
        Self { root: root.to_path_buf(), repo: index::find_root(root), hidden }
    }

    /// Whether the search enters `dir`, relative to the root. The walk and the tables both ask here: an ignore rule like
    /// `!.claude/` shows the index what it skips otherwise.
    fn enters(&self, dir: &str) -> bool {
        let mut above = self.root.file_name().and_then(OsStr::to_str).unwrap_or_default();
        for name in dir.split('/') {
            let is_searched = if self.hidden {
                !VERSION_CONTROL.contains(&name)
            } else {
                (above, name) != COPIES && (!name.starts_with('.') || HIDDEN_DIRS.contains(&name))
            };
            if !is_searched {
                return false;
            }
            above = name;
        }
        true
    }

    /// `path` as the results show it.
    fn shown<'a>(&self, path: &'a Path) -> Option<&'a str> {
        path.strip_prefix(&self.root).ok()?.to_str()
    }

    /// Whether to search the file at `path`, relative to the root, that no ignore rule skips.
    fn selects(&self, path: &str) -> bool {
        self.enters(dir_of(path)) && !is_noise(name_of(path))
    }

    /// Every file below the root, in the order of their paths.
    pub fn walk(&self) -> std::io::Result<Vec<Found<'static>>> {
        std::fs::read_dir(&self.root)?;
        let mut found = self.walk_from(std::slice::from_ref(&self.root));
        found.sort_unstable_by(|a, b| a.path.cmp(&b.path));
        Ok(found)
    }

    fn walk_from(&self, starts: &[PathBuf]) -> Vec<Found<'static>> {
        // It follows a link that it starts at, and the index may remember a directory that is something else by now.
        let is_dir = |path: &&PathBuf| path.symlink_metadata().is_ok_and(|meta| meta.is_dir());
        let starts: Vec<PathBuf> = starts.iter().filter(is_dir).cloned().collect();
        if starts.is_empty() {
            return Vec::new();
        }
        let rules = self.clone();
        let mut walker = base_walker(&starts, true, true);
        walker.current_dir(&self.repo).filter_entry(move |entry| {
            let is_dir = entry.file_type().is_some_and(|kind| kind.is_dir());
            !is_dir || rules.shown(entry.path()).is_none_or(|dir| rules.enters(dir))
        });
        // What cannot be read, or is gone by now, has nothing to search.
        let files = walker.build().flatten().filter(|entry| entry.file_type().is_some_and(|kind| kind.is_file()));
        let found = files.filter_map(|entry| {
            // shortcut: a path that is not UTF-8 is not searched, store paths as bytes when a user has one.
            let path = self.shown(entry.path())?.to_owned();
            self.selects(&path).then_some(())?;
            Some(Found { path: path.into(), stamp: Stamp::lstat(entry.path()).ok()? })
        });
        found.collect()
    }

    /// Starts a build of the index for such searches in the background.
    pub fn spawn_build(&self) {
        let mut args = vec![self.root.as_os_str()];
        if self.hidden {
            args.push("--hidden".as_ref());
        }
        index::spawn_build(&self.repo, &args);
    }

    /// The files that `walk` would find, from the text index. `None` when there is none, or when the ignore rules may
    /// have changed since: then a new one helps. `kept` is from the last call with these rules.
    pub fn list<'a>(&self, kept: &'a mut Listed) -> Option<List<'a>> {
        let path = index::index_path(&self.repo);
        let base = self.root.strip_prefix(&self.repo).ok()?.to_str()?;
        let paths = [path.clone(), index::hidden_path(&path)];
        let paths = &paths[..=usize::from(self.hidden)];
        let Listed { parts, selected, last } = kept;
        // After an error there is nothing to compare the next call with.
        let mut before = last.take();
        if parts.len() != paths.len() || !parts.iter().zip(paths).all(|(part, path)| part.is_at(path)) {
            before = None;
            selected.clear();
            parts.clear();
            // A damaged index is the business of the rebuild that follows.
            parts.push(Index::open(&self.repo, &path).unwrap_or_default()?);
            if self.hidden {
                parts.push(parts[0].open_hidden(&path).unwrap_or_default()?);
            }
        }
        if parts.iter().all(|part| find(&part.dirs, base).is_none()) {
            trace("walk: the directory is hidden or ignored");
            return self.walk().ok().map(List::Files);
        }
        let root = base;
        let base = if base.is_empty() { String::new() } else { format!("{base}/") };
        trace("open the text index");
        if selected.is_empty() {
            selected.extend(parts.iter().map(|part| {
                // What is not searched, such as all of `.git`, can change as it likes.
                // The files of a directory are next to each other, and its name takes the most time.
                let mut last = ("", self.enters(""));
                let is_searched = |id: &u32| {
                    let path = &part.files.path(*id)[base.len()..];
                    let (dir, name) = path.rsplit_once('/').unwrap_or(("", path));
                    if dir != last.0 {
                        last = (dir, self.enters(dir));
                    }
                    part.files.flags(*id) & FLAG_IGNORED == 0 && last.1 && !is_noise(name)
                };
                part.files.below(root).filter(is_searched).collect()
            }));
            trace("select the files");
        }

        // Hidden directories that are searched and that the index knows nothing about.
        let is_unknown = |dir: &str, flags: u8| {
            flags & FLAG_HIDDEN != 0
                && parts.get(1).is_none_or(|hidden| find(&hidden.dirs, dir).is_none())
                && dir.strip_prefix(&base).is_some_and(|dir| self.enters(dir))
        };
        let pruned = parts.iter().flat_map(|part| part.pruned.iter());
        let unknown: BTreeSet<&str> =
            pruned.filter(|dir| is_unknown(dir.path, dir.flags)).map(|dir| dir.path).collect();
        let walk = |dirs: &[&str]| self.walk_from(&dirs.iter().map(|dir| self.repo.join(dir)).collect::<Vec<_>>());
        let (mut deltas, mut others) = (Vec::new(), Vec::new());
        std::thread::scope(|scope| {
            // That walk takes as long as all the rest.
            let walked = scope.spawn(|| walk(&unknown.iter().copied().collect::<Vec<_>>()));
            for (part, files) in parts.iter().zip(&*selected) {
                let delta = part.delta_below(&[root], files)?;
                for (path, _) in delta.added.iter().filter(|(_, flags)| flags & FLAG_IGNORED == 0) {
                    if let Some(path) = path.strip_prefix(&base).filter(|path| self.selects(path)) {
                        let stamp = Stamp::lstat(&self.root.join(path)).ok()?;
                        others.push(Found { path: path.to_owned().into(), stamp });
                    }
                }
                let pruned = delta.pruned.iter();
                let new = pruned.filter(|(dir, flags)| is_unknown(dir, *flags) && !unknown.contains(&**dir));
                others.extend(walk(&new.map(|(dir, _)| &**dir).collect::<Vec<_>>()));
                deltas.push(delta);
            }
            others.extend(walked.join().expect("the walk of the hidden directories panicked"));
            Some(())
        })?;
        // A walk finds them in any order, and can find what is new too.
        others.sort_by(|a, b| a.path.cmp(&b.path));
        others.dedup_by(|a, b| a.path == b.path);
        let now = (deltas, others);
        let is_same = before.is_some_and(|before| before == now);
        let (deltas, others) = last.insert(now);
        if is_same {
            return Some(List::Same);
        }

        let mut found = Vec::with_capacity(selected.iter().map(Vec::len).sum::<usize>() + others.len());
        let mut others = others.iter().peekable();
        for ((part, files), Delta { changed, gone, .. }) in parts.iter().zip(selected).zip(deltas) {
            for &id in files.iter().filter(|id| !gone.contains(id)) {
                let path = &part.files.path(id)[base.len()..];
                while let Some(other) = others.next_if(|other| &*other.path < path) {
                    found.push(Found { path: Cow::Borrowed(&other.path), stamp: other.stamp });
                }
                let stamp = changed.get(&id).copied().unwrap_or_else(|| part.files.stamp(id));
                found.push(Found { path: path.into(), stamp });
            }
        }
        found.extend(others.map(|other| Found { path: Cow::Borrowed(&other.path), stamp: other.stamp }));
        if parts.len() > 1 {
            found.sort_by(|a, b| a.path.cmp(&b.path));
            found.dedup_by(|a, b| a.path == b.path);
        }
        Some(List::Files(found))
    }
}

fn dir_of(path: &str) -> &str {
    path.rsplit_once('/').map_or("", |(dir, _)| dir)
}

fn name_of(path: &str) -> &str {
    path.rsplit_once('/').map_or(path, |(_, name)| name)
}

/// Whether a file of this name is the output of a tool, or of no interest like the link `.git` of a worktree.
fn is_noise(name: &str) -> bool {
    // The last letter rules out most, and is faster to compare.
    let last = name.as_bytes().last();
    VERSION_CONTROL.contains(&name) || NOISE.iter().any(|end| end.as_bytes().last() == last && name.ends_with(end))
}

#[cfg(test)]
mod tests {
    use std::fs;

    use super::*;

    #[test]
    fn the_scope_is_that_of_ripgrep_with_some_hidden_files() {
        let root = std::env::temp_dir().join(format!("ng-scope-test-{}", std::process::id()));
        let _ = fs::remove_dir_all(&root);
        let files = [
            (".gitignore", "gen/\n*.lua\n"),
            (".git/hooks/a.py", ""),
            (".cargo/config.toml", ""),
            (".claude/skills/a.md", ""),
            (".github/.hidden/a.yml", ""),
            (".github/workflows/ci.yml", ""),
            (".repos/vendored/.github/a.yml", ""),
            (".repos/vendored/a.py", ""),
            ("Cargo.lock", ""),
            ("a.min.js", ""),
            ("a.py", ""),
            ("build/a.py", ""),
            ("gen/a.py", ""),
            ("sub/.config/a.toml", ""),
            ("sub/.env.example", ""),
            ("sub/.gitignore", "!keep.lua\n"),
            ("sub/.ignore", "secret.py\n"),
            ("sub/drop.lua", ""),
            ("sub/keep.lua", ""),
            ("sub/secret.py", ""),
        ];
        for (path, text) in files {
            fs::create_dir_all(root.join(path).parent().unwrap()).unwrap();
            fs::write(root.join(path), text).unwrap();
        }
        std::os::unix::fs::symlink(root.join("a.py"), root.join("link.py")).unwrap();
        let root = root.canonicalize().unwrap();
        let walk = |dir: &str, hidden| {
            let found = Rules::new(&root.join(dir), hidden).walk().unwrap();
            found.into_iter().map(|file| file.path.into_owned()).collect::<Vec<_>>()
        };
        let shown = [
            ".cargo/config.toml",
            ".claude/skills/a.md",
            ".github/workflows/ci.yml",
            ".gitignore",
            "a.py",
            "build/a.py",
        ];
        let sub = [".config/a.toml", ".env.example", ".gitignore", ".ignore", "keep.lua"];
        let below = sub.map(|path| format!("sub/{path}"));
        let shown: Vec<_> = shown.into_iter().chain(below.iter().map(String::as_str)).collect();
        assert_eq!(walk("", false), shown);
        assert_eq!(walk("sub", false), sub);
        let more = [".github/.hidden/a.yml", ".repos/vendored/.github/a.yml", ".repos/vendored/a.py"];
        let mut all = [&shown[..], &more].concat();
        all.sort_unstable();
        assert_eq!(walk("", true), all);
        assert_eq!(walk(".repos/vendored", false), [".github/a.yml", "a.py"]);
        fs::remove_dir_all(root).unwrap();
    }
}
