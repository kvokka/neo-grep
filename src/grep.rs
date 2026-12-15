//! Exact search. It runs ripgrep's own library crates, so the results match ripgrep.

use std::collections::HashMap;
use std::ffi::OsString;
use std::fs::{File, Metadata};
use std::io::{self, IsTerminal, Read, Seek, Write};
use std::os::fd::AsFd;
use std::os::unix::fs::{FileExt, MetadataExt};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::{Arc, Condvar, Mutex, PoisonError};

use anyhow::{Context, Result, bail};
use grep_printer::{JSON, Standard, StandardBuilder, Summary, SummaryBuilder, SummaryKind};
use grep_regex::{RegexMatcher, RegexMatcherBuilder};
use grep_searcher::{BinaryDetection, Searcher, SearcherBuilder, Sink, SinkMatch};
use ignore::{DirEntry, WalkState};
use termcolor::{Buffer, BufferWriter, ColorChoice};

use crate::index::Stamp;
use crate::litquery::{self, LitQuery};
use crate::scope::{Found as InScope, Scope, Target, trace};

/// Flags keep ripgrep's names and meaning.
#[derive(clap::Args)]
#[allow(clippy::struct_excessive_bools)] // one bool per ripgrep flag
pub struct GrepArgs {
    /// PATTERN, then paths. With -e, all of them are paths
    args: Vec<OsString>,
    /// A pattern to search for; may be given several times
    #[arg(short = 'e', long = "regexp")]
    regexps: Vec<String>,
    /// Treat patterns as literal strings
    #[arg(short = 'F', long)]
    fixed_strings: bool,
    /// Case-insensitive search
    #[arg(short = 'i', long, overrides_with = "smart_case")]
    ignore_case: bool,
    /// Case-insensitive unless the pattern has an uppercase letter
    #[arg(short = 'S', long, overrides_with = "ignore_case")]
    smart_case: bool,
    /// Match only at word boundaries
    #[arg(short = 'w', long)]
    word_regexp: bool,
    /// Let a match span several lines
    #[arg(short = 'U', long)]
    multiline: bool,
    /// With -U, let `.` match a line break
    #[arg(long)]
    multiline_dotall: bool,
    /// Print only the paths that have a match
    #[arg(short = 'l', long, overrides_with_all = ["count", "json", "count_matches", "files"])]
    files_with_matches: bool,
    /// Print the number of matching lines per file, with -o the number of matches
    #[arg(short = 'c', long, overrides_with_all = ["files_with_matches", "json", "count_matches", "files"])]
    count: bool,
    /// Print only the found parts
    #[arg(short = 'o', long)]
    only_matching: bool,
    /// Do not print line numbers
    #[arg(short = 'N', long)]
    no_line_number: bool,
    /// Print the column of the first match
    #[arg(long)]
    column: bool,
    /// Print results as JSON Lines, in ripgrep's format but without its last record, the summary
    #[arg(long, overrides_with_all = ["files_with_matches", "count", "count_matches", "files"])]
    json: bool,
    /// Limit the matching lines per file
    #[arg(short = 'm', long)]
    max_count: Option<u64>,
    /// Lines of context after a match
    #[arg(short = 'A', long)]
    after_context: Option<usize>,
    /// Lines of context before a match
    #[arg(short = 'B', long)]
    before_context: Option<usize>,
    /// Lines of context around a match
    #[arg(short = 'C', long)]
    context: Option<usize>,
    /// Search binary files as text
    #[arg(short = 'a', long)]
    text: bool,
    /// Print the number of matches per file
    #[arg(long, overrides_with_all = ["files_with_matches", "count", "json", "files"])]
    count_matches: bool,
    /// Print the files that would be searched, and search nothing
    #[arg(long, overrides_with_all = ["files_with_matches", "count", "json", "count_matches"])]
    files: bool,
    #[command(flatten)]
    scope: Scope,
}

impl GrepArgs {
    fn context(&self) -> (usize, usize) {
        let side = |side: Option<usize>| side.or(self.context).unwrap_or(0);
        (side(self.before_context), side(self.after_context))
    }

    /// The kind of summary to print, or `None` to print matches.
    fn summary(&self) -> Option<SummaryKind> {
        if self.files_with_matches {
            Some(SummaryKind::PathWithMatch)
        } else if self.count_matches || self.count && self.only_matching {
            Some(SummaryKind::CountMatches)
        } else {
            self.count.then_some(SummaryKind::Count)
        }
    }

