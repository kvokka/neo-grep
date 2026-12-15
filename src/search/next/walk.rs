//! Which files are searched: the ones of `ng grep`, hidden ones too, and what is in the hidden directories where
//! projects keep their settings. No lock files and other output of tools.
//!
//! The list comes from a walk, or from the tables of the text index with what has changed since: the rules are the same.

use std::path::{Path, PathBuf};

use crate::index::{self, Delta, FLAG_IGNORED, Index, Stamp, find};
use crate::scope::{base_walker, trace};

/// Searched without `--hidden`. A vendored tree like `.repos/` can be larger than the project.
const HIDDEN_DIRS: [&str; 8] =
    [".github", ".gitlab", ".circleci", ".vscode", ".devcontainer", ".husky", ".cargo", ".config"];
/// Never searched.
const VERSION_CONTROL: [&str; 4] = [".git", ".hg", ".svn", ".jj"];
const NOISE: [&str; 9] =
    ["pnpm-lock.yaml", "package-lock.json", ".lock", ".svg", ".ndjson", ".snap", ".map", ".min.js", ".min.css"];

/// A file to search.
#[derive(Debug)]
pub struct Found {
    /// Relative to the searched directory, with `/`.
    pub path: String,
    pub stamp: Stamp,
}

/// The rules for the files below `root`, an absolute path without symlinks.
pub struct Rules {
    pub root: PathBuf,
    /// The repository that holds it. Global ignore rules are relative to that.
    pub repo: PathBuf,
    /// Whether all hidden directories are searched.
    pub hidden: bool,
}

/// Whether the search enters directories of this name.
fn enters(name: &str, hidden: bool) -> bool {
    !name.starts_with('.') || if hidden { !VERSION_CONTROL.contains(&name) } else { HIDDEN_DIRS.contains(&name) }
}

impl Rules {
    pub fn new(root: &Path, hidden: bool) -> Self {
        Self { root: root.to_path_buf(), repo: index::find_root(root), hidden }
    }

    pub fn has_text_index(&self) -> bool {
        index::index_path(&self.repo).exists()
    }

    fn enters(&self, dir: &str) -> bool {
        dir.split('/').all(|name| enters(name, self.hidden))
    }

    /// Whether to search the file at `path`, relative to the root, that no ignore rule skips.
    fn selects(&self, path: &str) -> bool {
        let (dir, name) = path.rsplit_once('/').unwrap_or(("", path));
        self.enters(dir) && !VERSION_CONTROL.contains(&name) && !NOISE.iter().any(|end| name.ends_with(end))
    }

    /// Every file below the root, in the order of their paths.
    pub fn walk(&self) -> std::io::Result<Vec<Found>> {
        std::fs::read_dir(&self.root)?;
        let mut found = self.walk_from(&self.root);
        found.sort_unstable_by(|a, b| a.path.cmp(&b.path));
        Ok(found)
    }

    fn walk_from(&self, start: &Path) -> Vec<Found> {
        let hidden = self.hidden;
        let mut walker = base_walker(&[start.to_path_buf()], true, true);
        walker.current_dir(&self.repo).filter_entry(move |entry| {
            let is_dir = entry.file_type().is_some_and(|kind| kind.is_dir());
            !is_dir || entry.depth() == 0 || entry.file_name().to_str().is_none_or(|name| enters(name, hidden))
        });
        // What cannot be read, or is gone by now, has nothing to search.
        let files = walker.build().flatten().filter(|entry| entry.file_type().is_some_and(|kind| kind.is_file()));
        let found = files.filter_map(|entry| {
            // shortcut: a path that is not UTF-8 is not searched, store paths as bytes when a user has one.
            let path = entry.path().strip_prefix(&self.root).ok()?.to_str()?.to_owned();
            self.selects(&path).then_some(())?;
            Some(Found { path, stamp: Stamp::lstat(entry.path()).ok()? })
        });
        found.collect()
    }

    /// The files that `walk` would find, from the text index. `None` when there is none, or when the ignore rules may
    /// have changed since.
    pub fn list(&self) -> Option<Vec<Found>> {
        let path = index::index_path(&self.repo);
        let base = self.root.strip_prefix(&self.repo).ok()?.to_str()?;
        let (visible, hidden) = std::thread::scope(|scope| {
            let hidden = scope.spawn(|| Index::open_hidden(&self.repo, &path));
            // A damaged index is the business of the rebuild that follows.
            (Index::open(&self.repo, &path).ok(), hidden.join().expect("the reader panicked").ok())
        });
        let (visible, mut hidden) = (visible??, hidden??);
        if ![&visible, &hidden].iter().any(|part| find(&part.dirs, base).is_some()) {
            return None;
        }
        let base = if base.is_empty() { String::new() } else { format!("{base}/") };
        let below = |path: &str| path.strip_prefix(&base).map(str::to_owned);
        // Only what is searched is worth a check. Its tables also have every vendored tree.
        hidden.dirs.retain(|dir| below(&dir.path).is_some_and(|dir| self.enters(&dir)));
        hidden.files.retain(|file| below(&file.path).is_some_and(|file| self.enters(dir_of(&file))));
        trace("open the text index");
        let changes = [visible.delta()?, hidden.delta()?];

        let mut found = Vec::with_capacity(visible.files.len());
        let mut new_dirs: Vec<PathBuf> = Vec::new();
        for (part, Delta { changed, gone, added, pruned }) in [&visible, &hidden].into_iter().zip(changes) {
            for (id, file) in (0..).zip(&part.files).filter(|(_, file)| file.flags & FLAG_IGNORED == 0) {
                if let Some(path) = below(&file.path)
                    && !gone.contains(&id)
                    && self.selects(&path)
                {
                    found.push(Found { path, stamp: *changed.get(&id).unwrap_or(&file.stamp) });
                }
            }
            for (path, _) in added.iter().filter(|(_, flags)| flags & FLAG_IGNORED == 0) {
                if let Some(path) = below(path).filter(|path| self.selects(path)) {
                    let stamp = Stamp::lstat(&self.root.join(&path)).ok()?;
                    found.push(Found { path, stamp });
                }
            }
            let is_new = |dir: &str| find(&hidden.dirs, dir).is_none();
            let hidden_dirs = pruned.iter().filter(|(dir, flags)| flags & index::FLAG_HIDDEN != 0 && is_new(dir));
            let entered = hidden_dirs.filter(|(dir, _)| below(dir).is_some_and(|dir| self.enters(&dir)));
            new_dirs.extend(entered.map(|(dir, _)| self.repo.join(dir)));
        }
        found.extend(new_dirs.iter().flat_map(|dir| self.walk_from(dir)));
        found.sort_by(|a, b| a.path.cmp(&b.path));
        found.dedup_by(|a, b| a.path == b.path);
        Some(found)
    }
}

fn dir_of(path: &str) -> &str {
    path.rsplit_once('/').map_or("", |(dir, _)| dir)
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
            found.into_iter().map(|file| file.path).collect::<Vec<_>>()
        };
        let shown = [".cargo/config.toml", ".github/workflows/ci.yml", ".gitignore", "a.py", "build/a.py"];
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
