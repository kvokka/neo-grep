//! Which files are searched, by semble's rules: an allow-list of extensions, `.gitignore` and `.sembleignore`, a fixed
//! list of ignored directories, no symlinks. Hidden files are not special.
//!
//! The list comes from a walk, or from the tables of the text index with what has changed since: the rules are the same.

use std::fs;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;

use ignore::gitignore::{Gitignore, GitignoreBuilder};

use super::chunk;
use crate::index::{self, Delta, FLAG_HIDDEN, Index, Stamp, find};

const IGNORED_DIRS: &str = ".git/\n.hg/\n.svn/\n__pycache__/\nnode_modules/\n.venv/\nvenv/\n.tox/\n.mypy_cache/\n\
    .pytest_cache/\n.ruff_cache/\n.cache/\n.semble/\n.next/\ndist/\nbuild/\n.eggs/";
const SEMBLE_IGNORE: &str = ".sembleignore";
const IGNORE_FILES: [&str; 2] = [".gitignore", SEMBLE_IGNORE];

/// A file to search.
#[derive(Debug)]
pub struct Found {
    /// Relative to the searched directory.
    pub path: PathBuf,
    pub stamp: Stamp,
    /// Its number in the semantic index, if the list came from there.
    pub record: Option<usize>,
}

/// The rules for the files below `root`, an absolute path without symlinks.
pub struct Rules {
    pub root: PathBuf,
    /// Directories above the root whose ignore files count: the ones up to the current directory.
    pub above: Vec<PathBuf>,
    /// What applies to everything below the root. Compiled on first use: an unchanged tree needs none of it.
    outer: OnceLock<Vec<Gitignore>>,
}

impl Rules {
    pub fn new(root: &Path, cwd: &Path) -> Self {
        let has_rules = |dir: &&Path| IGNORE_FILES.iter().any(|name| dir.join(name).exists());
        let between = root.ancestors().skip(1).take_while(|dir| dir.starts_with(cwd));
        let mut above: Vec<PathBuf> = between.filter(has_rules).map(Path::to_path_buf).collect();
        above.reverse();
        Self { root: root.to_path_buf(), above, outer: OnceLock::new() }
    }

    fn outer(&self) -> &Vec<Gitignore> {
        self.outer.get_or_init(|| {
            let mut rules = vec![ignore_rules(&self.root, IGNORED_DIRS)];
            rules.extend(git_exclude(&self.root));
            rules.extend(self.above.iter().map(|dir| dir_rules(dir, &IGNORE_FILES)));
            rules
        })
    }

    /// The rules for what is in `dir`, relative to the root, or `None` when `dir` is ignored.
    fn inside(&self, dir: &Path) -> Option<Vec<Gitignore>> {
        let mut rules = self.outer().clone();
        let mut at = self.root.clone();
        rules.push(dir_rules(&at, &IGNORE_FILES));
        for name in dir {
            at.push(name);
            if verdict(&rules, &at, true).is_ignore() {
                return None;
            }
            rules.push(dir_rules(&at, &IGNORE_FILES));
        }
        Some(rules)
    }

