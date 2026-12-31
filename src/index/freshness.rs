use std::borrow::Cow;
use std::io;
use std::path::{Path, PathBuf};

use super::listing::{global_excludes, list};
use super::table::{Entry, Files, Stamp, find};
use super::{
    BLOCK_ROWS, Delta, FLAG_ALWAYS, FLAG_BINARY, Index, KIND_DIR, KIND_FILE, RULE_GLOBAL, RULE_LOCAL, RULES_MASK,
};
use crate::scope::{is_below, trace};

impl Index {
    /// Compares the index with the disk. `None`: a rule that selects files may have changed, or something could not be
    /// read, so the file list itself is in doubt and the index must be rebuilt.
    pub fn delta(&self) -> Option<Delta> {
        self.delta_below(&[""], &(0..self.len).collect::<Vec<_>>())
    }

    /// `delta` for a search in the directories `roots`, with no more `stat` calls than that needs. `files` are the ids
    /// of the files whose content matters, ascending. A file that is searched in any case is not one of them: that it
    /// is still there, and still a regular file, shows in the directory.
    pub fn delta_below(&self, roots: &[&str], files: &[u32]) -> Option<Delta> {
        let is_relevant =
            |dir: &str| roots.iter().any(|root| dir == *root || is_below(dir, root) || is_below(root, dir));
        let mut global = None;
        for rule in self.rules.iter() {
            let path = Path::new(rule.path);
            let dir = || path.parent()?.strip_prefix(&self.root).ok()?.to_str();
            if rule.flags == RULE_LOCAL && dir().is_some_and(|dir| !is_relevant(dir)) {
                continue;
            }
            let now = Stamp::stat(path).ok()?;
            let same = now == rule.stamp && (now.kind == 0 || !now.is_racy(self.built));
            // Of a directory like `.git` only the presence matters.
            let same = same || now.kind == KIND_DIR && rule.stamp.kind == KIND_DIR;
            if !same || rule.flags == RULE_GLOBAL && path != global.get_or_insert_with(global_excludes) {
                return None;
            }
        }
        trace("stat rule files");
        // `None` for a directory that puts the list in doubt.
        let stat_dirs = || {
            let dirs: Vec<u32> = (0..self.dirs.len()).filter(|id| is_relevant(self.dirs.path(*id))).collect();
            let dirs = par_filter_map(
                &dirs,
                || (),
                |(), &id| {
                    let (then, flags) = (self.dirs.stamp(id), self.dirs.flags(id));
                    let now = Stamp::lstat(&self.on_disk(self.dirs.path(id))).ok();
                    match now {
                        Some(now) if now.kind == 0 => Some(Some((id, false))),
                        Some(now) if now.kind == KIND_DIR => {
                            // A rule file can have come and gone while the build was walking.
                            let in_doubt =
                                then.changed_during(self.built) || then.is_racy(self.built) && flags & RULES_MASK != 0;
                            (in_doubt || now != then || now.is_racy(self.built))
                                .then_some((!in_doubt).then_some((id, true)))
                        }
                        _ => Some(None),
                    }
                },
            );
            trace("stat dirs");
            dirs.into_iter().collect::<Option<Vec<(u32, bool)>>>()
        };
        let stat = |rows: &mut Files, id| {
            let rows = rows.at(id)?;
            let now = Stamp::lstat(&self.on_disk(rows.path(id)))?;
            Ok::<_, io::Error>(match now {
                _ if now.kind != KIND_FILE => Some((id, None)),
                _ if now == rows.stamp(id) && !now.is_racy(self.built) => None,
                _ => Some((id, Some(now))),
            })
        };
        let stat_files = |files: &[u32]| par_filter_map(files, || self.files(), |rows, &id| stat(rows, id).transpose());
        let (dirs, mut states) = std::thread::scope(|scope| {
            let dirs = scope.spawn(stat_dirs);
            let states = stat_files(files);
            (dirs.join().expect("stat worker panicked"), states)
        });
        let dirs = dirs?;
        // Only there can a file be gone or have become something else.
        let (mut more, mut rows) = (Vec::new(), self.files());
        for &(id, _) in &dirs {
            let dir = self.dirs.path(id);
            let skip = if dir.is_empty() { 0 } else { dir.len() + 1 };
            for id in self.below(dir).ok()? {
                if files.binary_search(&id).is_err() && !rows.at(id).ok()?.path(id)[skip..].contains('/') {
                    more.push(id);
                }
            }
        }
        states.extend(stat_files(&more));
        let mut delta = Delta::default();
        for state in states {
            match state.ok()? {
                (id, Some(now)) => drop(delta.changed.insert(id, now)),
                (id, None) => drop(delta.gone.insert(id)),
            }
        }
        trace("stat files");
        // A directory that is gone has changed the one above it.
        let changed: Vec<Entry<&str>> =
            dirs.into_iter().filter(|(_, exists)| *exists).filter_map(|(id, _)| self.dirs.get(id)).collect();
        if !changed.is_empty() {
            self.relist(&changed, &mut delta)?;
            trace("list changed dirs");
        }
        Some(delta)
    }