    /// Counting line breaks costs time, and a summary does not show them.
    fn has_line_numbers(&self) -> bool {
        !self.no_line_number && self.summary().is_none()
    }
}

/// Whether something went wrong. The search goes on, and the exit code is 2 at the end.
static FAILED: AtomicBool = AtomicBool::new(false);

fn report(err: impl std::fmt::Display) {
    eprintln!("ng: {err}");
    FAILED.store(true, Ordering::Relaxed);
}

enum Printer {
    Standard(Standard<Buffer>),
    Summary(Summary<Buffer>),
    Json(JSON<Buffer>),
}

impl Printer {
    fn new(args: &GrepArgs, buffer: Buffer, with_path: bool) -> Self {
        if args.json {
            Self::Json(JSON::new(buffer))
        } else if let Some(kind) = args.summary() {
            Self::Summary(SummaryBuilder::new().kind(kind).path(with_path).build(buffer))
        } else {
            Self::Standard(
                StandardBuilder::new()
                    .heading(io::stdout().is_terminal())
                    .path(with_path)
                    .column(args.column)
                    .only_matching(args.only_matching)
                    .build(buffer),
            )
        }
    }

    fn buffer(&mut self) -> &mut Buffer {
        match self {
            Self::Standard(p) => p.get_mut(),
            Self::Summary(p) => p.get_mut(),
            Self::Json(p) => p.get_mut(),
        }
    }

    /// Returns whether anything matched.
    fn search(
        &mut self,
        searcher: &mut Searcher,
        matcher: &RegexMatcher,
        mut file: &File,
        shown: &Path,
        in_memory: bool,
    ) -> io::Result<bool> {
        // A big file is read whole only when that can make a difference, which takes a NUL byte.
        // shortcut: a file with one takes as much memory as it is long, map it once there is a safe way.
        let size = if in_memory { file.metadata()?.len() } else { 0 };
        let in_memory = size > 0 && (size < STREAM_MIN || has_nul(file)?);
        let content = in_memory
            .then(|| {
                let mut content = Vec::new();
                file.read_to_end(&mut content).map(|_| content)
            })
            .transpose()?;
        macro_rules! search {
            ($printer:expr) => {{
                let mut sink = $printer.sink_with_path(matcher, shown);
                match content {
                    Some(content) => searcher.search_slice(matcher, &content, &mut sink),
                    None => searcher.search_file(matcher, file, &mut sink),
                }?;
                sink.has_match()
            }};
        }
        Ok(match self {
            Self::Standard(p) => search!(p),
            Self::Summary(p) => search!(p),
            Self::Json(p) => search!(p),
        })
    }
}

/// Whether there is a NUL byte in `file`. Leaves the position at the start.
fn has_nul(mut file: &File) -> io::Result<bool> {
    let mut buffer = vec![0; 256 << 10];
    loop {
        let len = file.read(&mut buffer)?;
        let found = memchr::memchr(0, &buffer[..len]).is_some();
        if found || len == 0 {
            file.rewind()?;
            return Ok(found);
        }
    }
}

/// One thread's searcher and printer. After `search`, the buffer holds the output of that file only.
struct Worker<'a> {
    args: &'a GrepArgs,
    /// A clone for this thread: all threads would wait for the one cache of a shared regex.
    matcher: RegexMatcher,
    searcher: Searcher,
    /// For the pieces of a file: a piece can start with the bytes of a byte order mark, which is then plain content.
    piece_searcher: Searcher,
    printer: Printer,
    /// ripgrep maps files into memory when all its arguments are files, and then looks for NUL bytes in fewer places.
    in_memory: bool,
    /// Device and inode of the file that the output goes to, which must not become input. The walk sees to it itself.
    output: Option<(u64, u64)>,
}

impl<'a> Worker<'a> {
    fn new(args: &'a GrepArgs, matcher: &RegexMatcher, buffer: Buffer, with_path: bool) -> Self {
        Self {
            args,
            matcher: matcher.clone(),
            searcher: build_searcher(args, true),
            piece_searcher: build_searcher(args, false),
            printer: Printer::new(args, buffer, with_path),
            in_memory: false,
            output: None,
        }
    }