    /// The ones of `paths`, sorted and relative to the root, that the rules select.
    pub fn select<'a>(&self, paths: impl Iterator<Item = &'a str>) -> Vec<&'a str> {
        let mut last: Option<(&Path, Option<Vec<Gitignore>>)> = None;
        let mut selected = Vec::new();
        for path in paths {
            let dir = Path::new(path).parent().unwrap_or(Path::new(""));
            let (_, rules) = match last.take() {
                Some(last) if last.0 == dir => last,
                _ => (dir, self.inside(dir)),
            };
            if rules.as_ref().is_some_and(|rules| selects(rules, &self.root.join(path))) {
                selected.push(path);
            }
            last = Some((dir, rules));
        }
        selected
    }

    /// Whether the walk enters `dir`, relative to the root.
    pub fn enters(&self, dir: &str) -> bool {
        self.inside(Path::new(dir)).is_some()
    }

    /// Every file below the root, in name order.
    pub fn walk(&self) -> std::io::Result<Vec<Found>> {
        let mut found = Vec::new();
        self.walk_dir(&self.root, &mut self.outer().clone(), &mut found)?;
        Ok(found)
    }

    /// Every file that the walk finds in `dirs`, which are relative to the root.
    pub fn walk_below<'a>(&self, dirs: impl Iterator<Item = &'a str>) -> Vec<Found> {
        let mut found = Vec::new();
        for dir in dirs {
            let path = self.root.join(dir);
            if path.symlink_metadata().is_ok_and(|meta| meta.is_dir())
                && let Some(mut outer) = self.inside(Path::new(dir).parent().unwrap_or(Path::new("")))
                && !verdict(&outer, &path, true).is_ignore()
            {
                let _ = self.walk_dir(&path, &mut outer, &mut found);
            }
        }
        found
    }

    fn walk_dir(&self, dir: &Path, rules: &mut Vec<Gitignore>, found: &mut Vec<Found>) -> std::io::Result<()> {
        let mut entries: Vec<_> = fs::read_dir(dir)?.filter_map(Result::ok).collect();
        entries.sort_unstable_by_key(fs::DirEntry::file_name);
        let outer = rules.len();
        let names: Vec<&str> =
            IGNORE_FILES.into_iter().filter(|name| entries.iter().any(|entry| entry.file_name() == *name)).collect();
        if !names.is_empty() {
            rules.push(dir_rules(dir, &names));
        }
        for entry in entries {
            let Ok(kind) = entry.file_type() else { continue };
            let path = entry.path();
            if kind.is_dir() && !verdict(rules, &path, true).is_ignore() {
                // A directory we cannot list, or that is gone by now, has nothing to search.
                let _ = self.walk_dir(&path, rules, found);
            } else if kind.is_file()
                && selects(rules, &path)
                && let Ok(stamp) = Stamp::new(entry.metadata())
                && let Ok(path) = path.strip_prefix(&self.root)
            {
                found.push(Found { path: path.to_path_buf(), stamp, record: None });
            }
        }
        rules.truncate(outer);
        Ok(())
    }
}

/// The innermost rule that says anything decides.
fn verdict<'a>(rules: &'a [Gitignore], path: &Path, is_dir: bool) -> ignore::Match<&'a ignore::gitignore::Glob> {
    let verdict = rules.iter().rev().map(|rules| rules.matched(path, is_dir)).find(|rule| !rule.is_none());
    verdict.unwrap_or(ignore::Match::None)
}

fn selects(rules: &[Gitignore], path: &Path) -> bool {
    let rule = verdict(rules, path, false);
    // `!*.foo` asks for files whose extension is not on the list.
    let asked_for =
        || rule.inner().is_some_and(|glob| Path::new(glob.original().trim_end_matches('/')).extension().is_some());
    !rule.is_ignore() && (chunk::is_code(path) || asked_for())
}

/// The number of a file in the tables of the text index: the table, and the place in it.
pub type Place = (usize, u32);

/// The text index of the repository that holds the searched directory, as a source of file lists.
pub struct Tables {
    /// The files of visible and of hidden directories.
    parts: [Index; 2],
    /// The searched directory, relative to the repository, with a slash at the end unless it is empty.
    base: String,
}

impl Tables {
    /// `None` when there is no index, or when it does not know everything that decides the list.
    pub fn open(rules: &Rules) -> std::io::Result<Option<Self>> {
        let repo = index::find_root(&rules.root);
        let path = index::index_path(&repo);
        let Some(base) = rules.root.strip_prefix(&repo).ok().and_then(Path::to_str) else { return Ok(None) };
        if rules.above.iter().any(|dir| !dir.starts_with(&repo) && dir.join(SEMBLE_IGNORE).exists()) {
            return Ok(None);
        }
        let (visible, hidden) = std::thread::scope(|scope| {
            let hidden = scope.spawn(|| Index::open_hidden(&repo, &path));
            (Index::open(&repo, &path), hidden.join().expect("the reader panicked"))
        });
        let (Some(visible), Some(hidden)) = (visible?, hidden?) else { return Ok(None) };
        let parts = [visible, hidden];
        if !parts.iter().any(|part| find(&part.dirs, base).is_some()) {
            return Ok(None);
        }
        Ok(Some(Self { parts, base: if base.is_empty() { String::new() } else { format!("{base}/") } }))
    }

