use std::cmp::Reverse;
use std::collections::HashMap;
use std::fs::{File, Metadata};
use std::io::{self, Read, Seek, SeekFrom, Write};
use std::ops::Range;
use std::os::fd::AsFd;
use std::os::unix::fs::FileExt;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::{Arc, Condvar, Mutex, MutexGuard, PoisonError};
use std::time::Instant;

use anyhow::Result;
use grep_regex::RegexMatcher;
use ignore::{DirEntry, WalkBuilder, WalkState};
use termcolor::Buffer;

use super::pattern::{Pattern, binary_detection};
use super::piece::{LongParts, Part, Piece, Split, SplitFile, Task};
use super::printer::{FileWriter, Pending};
use super::worker::Worker;
use super::{
    FAST_PIECES, FAST_THREADS, FAST_TIME, GrepArgs, MAX_EARLY, MAX_GROUP, MAX_GROUP_BYTES, MAX_NEEDLES, PIECE, SCANNED,
    SortKey, identity, is_searched, report, shown,
};
use crate::scope::{BigFile, Target, trace};

/// Searches what ripgrep would search. Returns whether anything matched, and whether there was any file.
pub(super) fn walk_and_search(
    args: &GrepArgs,
    paths: &[PathBuf],
    matcher: &RegexMatcher,
    writer: &FileWriter,
    stream_min: u64,
) -> Result<(bool, bool)> {
    let (found, searched) = (AtomicBool::new(false), AtomicBool::new(false));
    let mut walker = args.scope.walker(paths)?;
    walker.skip_stdout(true);
    let visitor = || {
        let mut worker = Worker::new(args, matcher, writer, &found);
        worker.stream_min = stream_min;
        let mut pending = Pending { worker, since: Instant::now() };
        let searched = &searched;
        move |path: &Path, is_named: bool| {
            searched.store(true, Ordering::Relaxed);
            let worker = &mut pending.worker;
            worker.detection = binary_detection(args, is_named);
            worker.search(path, shown(path, paths), false);
            // An error: stdout is closed.
            if worker.is_done() || pending.is_due() && pending.print().is_err() {
                return WalkState::Quit;
            }
            WalkState::Continue
        }
    };
    if args.is_sorted() {
        // shortcut: one thread, as in ripgrep, search the files as `search_targets` does when this is too slow.
        let mut visit = visitor();
        let _ = walk_sorted(args, &mut walker)
            .iter()
            .find(|entry| visit(entry.path(), entry.depth() == 0) == WalkState::Quit);
    } else {
        walker.build_parallel().run(|| {
            let mut visit = visitor();
            Box::new(move |entry| {
                let entry = entry.map_err(report).ok().filter(is_searched);
                entry.map_or(WalkState::Continue, |entry| visit(entry.path(), entry.depth() == 0))
            })
        });
    }
    trace("walk and search");
    Ok((found.into_inner(), searched.into_inner()))
}

/// The files of the walk in the order of `--sort` or `--sortr`, or by path.
pub(super) fn walk_sorted(args: &GrepArgs, walker: &mut WalkBuilder) -> Vec<DirEntry> {
    if args.sort.or(args.sortr).is_none_or(|key| matches!(key, SortKey::Path | SortKey::None)) {
        walker.sort_by_file_name(Ord::cmp);
    }
    let mut files: Vec<_> = walker.build().filter_map(|entry| entry.map_err(report).ok()).filter(is_searched).collect();
    if args.sortr == Some(SortKey::Path) {
        files.sort_by(|a, b| b.path().cmp(a.path()));
    }
    args.sort_by_time(&mut files, |entry| entry.path());
    files
}

/// Puts the files of the index into the order of `walk_sorted`. They come sorted as text, where `a.b` is before `a/b`.
pub(super) fn sort_targets(args: &GrepArgs, paths: &[PathBuf], targets: &mut [Target]) {
    if args.sortr == Some(SortKey::Path) {
        targets.sort_unstable_by(|a, b| Path::new(&b.path).cmp(Path::new(&a.path)));
    } else if args.sort == Some(SortKey::Path) {
        // The walk takes the arguments one by one, and no file is below two of them.
        let key = |target: &Target| paths.iter().position(|path| Path::new(&target.path).starts_with(path));
        targets.sort_by(|a, b| key(a).cmp(&key(b)).then_with(|| Path::new(&a.path).cmp(Path::new(&b.path))));
    } else {
        // Read now: a file that is searched in any case was not looked at. ripgrep leaves files with the same time in the
        // order of their directory, which nothing defines.
        args.sort_by_time(targets, |target| Path::new(&target.path));
    }
}

/// A result that has to wait for an earlier one.
enum Early {
    /// With `Worker::is_message`.
    File(Buffer, bool),
    /// With the text of its matching lines.
    Piece(Piece, Vec<u8>),
}

