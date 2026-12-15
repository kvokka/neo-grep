//! Which files are searched, by semble's rules: an allow-list of extensions, `.gitignore` and `.sembleignore`, a fixed
//! list of ignored directories, no symlinks, at most 1 MB. Hidden files are not special.

use std::fs;
use std::path::{Path, PathBuf};

use ignore::gitignore::{Gitignore, GitignoreBuilder};

use super::chunk;

const IGNORED_DIRS: &str = ".git/\n.hg/\n.svn/\n__pycache__/\nnode_modules/\n.venv/\nvenv/\n.tox/\n.mypy_cache/\n\
    .pytest_cache/\n.ruff_cache/\n.cache/\n.semble/\n.next/\ndist/\nbuild/\n.eggs/";
const IGNORE_FILES: [&str; 2] = [".gitignore", ".sembleignore"];
const MAX_FILE_BYTES: u64 = 1_000_000;

/// Every file to search under `root` (an absolute path without symlinks) with its size, in name order.
pub fn files(root: &Path) -> std::io::Result<Vec<(PathBuf, u64)>> {
    let mut ignores = vec![ignore_rules(root, IGNORED_DIRS)];
    ignores.extend(git_exclude(root));
    // Below the current directory, the ignore files on the way to the root count as well.
    let cwd = std::env::current_dir()?.canonicalize()?;
    let between: Vec<&Path> = root.ancestors().skip(1).take_while(|dir| dir.starts_with(&cwd)).collect();
    ignores.extend(between.into_iter().rev().map(|dir| dir_rules(dir, &IGNORE_FILES)));
    let mut found = Vec::new();
    walk(root, &mut ignores, &mut found)?;
    Ok(found)
}

fn walk(dir: &Path, ignores: &mut Vec<Gitignore>, found: &mut Vec<(PathBuf, u64)>) -> std::io::Result<()> {
    let mut entries: Vec<_> = fs::read_dir(dir)?.filter_map(Result::ok).collect();
    entries.sort_unstable_by_key(fs::DirEntry::file_name);
    let outer = ignores.len();
    let names: Vec<&str> =
        IGNORE_FILES.into_iter().filter(|name| entries.iter().any(|entry| entry.file_name() == *name)).collect();
    if !names.is_empty() {
        ignores.push(dir_rules(dir, &names));
    }
    for entry in entries {
        let Ok(kind) = entry.file_type() else { continue };
        let path = entry.path();
        // The innermost rule that says anything decides.
        let rule = ignores.iter().rev().map(|rules| rules.matched(&path, kind.is_dir())).find(|rule| !rule.is_none());
        if rule.as_ref().is_some_and(ignore::Match::is_ignore) {
            continue;
        }
        if kind.is_dir() {
            // A directory we cannot list, or that is gone by now, has nothing to search.
            let _ = walk(&path, ignores, found);
        } else if kind.is_file() {
            // `!*.foo` asks for files whose extension is not on the list.
            let asked_for = || {
                rule.as_ref()
                    .and_then(ignore::Match::inner)
                    .is_some_and(|glob| Path::new(glob.original().trim_end_matches('/')).extension().is_some())
            };
            if (chunk::is_code(&path) || asked_for())
                && let Ok(meta) = entry.metadata()
                && meta.len() <= MAX_FILE_BYTES
            {
                found.push((path, meta.len()));
            }
        }
    }
    ignores.truncate(outer);
    Ok(())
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
        let big = "x".repeat(1_000_001);
        for (path, text) in [
            (".gitignore", "gen/\n*.lua\n!dist/\n!*.foo\n/top.py\n"),
            (".git/info/exclude", "local.py\n"),
            (".git/hooks/a.py", ""),
            (".hidden/a.py", ""),
            ("a.py", ""),
            ("a.md", ""),
            ("big.py", &big),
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
        let found = files(&root).unwrap();
        let found: Vec<_> = found.iter().map(|(path, _)| path.strip_prefix(&root).unwrap().to_str().unwrap()).collect();
        assert_eq!(found, [".hidden/a.py", "a.py", "data.foo", "dist/a.py", "sub/keep.lua", "sub/top.py"]);
        fs::remove_dir_all(root).unwrap();
    }
}