    /// When the two tables were made. A list of places is valid for these tables only.
    pub fn built(&self) -> [u64; 2] {
        self.parts.each_ref().map(|part| part.built)
    }

    pub fn place(&self, path: &str) -> Option<Place> {
        let path = format!("{}{path}", self.base);
        self.parts.iter().enumerate().find_map(|(part, index)| {
            let id = index.files.binary_search_by(|file| file.path.as_str().cmp(&path)).ok()?;
            Some((part, u32::try_from(id).ok()?))
        })
    }

    /// The directories that the text index leaves out and the search does not, relative to the searched directory.
    pub fn entered(&self, rules: &Rules) -> Vec<String> {
        let pruned = self.parts.iter().flat_map(|part| &part.pruned).filter(|dir| dir.flags & FLAG_HIDDEN == 0);
        let below = pruned.filter_map(|dir| dir.path.strip_prefix(&self.base));
        below.filter(|dir| rules.enters(dir)).map(str::to_owned).collect()
    }

    /// What has changed on disk since the tables were made. `None` when the rules may have changed.
    pub fn changes(&self) -> Option<[Delta; 2]> {
        // One after the other: each uses all cores, and every thread costs 2 MB of memory.
        let [visible, hidden] = &self.parts;
        Some([visible.delta()?, hidden.delta()?])
    }

    /// The files to search now, in name order. `known` are the files that the rules selected when these tables were
    /// made, and `entered` what is now in the directories that `entered` gave then. `None` when the rules may have changed since.
    pub fn list(
        &self,
        rules: &Rules,
        mut deltas: [Delta; 2],
        known: impl Iterator<Item = Option<(String, Place)>>,
        entered: Vec<Found>,
    ) -> Option<Vec<Found>> {
        let is_rules = |path: &str| path.rsplit('/').next() == Some(SEMBLE_IGNORE);
        if self.parts.iter().zip(&deltas).any(|(part, delta)| {
            delta.gone.iter().any(|id| is_rules(&part.files[*id as usize].path))
                || delta.changed.keys().any(|id| is_rules(&part.files[*id as usize].path))
                || delta.added.iter().any(|(path, _)| is_rules(path))
        }) {
            return None;
        }
        let mut found: Vec<Found> = Vec::with_capacity(known.size_hint().0);
        for (record, known) in known.enumerate() {
            let Some((path, (part, id))) = known else { continue };
            if !deltas[part].gone.contains(&id) {
                let then = || self.parts[part].files.get(id as usize).map_or_else(Stamp::default, |file| file.stamp);
                let stamp = deltas[part].changed.remove(&id).unwrap_or_else(then);
                found.push(Found { path: path.into(), stamp, record: Some(record) });
            }
        }

        // What the rules have not judged yet: new files, and changed files that were not selected or not there.
        let before = found.len();
        let changed = self.parts.iter().zip(&deltas).flat_map(|(part, delta)| {
            delta.changed.keys().map(|id| part.files[*id as usize].path.as_str()).collect::<Vec<_>>()
        });
        let added = deltas.iter().flat_map(|delta| &delta.added).map(|(path, _)| path.as_str());
        let mut new: Vec<&str> = changed.chain(added).filter_map(|path| path.strip_prefix(&self.base)).collect();
        new.sort_unstable();
        for path in rules.select(new.into_iter()) {
            let stamp = Stamp::lstat(&rules.root.join(path)).unwrap_or_default();
            found.push(Found { path: path.into(), stamp, record: None });
        }
        let pruned = self.parts.iter().zip(&deltas).flat_map(|(part, delta)| {
            let is_known = |path: &str, flags| match flags & FLAG_HIDDEN {
                0 => find(&part.pruned, path).is_some(),
                _ => find(&self.parts[1].dirs, path).is_some(),
            };
            delta.pruned.iter().filter(move |(path, flags)| !is_known(path, *flags)).map(|(path, _)| path.as_str())
        });
        let pruned = pruned.filter_map(|path| path.strip_prefix(&self.base));
        found.extend(rules.walk_below(pruned));
        found.extend(entered);
        if found.len() > before {
            found.sort_by(|a, b| a.path.cmp(&b.path));
            found.dedup_by(|a, b| a.path == b.path);
        }
        Some(found)
    }
}