impl Early {
    fn new(worker: &mut Worker, piece: Option<Piece>) -> Self {
        let Some(mut piece) = piece else { return Self::File(worker.take_output(), worker.is_message) };
        if piece.text_len() > worker.content.len() / 2 {
            // With a copy of a long line it would be twice the memory.
            return Self::Piece(piece, std::mem::take(&mut worker.content));
        }
        let mut text = Vec::with_capacity(piece.text_len());
        for (_, range) in &mut piece.lines {
            let start = text.len();
            text.extend_from_slice(&worker.content[range.clone()]);
            *range = start..text.len();
        }
        Self::Piece(piece, text)
    }
}

/// Prints the results in the order of the tasks, each one as soon as everything before it is there.
struct Output<'a> {
    args: &'a GrepArgs,
    writer: &'a FileWriter,
    targets: &'a [Target],
    state: Mutex<OutputState>,
    /// Signals that another result is next.
    turn: Condvar,
    /// Nobody reads the output any more.
    closed: AtomicBool,
}

#[derive(Default)]
struct OutputState {
    /// The first task whose result nobody has begun to print.
    next: usize,
    /// Each with its part of `early_bytes`.
    early: HashMap<usize, (usize, Early)>,
    early_bytes: usize,
    /// Threads that wait for their turn.
    waiting: usize,
    /// Who takes this prints, without the lock: a thread with a result for later must not wait for a `write`.
    progress: Option<Progress>,
}

/// Line breaks and matching lines in the pieces of the current file so far.
#[derive(Default)]
struct Progress {
    newlines: u64,
    count: u64,
    /// After `Piece::nul`.
    is_over: bool,
    /// The line that goes on in the next piece, as far as it has been searched.
    long: Option<Part>,
}