    /// Leaves the output for a whole file in the printer, or returns what is in a piece.
    fn search_task(&mut self, task: &Task, path: &str, content: &mut Vec<u8>) -> Option<Piece> {
        self.printer.buffer().clear();
        let whole = |worker: &mut Self| {
            worker.search(Path::new(path), Path::new(path), true);
            None
        };
        let Some(split) = &task.split else { return whole(self) };
        let Some(file) = split.file(path) else { return if task.piece == 0 { whole(self) } else { None } };
        let mut piece = Piece { is_last: task.piece + 1 == split.pieces, ..Piece::default() };
        if split.matched.load(Ordering::Relaxed) {
            return Some(piece);
        }
        let mut search = || {
            let lines = read_piece(&file, split.stamp.size, task.piece, content)?;
            let lines = &content[lines];
            let mut sink = Collect { piece: &mut piece, args: self.args, end: 0 };
            self.piece_searcher.search_slice(&self.matcher, lines, &mut sink)?;
            if self.args.has_line_numbers() {
                let rest = &lines[sink.end..];
                piece.newlines += memchr::memchr_iter(b'\n', rest).count() as u64;
            }
            Ok::<_, io::Error>(())
        };
        if let Err(err) = search() {
            report(format_args!("{path}: {err}"));
        }
        if self.args.files_with_matches && piece.count > 0 {
            split.matched.store(true, Ordering::Relaxed);
        }
        Some(piece)
    }

    /// Returns whether anything matched.
    fn search(&mut self, path: &Path, shown: &Path, may_be_gone: bool) -> bool {
        self.printer.buffer().clear();
        let result = File::open(path).and_then(|file| {
            if self.output.is_some() && self.output == Some(identity(&file.metadata()?)) {
                return Ok(false);
            }
            self.printer.search(&mut self.searcher, &self.matcher, &file, shown, self.in_memory)
        });
        match result {
            Ok(matched) => matched,
            Err(err) => {
                if !(may_be_gone && err.kind() == io::ErrorKind::NotFound) {
                    report(format_args!("{}: {err}", shown.display()));
                }
                false
            }
        }
    }
}

/// Returns whether anything matched.
pub fn run(args: &GrepArgs) -> Result<bool> {
    trace("start");
    let (patterns, paths) = split_patterns_and_paths(args)?;
    if paths.iter().any(|path| path == "-") {
        bail!("stdin is not supported");
    }
    let found = if args.files {
        list_files(args, &paths)?
    } else if args.max_count == Some(0) {
        false // ripgrep does not even look at the paths
    } else {
        search(args, &patterns, &paths)?
    };
    if FAILED.load(Ordering::Relaxed) {
        bail!("the result is not complete");
    }
    Ok(found)
}

fn search(args: &GrepArgs, patterns: &[String], paths: &[PathBuf]) -> Result<bool> {
    // These search past a NUL byte, where the index did not look.
    let past_nul = args.multiline || args.text;
    // The regex compiles while the index picks the candidate files: both cost milliseconds.
    let (matcher, in_scope) = std::thread::scope(|scope| {
        let matcher = scope.spawn(|| build_matcher(args, patterns));
        let in_scope = args.scope.find(paths, &prefilter(args, patterns), past_nul);
        (matcher.join().expect("regex thread panicked"), in_scope)
    });
    let (matcher, in_scope) = (matcher?, in_scope?);
    // ripgrep prints no path when the only target is one file.
    let with_path = paths.len() != 1 || paths[0].is_dir();
    let terminal = io::stdout().is_terminal();
    let mut writer = BufferWriter::stdout(if terminal { ColorChoice::Auto } else { ColorChoice::Never });
    if !args.json && args.summary().is_none() {
        let between_files = if terminal { Some("") } else { (args.context() != (0, 0)).then_some("--") };
        writer.separator(between_files.map(|separator| separator.as_bytes().to_vec()));
    }
    trace("setup");
    let (found, searched) = match in_scope {
        Some(InScope { targets, any }) => (search_targets(args, &matcher, &writer, &targets), any),
        None => walk_and_search(args, paths, &matcher, &writer, with_path)?,
    };
    if paths.is_empty() && !searched {
        report("no file was searched, the filters or the ignore files exclude everything");
    }
    Ok(found)
}

fn identity(meta: &Metadata) -> (u64, u64) {
    (meta.dev(), meta.ino())
}