fn dir_rules(dir: &Path, names: &[&str]) -> Gitignore {
    let texts = names.iter().filter_map(|name| fs::read(dir.join(name)).ok());
    let lines: Vec<String> = texts.map(|text| String::from_utf8_lossy(&text).into_owned()).collect();
    ignore_rules(dir, &lines.join("\n"))
}

fn ignore_rules(dir: &Path, lines: &str) -> Gitignore {
    let mut builder = GitignoreBuilder::new(dir);
    for line in lines.lines() {
        // As git does, skip a pattern that is not a valid glob.
        let _ = builder.add_line(None, line);
    }
    builder.build().unwrap_or_else(|_| Gitignore::empty())
}

/// `.git/info/exclude`; in a worktree `.git` is a file that points to the git directory.
fn git_exclude(root: &Path) -> Option<Gitignore> {
    let mut git = root.join(".git");
    if let Ok(link) = fs::read_to_string(&git) {
        git = root.join(link.trim().trim_start_matches("gitdir:").trim());
        if let Ok(common) = fs::read_to_string(git.join("commondir")) {
            git = git.join(common.trim());
        }
    }
    let lines = fs::read(git.join("info/exclude")).ok()?;
    Some(ignore_rules(root, &String::from_utf8_lossy(&lines)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ignore_rules_of_every_level_apply() {
        let root = std::env::temp_dir().join(format!("ng-walk-test-{}", std::process::id()));
        let _ = fs::remove_dir_all(&root);
        for (path, text) in [
            (".gitignore", "gen/\n*.lua\n!dist/\n!*.foo\n/top.py\n"),
            (".git/info/exclude", "local.py\n"),
            (".git/hooks/a.py", ""),
            (".hidden/a.py", ""),
            ("a.py", ""),
            ("a.md", ""),
            ("data.foo", ""),
            ("build/a.py", ""),
            ("dist/a.py", ""),
            ("gen/a.py", ""),
            ("local.py", ""),
            ("sub/.gitignore", "!keep.lua\n"),
            ("sub/.sembleignore", "secret.py\n"),
            ("sub/drop.lua", ""),
            ("sub/keep.lua", ""),
            ("sub/secret.py", ""),
            ("sub/top.py", ""),
            ("top.py", ""),
        ] {
            fs::create_dir_all(root.join(path).parent().unwrap()).unwrap();
            fs::write(root.join(path), text).unwrap();
        }
        std::os::unix::fs::symlink(root.join("a.py"), root.join("link.py")).unwrap();
        let root = root.canonicalize().unwrap();
        let rules = Rules::new(&root, &root);
        let found = rules.walk().unwrap();
        let found: Vec<_> = found.iter().map(|file| file.path.to_str().unwrap()).collect();
        let expected = [".hidden/a.py", "a.py", "data.foo", "dist/a.py", "sub/keep.lua", "sub/top.py"];
        assert_eq!(found, expected);
        // The other way to the same answer: one path at a time.
        let all = [
            ".git/hooks/a.py",
            ".hidden/a.py",
            "a.md",
            "a.py",
            "build/a.py",
            "data.foo",
            "dist/a.py",
            "gen/a.py",
            "local.py",
            "sub/drop.lua",
            "sub/keep.lua",
            "sub/secret.py",
            "sub/top.py",
            "top.py",
        ];
        assert_eq!(rules.select(all.into_iter()), expected);
        fs::remove_dir_all(root).unwrap();
    }
}