    /// Where `path` is. A path from the current directory is shorter to resolve, and there are thousands of them.
    fn on_disk<'a>(&self, path: &'a str) -> Cow<'a, Path> {
        match self.here.as_ref().and_then(|here| path.strip_prefix(here.as_str())) {
            Some(path) if !path.is_empty() => Cow::Borrowed(Path::new(path)),
            _ => Cow::Owned(self.root.join(path)),
        }
    }

    /// Whether a rebuild pays off: changed files are searched directly, which is right but slow once there are many.
    pub fn is_outdated(&self, delta: &Delta) -> bool {
        delta.changed.len() + delta.added.len() > (self.len as usize / 20).max(256)
    }

    /// Lists the changed directories `dirs`, sorted by path, again and adds what is new in them to `delta`.
    fn relist(&self, dirs: &[Entry<&str>], delta: &mut Delta) -> Option<()> {
        let at = |dir: &str| self.root.join(dir);
        let starts: Vec<PathBuf> = dirs.iter().map(|dir| at(dir.path)).collect();
        let mut children = list(&self.root, &starts, true, self.part).ok()?;
        for (path, flags) in &children.dirs {
            let known = dirs.binary_search_by(|dir| dir.path.cmp(path));
            if known.is_ok_and(|at| (dirs[at].flags ^ flags) & RULES_MASK != 0) {
                return None; // an ignore file or a repository boundary came or went
            }
        }
        // A new directory is not in `dirs`, so it is listed whole.
        children.dirs.retain(|(path, _)| find(&self.dirs, path).is_none());
        let starts: Vec<PathBuf> = children.dirs.iter().map(|(path, _)| at(path)).collect();
        if !starts.is_empty() {
            let new = list(&self.root, &starts, false, self.part).ok()?;
            children.files.extend(new.files);
            children.pruned.extend(new.pruned);
        }
        let mut rows = self.files();
        for (path, flags) in children.files {
            let block = self.blocks.partition_point(|first| first <= &*path).checked_sub(1);
            let known = match block {
                Some(block) => find(rows.at(block * BLOCK_ROWS).ok()?, &path),
                None => None,
            };
            match known {
                None => delta.added.push((path, flags)),
                Some(known) if known.flags & !(FLAG_ALWAYS | FLAG_BINARY) == flags => {}
                Some(_) => return None,
            }
        }
        delta.added.sort_unstable();
        delta.added.dedup();
        delta.pruned = children.pruned;
        Some(())
    }
}

/// Calls `work` with each item and the state of the thread from `init`, and keeps the results in order. `work` is a
/// `stat` or two.
pub(super) fn par_filter_map<T: Sync, S, R: Send>(
    items: &[T],
    init: impl Fn() -> S + Sync,
    work: impl Fn(&mut S, &T) -> Option<R> + Sync,
) -> Vec<R> {
    // A thread takes as long to start as 50 `stat` calls, and 2 MB of memory where its heap gets a huge page.
    let threads = std::thread::available_parallelism().map_or(1, |n| n.get().min(8)).min(items.len() / 2048 + 1);
    let run = |part: &[T]| {
        let mut state = init();
        part.iter().filter_map(|item| work(&mut state, item)).collect::<Vec<_>>()
    };
    std::thread::scope(|scope| {
        let mut parts = items.chunks(items.len().div_ceil(threads).max(1));
        let own = parts.next().unwrap_or_default();
        let workers: Vec<_> = parts.map(|part| scope.spawn(|| run(part))).collect();
        let mut results = run(own);
        results.extend(workers.into_iter().flat_map(|w| w.join().expect("stat worker panicked")));
        results
    })
}