/// Whether ripgrep searches what the walk found: regular files, and anything but a directory that the user named.
fn is_searched(entry: &DirEntry) -> bool {
    if entry.depth() == 0 { !entry.path().is_dir() } else { entry.file_type().is_some_and(|t| t.is_file()) }
}

/// How ripgrep shows a path: `./` only when the user gave it.
fn shown<'a>(path: &'a Path, paths: &[PathBuf]) -> &'a Path {
    if paths.is_empty() { path.strip_prefix("./").unwrap_or(path) } else { path }
}

/// Searches what ripgrep would search. Returns whether anything matched, and whether there was any file.
fn walk_and_search(
    args: &GrepArgs,
    paths: &[PathBuf],
    matcher: &RegexMatcher,
    writer: &BufferWriter,
    with_path: bool,
) -> Result<(bool, bool)> {
    let (found, searched) = (AtomicBool::new(false), AtomicBool::new(false));
    let in_memory =
        !cfg!(target_os = "macos") && (1..=10).contains(&paths.len()) && paths.iter().all(|path| path.is_file());
    args.scope.walker(paths)?.skip_stdout(true).build_parallel().run(|| {
        let mut worker = Worker::new(args, matcher, writer.buffer(), with_path);
        worker.in_memory = in_memory;
        let (found, searched) = (&found, &searched);
        Box::new(move |entry| {
            let entry = match entry {
                Ok(entry) => entry,
                Err(err) => {
                    report(err);
                    return WalkState::Continue;
                }
            };
            if !is_searched(&entry) {
                return WalkState::Continue;
            }
            searched.store(true, Ordering::Relaxed);
            worker.searcher.set_binary_detection(binary_detection(args, entry.depth() == 0));
            if worker.search(entry.path(), shown(entry.path(), paths), false) {
                found.store(true, Ordering::Relaxed);
            }
            if writer.print(worker.printer.buffer()).is_err() {
                return WalkState::Quit; // stdout is closed
            }
            WalkState::Continue
        })
    });
    trace("walk and search");
    Ok((found.into_inner(), searched.into_inner()))
}

/// A file of at least this size is searched in pieces on all cores: one file must not bound the wall time.
pub const SPLIT_MIN: u64 = 1 << 20;
/// From this size a file that the user named is read whole only if it must be.
const STREAM_MIN: u64 = 256 << 20;
const PIECE: u64 = 256 << 10;
/// Output that waits for an earlier file may take this much memory.
const MAX_EARLY: usize = 4 << 20;

/// A unit of work: a whole file, or one piece of a split file.
struct Task {
    target: usize,
    piece: u64,
    /// A whole file has none.
    split: Option<Arc<Split>>,
}

/// What the pieces of one file share.
struct Split {
    /// The state of the file that the index describes: there is no NUL byte in it.
    stamp: Stamp,
    pieces: u64,
    file: Mutex<SplitFile>,
    /// With `-l` one match is enough.
    matched: AtomicBool,
}

/// The first piece opens the file, and the last one closes it.
enum SplitFile {
    Closed,
    Open {
        file: Arc<File>,
        /// Pieces that have not asked for the file yet.
        left: u64,
    },
    Unsuitable,
}

impl Split {
    /// The file to read a piece from. `None`: it has changed or has a byte order mark, which the searcher handles for a
    /// file but not for a slice. All pieces get the same answer.
    fn file(&self, path: &str) -> Option<Arc<File>> {
        let open = || {
            let file = File::open(path).ok()?; // the search of the whole file reports it
            let mut start = [0; 3];
            file.read_exact_at(&mut start, 0).ok()?;
            let unchanged = Stamp::new(file.metadata()).ok()? == self.stamp;
            (unchanged && start != [0xEF, 0xBB, 0xBF]).then(|| Arc::new(file))
        };
        let mut state = self.file.lock().unwrap_or_else(PoisonError::into_inner);
        if matches!(*state, SplitFile::Closed) {
            *state = open().map_or(SplitFile::Unsuitable, |file| SplitFile::Open { file, left: self.pieces });
        }
        let SplitFile::Open { file, left } = &mut *state else { return None };
        let file = file.clone();
        *left -= 1;
        if *left == 0 {
            *state = SplitFile::Closed;
        }
        Some(file)
    }
}