impl Output<'_> {
    /// Takes the result of task number `order`: what `search_task` returned and left in `worker`.
    /// With `ahead` it never waits, and returns how much memory the result takes until its turn.
    fn put(&self, order: usize, tasks: &[Task], worker: &mut Worker, piece: Option<Piece>, ahead: bool) -> usize {
        let len = piece.as_ref().map_or_else(|| worker.printer.buffer().len(), Piece::text_len);
        let mut state = self.lock();
        let mut progress = loop {
            if order == state.next
                && let Some(progress) = state.progress.take()
            {
                break progress;
            }
            if self.closed.load(Ordering::Relaxed) {
                return 0;
            }
            if ahead || state.early_bytes + len <= MAX_EARLY {
                let counted = if ahead { 0 } else { len };
                state.early_bytes += counted;
                state.early.insert(order, (counted, Early::new(worker, piece)));
                return len;
            }
            // Tasks start in order, so the thread with the next result waits for nothing but the one that prints.
            state.waiting += 1;
            state = self.turn.wait(state).unwrap_or_else(PoisonError::into_inner);
            state.waiting -= 1;
        };
        state.next = order + 1;
        drop(state);
        let path = |task: &Task| &*self.targets[task.targets.start].path;
        self.print(|| match piece {
            Some(piece) => self.print_piece(&mut progress, path(&tasks[order]), &piece, &worker.content),
            None => self.writer.print(worker.printer.buffer(), worker.is_message),
        });
        loop {
            state = self.lock();
            let next = state.next;
            if state.waiting > 0 {
                self.turn.notify_all();
            }
            let Some((counted, early)) = state.early.remove(&next) else {
                state.progress = Some(progress);
                return 0;
            };
            state.next += 1;
            state.early_bytes -= counted;
            drop(state);
            self.print(|| match early {
                Early::File(buffer, is_message) => self.writer.print(&buffer, is_message),
                Early::Piece(piece, text) => self.print_piece(&mut progress, path(&tasks[next]), &piece, &text),
            });
        }
    }

    fn lock(&self) -> MutexGuard<'_, OutputState> {
        self.state.lock().unwrap_or_else(PoisonError::into_inner)
    }

    fn waits_for(&self, order: usize) -> bool {
        let state = self.lock();
        state.waiting > 0 && state.next == order
    }

    fn print(&self, print: impl FnOnce() -> io::Result<()>) {
        if !self.closed.load(Ordering::Relaxed) && print().is_err() {
            self.closed.store(true, Ordering::Relaxed);
        }
    }

    /// Prints in the format of ripgrep's printer. The pieces of a file come in order.
    fn print_piece(&self, progress: &mut Progress, path: &str, piece: &Piece, text: &[u8]) -> io::Result<()> {
        let mut out = io::BufWriter::new(io::stdout().lock());
        let is_counted = self.args.summary().is_some();
        let path_end = |end| if self.args.display.null { '\0' } else { end };
        let write_path = |out: &mut dyn Write| {
            if self.writer.with_path { write!(out, "{path}{}", path_end(':')) } else { Ok(()) }
        };
        let write_message = |out: &mut dyn Write, at: u64| {
            if self.writer.with_path {
                write!(out, "{path}: ")?;
            }
            writeln!(out, "binary file matches (found \"\\0\" byte around offset {at})")
        };
        let parts = piece.long.as_deref();
        if let (Some(long), Some(part)) = (&mut progress.long, parts.and_then(|parts| parts.head)) {
            *long = Part {
                start: long.start,
                end: part.end,
                matched: long.matched || part.matched,
                nul: long.nul.or(part.nul),
            };
        }
        if let Some((long, end)) = progress.long.and_then(|long| Some((long, long.end?))) {
            progress.newlines += 1;
            progress.count += u64::from(long.matched);
            let is_printed = long.matched && !is_counted && !progress.is_over;
            if let Some(at) = long.nul.filter(|_| is_printed) {
                write_message(&mut out, at)?;
                progress.is_over = true;
            } else if is_printed {
                write_path(&mut out)?;
                if self.args.has_line_numbers() {
                    write!(out, "{}:", progress.newlines)?;
                }
                if self.args.line_limit().is_some_and(|limit| end - long.start > limit) {
                    out.write_all(b"[Omitted long matching line]\n")?;
                } else if let Some(LongParts { file, .. }) = parts {
                    out.flush()?;
                    (&**file).seek(SeekFrom::Start(long.start))?;
                    io::copy(&mut (&**file).take(end - long.start), out.get_mut())?;
                    let mut last = [0];
                    file.read_exact_at(&mut last, end - 1)?;
                    out.write_all(if last == *b"\n" { b"" } else { b"\n" })?;
                }
            }
            progress.long = None;
        }
        for (line, range) in piece.lines.iter().filter(|_| !progress.is_over) {
            write_path(&mut out)?;
            if self.args.has_line_numbers() {
                write!(out, "{}:", progress.newlines + line)?;
            }
            let line = &text[range.clone()];
            if self.args.line_limit().is_some_and(|limit| line.len() as u64 > limit) {
                out.write_all(b"[Omitted long matching line]\n")?;
                continue;
            }
            out.write_all(line)?;
            if !line.ends_with(b"\n") {
                out.write_all(b"\n")?; // the last line of a file may lack it; the printer adds it too
            }
        }
        if self.args.summary.files_with_matches && progress.count == 0 && piece.count > 0 {
            write!(out, "{path}{}", path_end('\n'))?;
        }
        if let Some(at) = piece.nul.filter(|_| !progress.is_over) {
            write_message(&mut out, at)?;
            progress.is_over = true;
        }
        progress.long = parts.and_then(|parts| parts.tail).or(progress.long);
        progress.newlines += piece.newlines;
        progress.count += piece.count;
        if piece.is_last {
            if (self.args.summary.count || self.args.listing.count_matches) && progress.count > 0 {
                write_path(&mut out)?;
                writeln!(out, "{}", progress.count)?;
            }
            *progress = Progress::default();
        }
        out.flush()
    }
}

/// The units of work of a search in `targets`, in order.
fn tasks_for(args: &GrepArgs, writer: &FileWriter, targets: &[Target], sees_ends: bool, is_named: bool) -> Vec<Task> {
    let plain = args.is_plain() && !sees_ends && std::env::var_os("NG_NO_SPLIT").is_none();
    let past_nul = args.scope.unrestricted >= 3 && !args.text && !args.matching.invert_match;
    let past_nul = past_nul && (args.summary().is_none() || args.stops_at_match());
    // ripgrep prints something between two files, and so does the writer between two buffers.
    let max_group = if writer.separator.is_some() { 1 } else { MAX_GROUP };
    let mut tasks: Vec<Task> = Vec::new();
    let mut bytes = 0;
    for (target, file) in targets.iter().enumerate() {
        if let Some(BigFile { stamp, is_text }) = file.text.as_deref().filter(|big| plain && (big.is_text || past_nul))
        {
            let pieces = stamp.size.div_ceil(if *is_text { PIECE } else { PIECE * SCANNED });
            let split = Arc::new(Split {
                stamp: *stamp,
                pieces,
                file: Mutex::new(SplitFile::Closed),
                matched: AtomicBool::new(false),
                is_text: *is_text,
                is_named: is_named && !args.text,
            });
            tasks.extend((0..pieces).map(|piece| Task {
                targets: target..target + 1,
                piece,
                split: Some(split.clone()),
                taken: AtomicBool::new(false),
            }));
            continue;
        }
        bytes += file.size;
        if let Some(last) = tasks.last_mut()
            && last.split.is_none()
            && last.targets.len() < max_group
            && bytes <= MAX_GROUP_BYTES
        {
            last.targets.end += 1;
        } else {
            bytes = file.size;
            tasks.push(Task { targets: target..target + 1, piece: 0, split: None, taken: AtomicBool::new(false) });
        }
    }
    tasks
}