/// What one piece found. Line numbers count from the start of the piece.
#[derive(Default)]
struct Piece {
    is_last: bool,
    /// Line breaks in the piece, if the output needs them.
    newlines: u64,
    count: u64,
    /// Line number and the end of the line in `bytes`.
    lines: Vec<(u64, usize)>,
    bytes: Vec<u8>,
}

/// Puts the matching lines of a slice in `piece`, or only counts them.
struct Collect<'a> {
    piece: &'a mut Piece,
    args: &'a GrepArgs,
    /// Where the last matching line ends.
    end: usize,
}

impl Sink for Collect<'_> {
    type Error = io::Error;

    fn matched(&mut self, _: &Searcher, found: &SinkMatch<'_>) -> io::Result<bool> {
        let piece = &mut *self.piece;
        piece.count += 1;
        if self.args.summary().is_none() {
            piece.bytes.extend_from_slice(found.bytes());
            if !piece.bytes.ends_with(b"\n") {
                piece.bytes.push(b'\n'); // the last line of a file may lack it; the printer adds it too
            }
            let line = found.line_number().unwrap_or(0);
            piece.lines.push((line, piece.bytes.len()));
            (piece.newlines, self.end) = (line, found.bytes_range_in_buffer().end);
        }
        Ok(!self.args.files_with_matches)
    }
}

/// Reads the lines that start in the share `piece` of `file` into `buffer`, and returns where they are there.
fn read_piece(file: &File, size: u64, piece: u64, buffer: &mut Vec<u8>) -> io::Result<std::ops::Range<usize>> {
    // One byte more: the line break in front tells that a line starts right at the edge.
    let from = (piece * PIECE).saturating_sub(1);
    let mut end = 0;
    // Grows only: to clear it again for every piece costs as much as a read.
    let mut read_to = |buffer: &mut Vec<u8>, to: u64| {
        let start = end;
        end = usize::try_from(to.min(size) - from).map_err(io::Error::other)?;
        buffer.resize(buffer.len().max(end), 0);
        file.read_exact_at(&mut buffer[start..end], from + start as u64)?;
        Ok::<_, io::Error>(start..end)
    };
    let mut to = (piece + 1) * PIECE;
    let share = read_to(buffer, to)?;
    let start = if piece == 0 { Some(0) } else { memchr::memchr(b'\n', &buffer[share.clone()]).map(|at| at + 1) };
    let Some(start) = start.filter(|&start| start < share.end) else { return Ok(0..0) };
    let mut tail = share.end - 1..share.end;
    loop {
        if let Some(at) = memchr::memchr(b'\n', &buffer[tail.clone()]) {
            return Ok(start..tail.start + at + 1);
        }
        if to >= size {
            return Ok(start..tail.end);
        }
        to += PIECE / 8;
        tail = read_to(buffer, to)?;
    }
}

/// Prints the results in the order of the tasks, each one as soon as everything before it is there.
struct Output<'a> {
    args: &'a GrepArgs,
    writer: &'a BufferWriter,
    targets: &'a [Target],
    state: Mutex<OutputState>,
    /// Signals that there is room for more results that came too early.
    room: Condvar,
    /// Nobody reads the output any more.
    closed: AtomicBool,
}

#[derive(Default)]
struct OutputState {
    /// The task whose result is printed next.
    next: usize,
    early: HashMap<usize, (Buffer, Option<Piece>)>,
    early_bytes: usize,
    /// Line breaks and matching lines in the pieces of the current file so far.
    newlines: u64,
    count: u64,
    any: bool,
}