/// Searches the files that the index picked, or with `stream_min` those that the user named, on all cores, and prints the
/// results in the order of `targets`. Returns whether anything matched.
pub(super) fn search_targets(
    args: &GrepArgs,
    pattern: &Pattern,
    writer: &FileWriter,
    targets: &[Target],
    stream_min: Option<u64>,
) -> bool {
    let tasks = tasks_for(args, writer, targets, pattern.sees_ends, stream_min.is_some());
    let needles = pattern.query.needles().filter(|needles| needles.len() <= MAX_NEEDLES);
    let needles = needles.as_deref();
    let found = AtomicBool::new(false);
    let output = Output {
        args,
        writer,
        targets,
        state: Mutex::new(OutputState { progress: Some(Progress::default()), ..OutputState::default() }),
        turn: Condvar::new(),
        closed: AtomicBool::new(false),
    };
    let stdout = io::stdout().as_fd().try_clone_to_owned().and_then(|fd| File::from(fd).metadata());
    let stdout = stdout.ok().filter(Metadata::is_file).as_ref().map(identity);
    let next = AtomicUsize::new(0);
    // A thread costs 0.1 ms and 100 KB, as much as the search of this many bytes. To open a file costs as much as 16 KB.
    let work = targets.iter().fold(0, |work, file| work + file.size + (16 << 10));
    let threads = args.scope.threads().min(tasks.len()).min(1 + usize::try_from(work / (768 << 10)).unwrap_or(0));
    std::thread::scope(|scope| {
        let (output, tasks, next, found) = (&output, &tasks, &next, &found);
        // `first`: how many pieces of each big file this thread searches before everything else.
        let work = move |first: u64, on_slow: &dyn Fn()| {
            let mut worker = Worker::new(args, &pattern.matcher, writer, found);
            worker.needles = needles;
            // These look at the line as a whole, or need every match in it.
            worker.is_bounded =
                pattern.is_bounded && !(args.matching.invert_match || args.only_matching || args.listing.count_matches);
            if let Some(min) = stream_min {
                worker.stream_min = min;
                worker.detection = binary_detection(args, true);
            } else {
                worker.output = stdout;
            }
            let (mut tried, begun) = (0, Instant::now());
            let mut run = |order: usize, ahead| {
                if tried < FAST_PIECES {
                    tried += 1;
                    if begun.elapsed() > FAST_TIME {
                        tried = FAST_PIECES;
                        on_slow();
                    }
                }
                let task = &tasks[order];
                if task.taken.swap(true, Ordering::Relaxed) {
                    return 0;
                }
                let piece = worker.search_task(task, targets, || output.waits_for(order));
                if worker.is_done() {
                    output.closed.store(true, Ordering::Relaxed); // and no thread waits: there is no output
                }
                let len = output.put(order, tasks, &mut worker, piece, ahead);
                worker.shrink();
                len
            };
            let is_open = || !output.closed.load(Ordering::Relaxed);
            let size = |order: &usize| tasks[*order].split.as_ref().map(|split| split.stamp.size);
            let is_first = |order: &usize| size(order).is_some() && tasks[*order].piece < first;
            let mut pieces: Vec<usize> = (0..tasks.len()).filter(is_first).collect();
            pieces.sort_by_key(|order| Reverse(size(order)));
            let mut pieces = pieces.into_iter();
            let mut held = 0;
            while let Some(order) = pieces.next().filter(|_| is_open() && held <= MAX_EARLY) {
                held += run(order, true);
            }
            while is_open() {
                // In path order, so that only the results of the tasks that run now can wait for an earlier one.
                let order = next.fetch_add(1, Ordering::Relaxed);
                if order >= tasks.len() {
                    break;
                }
                run(order, false);
            }
        };
        // One thread starts with the big files, the largest first: at the end of the list they would keep the others
        // waiting. Another one starts with the start of each: a minified file can be one line of megabytes.
        let start = move |range: Range<usize>| {
            for thread in range {
                scope.spawn(move || work(u64::from(thread == 1), &|| {}));
            }
        };
        let is_pieces = stream_min.is_some() && tasks.iter().all(|task| task.split.is_some());
        let now = if is_pieces { threads.min(FAST_THREADS) } else { threads };
        start(1..now);
        work(if threads > 1 { u64::MAX } else { 0 }, &|| start(now..threads));
    });
    trace(if tasks.iter().any(|task| task.split.is_some()) { "search in pieces" } else { "search" });
    found.into_inner()
}