impl Output<'_> {
    /// Takes the result of task number `order`: the output of a whole file in `buffer`, or a piece.
    fn put(&self, order: usize, tasks: &[Task], buffer: &mut Buffer, piece: Option<Piece>) {
        let lock = || self.state.lock().unwrap_or_else(PoisonError::into_inner);
        let bytes = |buffer: &Buffer, piece: &Option<Piece>| {
            buffer.len() + piece.as_ref().map_or(0, |piece| piece.bytes.len() + size_of_val(piece.lines.as_slice()))
        };
        let mut state = lock();
        if order != state.next {
            state.early_bytes += bytes(buffer, &piece);
            state.early.insert(order, (std::mem::replace(buffer, self.writer.buffer()), piece));
            // The thread with the next result never waits here: tasks start in order.
            while state.early_bytes > MAX_EARLY && !self.closed.load(Ordering::Relaxed) {
                state = self.room.wait(state).unwrap_or_else(PoisonError::into_inner);
            }
            return;
        }
        let was_full = state.early_bytes > MAX_EARLY;
        self.print(&mut state, &tasks[order], buffer, piece);
        for (next, task) in tasks.iter().enumerate().skip(order + 1) {
            let Some((mut buffer, piece)) = state.early.remove(&next) else { break };
            state.early_bytes -= bytes(&buffer, &piece);
            self.print(&mut state, task, &mut buffer, piece);
        }
        if was_full || self.closed.load(Ordering::Relaxed) {
            self.room.notify_all();
        }
    }

    fn print(&self, state: &mut OutputState, task: &Task, buffer: &mut Buffer, piece: Option<Piece>) {
        state.next += 1;
        if let Some(piece) = piece {
            self.format(state, &self.targets[task.target].path, &piece, buffer);
        }
        if !buffer.is_empty() {
            state.any = true;
            if self.writer.print(buffer).is_err() {
                self.closed.store(true, Ordering::Relaxed);
            }
            buffer.clear();
        }
    }

    /// Writes the output for a piece in the format of ripgrep's printer. The pieces of a file come in order.
    fn format(&self, state: &mut OutputState, path: &str, piece: &Piece, buffer: &mut Buffer) {
        // Writing to a memory buffer cannot fail.
        let mut start = 0;
        for &(line, end) in &piece.lines {
            let _ = write!(buffer, "{path}:");
            if self.args.has_line_numbers() {
                let _ = write!(buffer, "{}:", state.newlines + line);
            }
            let _ = buffer.write_all(&piece.bytes[start..end]);
            start = end;
        }
        if self.args.files_with_matches && state.count == 0 && piece.count > 0 {
            let _ = writeln!(buffer, "{path}");
        }
        state.newlines += piece.newlines;
        state.count += piece.count;
        if piece.is_last {
            if self.args.count && state.count > 0 {
                let _ = writeln!(buffer, "{path}:{}", state.count);
            }
            (state.newlines, state.count) = (0, 0);
        }
    }
}

/// Searches the files that the index picked, on all cores, and prints the results in path order.
fn search_targets(args: &GrepArgs, matcher: &RegexMatcher, writer: &BufferWriter, targets: &[Target]) -> bool {
    // `Output` formats the pieces by hand, for the plain output modes only.
    let plain = !(args.json || args.only_matching || args.column || args.count_matches || args.multiline)
        && args.max_count.is_none()
        && args.context() == (0, 0)
        && !io::stdout().is_terminal()
        && std::env::var_os("NG_NO_SPLIT").is_none();
    let mut tasks = Vec::with_capacity(targets.len());
    for (target, file) in targets.iter().enumerate() {
        if let Some(stamp) = file.text.as_deref().filter(|_| plain) {
            let pieces = stamp.size.div_ceil(PIECE);
            let file = Mutex::new(SplitFile::Closed);
            let split = Arc::new(Split { stamp: *stamp, pieces, file, matched: AtomicBool::new(false) });
            tasks.extend((0..pieces).map(|piece| Task { target, piece, split: Some(split.clone()) }));
        } else {
            tasks.push(Task { target, piece: 0, split: None });
        }
    }
    let output =
        Output { args, writer, targets, state: Mutex::default(), room: Condvar::new(), closed: AtomicBool::new(false) };
    let stdout = io::stdout().as_fd().try_clone_to_owned().and_then(|fd| File::from(fd).metadata());
    let stdout = stdout.ok().filter(Metadata::is_file).as_ref().map(identity);
    let next = AtomicUsize::new(0);
    // A thread costs more to start than a handful of small files costs to search.
    let threads = args.scope.threads().min(tasks.len() / 16 + 1);
    std::thread::scope(|scope| {
        let work = || {
            let mut worker = Worker::new(args, matcher, writer.buffer(), true);
            worker.output = stdout;
            let mut content = Vec::new();
            while !output.closed.load(Ordering::Relaxed) {
                // In path order, so that only the results of the tasks that run now can wait for an earlier one.
                let order = next.fetch_add(1, Ordering::Relaxed);
                let Some(task) = tasks.get(order) else { break };
                let path = &targets[task.target].path;
                let piece = worker.search_task(task, path, &mut content);
                output.put(order, &tasks, worker.printer.buffer(), piece);
            }
        };
        for _ in 1..threads {
            scope.spawn(work);
        }
        work();
    });
    trace("search");
    output.state.into_inner().unwrap_or_else(PoisonError::into_inner).any
}

/// `--files`: the paths a search would cover, sorted.
fn list_files(args: &GrepArgs, paths: &[PathBuf]) -> Result<bool> {
    let mut files: Vec<PathBuf> = if let Some(targets) = args.scope.indexed(paths, &LitQuery::All)? {
        targets.into_iter().map(|target| target.path.into()).collect()
    } else {
        let entries = args.scope.walker(paths)?.build().filter_map(|entry| entry.map_err(report).ok());
        entries.filter(is_searched).map(|entry| shown(entry.path(), paths).to_owned()).collect()
    };
    files.sort_unstable();
    let mut out = io::BufWriter::new(io::stdout().lock());
    for file in &files {
        if out.write_all(&[file.as_os_str().as_encoded_bytes(), b"\n"].concat()).is_err() {
            break; // stdout is closed
        }
    }
    Ok(!files.is_empty())
}

/// A condition that the folded content of every matching file meets, for the index to pick candidates.
fn prefilter(args: &GrepArgs, patterns: &[String]) -> LitQuery {
    // `-w` and the line terminator only restrict where a match can be, so the plain pattern is a safe superset.
    let query = |pattern: &String, ignore_case: bool| {
        let pattern = if args.fixed_strings { regex_syntax::escape(pattern) } else { pattern.clone() };
        let mut parser = regex_syntax::ParserBuilder::new();
        parser.utf8(false).multi_line(true).case_insensitive(ignore_case);
        // Three bytes: the index is made of trigrams.
        parser.build().parse(&pattern).map_or(LitQuery::All, |hir| litquery::from_hir(&hir, 3))
    };
    // Smart case decides on all patterns together. Neither case implies the other: `[a--A]` is empty without case.
    let cases: &[bool] = if args.smart_case { &[false, true] } else { &[args.ignore_case] };
    let mut queries: Vec<_> = cases.iter().flat_map(|&case| patterns.iter().map(move |p| query(p, case))).collect();
    queries.sort_unstable();
    queries.dedup();
    LitQuery::Or(queries)
}

/// The patterns and the paths. No path means the current directory.
fn split_patterns_and_paths(args: &GrepArgs) -> Result<(Vec<String>, Vec<PathBuf>)> {
    let mut rest = args.args.iter();
    let patterns = if args.files {
        Vec::new()
    } else if args.regexps.is_empty() {
        vec![rest.next().context("no pattern given")?.to_str().context("the pattern is not UTF-8")?.to_owned()]
    } else {
        args.regexps.clone()
    };
    Ok((patterns, rest.map(PathBuf::from).collect()))
}

fn build_matcher(args: &GrepArgs, patterns: &[String]) -> Result<RegexMatcher> {
    let mut builder = RegexMatcherBuilder::new();
    builder
        .case_insensitive(args.ignore_case)
        .case_smart(args.smart_case)
        .word(args.word_regexp)
        .fixed_strings(args.fixed_strings)
        .multi_line(true);
    if args.multiline {
        builder.dot_matches_new_line(args.multiline_dotall);
    } else {
        // Lets the searcher work line by line with no match spanning lines: ripgrep's fast path.
        builder.line_terminator(Some(b'\n'));
    }
    if !args.text {
        builder.ban_byte(Some(b'\0'));
    }
    builder.build_many(patterns).context("invalid pattern")
}

/// ripgrep stops at a NUL byte in a file that it came across, but searches a file that the user named to the end.
fn binary_detection(args: &GrepArgs, is_named: bool) -> BinaryDetection {
    if args.text {
        BinaryDetection::none()
    } else if is_named || args.scope.unrestricted >= 3 {
        BinaryDetection::convert(b'\0')
    } else {
        BinaryDetection::quit(b'\0')
    }
}

fn build_searcher(args: &GrepArgs, bom_sniffing: bool) -> Searcher {
    let (before, after) = args.context();
    SearcherBuilder::new()
        .line_number(args.has_line_numbers())
        .multi_line(args.multiline)
        .binary_detection(binary_detection(args, false))
        .bom_sniffing(bom_sniffing)
        .before_context(before)
        .after_context(after)
        .max_matches(args.max_count)
        .build()
}
