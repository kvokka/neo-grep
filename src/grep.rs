//! Exact search. It runs ripgrep's own library crates, so the results match ripgrep.

use std::collections::HashMap;
use std::ffi::OsString;
use std::fs::{File, Metadata};
use std::io::{IsTerminal, Write};
use std::os::fd::AsFd;
use std::os::unix::fs::MetadataExt;
use std::path::{Path, PathBuf};
use std::sync::OnceLock;
use std::sync::atomic::{AtomicBool, Ordering};

use anyhow::{Context, Result, bail};
use grep_printer::{JSON, Standard, StandardBuilder, Summary, SummaryBuilder, SummaryKind};
use grep_regex::{RegexMatcher, RegexMatcherBuilder};
use grep_searcher::{BinaryDetection, Searcher, SearcherBuilder, Sink, SinkMatch};
use ignore::{DirEntry, WalkState};
use termcolor::{Buffer, BufferWriter, ColorChoice};

use crate::litquery::{self, LitQuery};
use crate::scope::{Found as InScope, Scope, Target, par_map, trace};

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
                    .heading(std::io::stdout().is_terminal())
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
        path: &Path,
        shown: &Path,
        in_memory: bool,
    ) -> std::io::Result<bool> {
        // shortcut: a larger file is streamed, and a NUL byte in it can be reported where ripgrep does not see one;
        // search it through a memory map once a safe one exists.
        let in_memory = in_memory && (1..SPLIT_MAX).contains(&std::fs::metadata(path)?.len());
        let content = in_memory.then(|| std::fs::read(path)).transpose()?;
        macro_rules! search {
            ($printer:expr) => {{
                let mut sink = $printer.sink_with_path(matcher, shown);
                match content {
                    Some(content) => searcher.search_slice(matcher, &content, &mut sink),
                    None => searcher.search_path(matcher, path, &mut sink),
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

/// One thread's searcher and printer. After `search`, the buffer holds the output of that file only.
struct Worker<'a> {
    matcher: &'a RegexMatcher,
    searcher: Searcher,
    /// For the pieces of a file: a piece can start with the bytes of a byte order mark, which is then plain content.
    piece_searcher: Searcher,
    printer: Printer,
    /// ripgrep maps files into memory when all its arguments are files, and then looks for NUL bytes in fewer places.
    in_memory: bool,
}

impl<'a> Worker<'a> {
    fn new(args: &GrepArgs, matcher: &'a RegexMatcher, buffer: Buffer, with_path: bool) -> Self {
        Self {
            matcher,
            searcher: build_searcher(args, true),
            piece_searcher: build_searcher(args, false),
            printer: Printer::new(args, buffer, with_path),
            in_memory: false,
        }
    }

    /// Returns whether anything matched.
    fn search(&mut self, path: &Path, shown: &Path, may_be_gone: bool) -> bool {
        self.printer.buffer().clear();
        match self.printer.search(&mut self.searcher, self.matcher, path, shown, self.in_memory) {
            Ok(matched) => matched,
            Err(err) => {
                if !(may_be_gone && err.kind() == std::io::ErrorKind::NotFound) {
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
    // The regex compiles while the index picks the candidate files: both cost milliseconds.
    let (matcher, in_scope) = std::thread::scope(|scope| {
        let in_scope = scope.spawn(|| args.scope.find(paths, &prefilter(args, patterns)));
        (build_matcher(args, patterns), in_scope.join().expect("index thread panicked"))
    });
    let (matcher, in_scope) = (matcher?, in_scope?);
    // ripgrep prints no path when the only target is one file.
    let with_path = paths.len() != 1 || paths[0].is_dir();
    let terminal = std::io::stdout().is_terminal();
    let mut writer = BufferWriter::stdout(if terminal { ColorChoice::Auto } else { ColorChoice::Never });
    if !args.json && args.summary().is_none() {
        let between_files = if terminal { Some("") } else { (args.context() != (0, 0)).then_some("--") };
        writer.separator(between_files.map(|separator| separator.as_bytes().to_vec()));
    }
    trace("setup");
    let (found, searched) = match in_scope {
        Some(InScope { mut targets, any }) => {
            // The walk does the same: the output must not become input.
            let id = |meta: &Metadata| (meta.dev(), meta.ino());
            let stdout = std::io::stdout().as_fd().try_clone_to_owned().and_then(|fd| File::from(fd).metadata());
            if let Some(stdout) = stdout.ok().filter(Metadata::is_file) {
                targets.retain(|target| std::fs::metadata(&target.path).map_or(true, |meta| id(&meta) != id(&stdout)));
            }
            (search_targets(args, &matcher, &writer, &targets), any)
        }
        None => walk_and_search(args, paths, &matcher, &writer, with_path)?,
    };
    if paths.is_empty() && !searched {
        report("no file was searched, the filters or the ignore files exclude everything");
    }
    Ok(found)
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
const SPLIT_MIN: u64 = 1 << 20;
/// Above this a file is streamed instead of read whole.
const SPLIT_MAX: u64 = 256 << 20;
const PIECE: u64 = 256 << 10;

/// A unit of work: a whole file, or one piece of a split file.
struct Task {
    target: usize,
    piece: usize,
    pieces: usize,
}

/// A split file, read once by whichever thread gets to it first.
#[derive(Default)]
struct Shared {
    content: OnceLock<Option<Vec<u8>>>,
    /// The search must see this file whole: it has a NUL byte or a byte order mark, which the searcher
    /// handles for a file but not for a slice, or the search of a slice failed.
    whole: AtomicBool,
}

enum Found {
    /// The output for a whole file, from ripgrep's printer.
    Printed(Buffer),
    /// The matching lines of one piece. Line numbers count from the start of the piece.
    Piece { newlines: u64, lines: Vec<(u64, usize)>, bytes: Vec<u8> },
}

/// Collects the matching lines of a slice.
#[derive(Default)]
struct Collect {
    /// Line number and the end of the line in `bytes`.
    lines: Vec<(u64, usize)>,
    bytes: Vec<u8>,
}

impl Sink for Collect {
    type Error = std::io::Error;

    fn matched(&mut self, _: &Searcher, found: &SinkMatch<'_>) -> std::io::Result<bool> {
        self.bytes.extend_from_slice(found.bytes());
        if !self.bytes.ends_with(b"\n") {
            self.bytes.push(b'\n'); // the last line of a file may lack it; the printer adds it too
        }
        self.lines.push((found.line_number().unwrap_or(0), self.bytes.len()));
        Ok(true)
    }
}

/// Searches the files that the index picked, on all cores, and prints the results in path order.
fn search_targets(args: &GrepArgs, matcher: &RegexMatcher, writer: &BufferWriter, targets: &[Target]) -> bool {
    // Pieces are joined by hand in `join_pieces`, for the plain output modes only.
    let plain = !(args.json || args.only_matching || args.column || args.count_matches || args.multiline)
        && args.max_count.is_none()
        && args.context() == (0, 0)
        && !std::io::stdout().is_terminal()
        && std::env::var_os("NG_NO_SPLIT").is_none();
    let mut tasks = Vec::with_capacity(targets.len());
    let mut shared = HashMap::new();
    for (target, file) in targets.iter().enumerate() {
        let split = plain && (SPLIT_MIN..SPLIT_MAX).contains(&file.size);
        let pieces = if split { usize::try_from(file.size.div_ceil(PIECE)).unwrap_or(1) } else { 1 };
        if pieces > 1 {
            shared.insert(target, Shared::default());
        }
        tasks.extend((0..pieces).map(|piece| Task { target, piece, pieces }));
    }
    let weight = |task: &Task| targets[task.target].size / task.pieces as u64;
    let init = || Worker::new(args, matcher, writer.buffer(), true);
    let found = par_map(args.scope.threads(), &tasks, weight, init, |worker, task| {
        let path = Path::new(&targets[task.target].path);
        let Some(shared) = shared.get(&task.target) else {
            return worker.search(path, path, true).then(|| {
                let buffer = std::mem::replace(worker.printer.buffer(), writer.buffer());
                (task.target, Found::Printed(buffer))
            });
        };
        let content = shared.content.get_or_init(|| {
            let content = std::fs::read(path).ok()?;
            let boms: [&[u8]; 3] = [&[0xEF, 0xBB, 0xBF], &[0xFF, 0xFE], &[0xFE, 0xFF]];
            shared.whole.store(boms.iter().any(|bom| content.starts_with(bom)), Ordering::Relaxed);
            Some(content)
        });
        let content = content.as_deref()?; // unreadable: the whole-file pass below reports it
        // A piece owns the lines that start inside its share of the bytes.
        let edge = |piece: usize| match content.len() * piece / task.pieces {
            0 => 0,
            raw => memchr::memchr(b'\n', &content[raw - 1..]).map_or(content.len(), |at| raw + at),
        };
        let slice = &content[edge(task.piece)..edge(task.piece + 1)];
        if shared.whole.load(Ordering::Relaxed) || memchr::memchr(0, slice).is_some() {
            shared.whole.store(true, Ordering::Relaxed);
            return None;
        }
        let mut collect = Collect::default();
        if worker.piece_searcher.search_slice(matcher, slice, &mut collect).is_err() {
            shared.whole.store(true, Ordering::Relaxed);
            return None;
        }
        let newlines = memchr::memchr_iter(b'\n', slice).count() as u64;
        Some((task.target, Found::Piece { newlines, lines: collect.lines, bytes: collect.bytes }))
    });
    trace("search");

    // One buffer per file with output, in path order.
    let mut outputs: Vec<(usize, Buffer)> = Vec::new();
    let mut found = found.into_iter().peekable();
    while let Some((target, first)) = found.next() {
        let buffer = match first {
            Found::Printed(buffer) => buffer,
            piece @ Found::Piece { .. } => {
                let rest = std::iter::from_fn(|| found.next_if(|(next, _)| *next == target).map(|(_, piece)| piece));
                join_pieces(args, &targets[target].path, std::iter::once(piece).chain(rest), writer.buffer())
            }
        };
        outputs.push((target, buffer));
    }
    // A split file that must be seen whole (NUL byte, byte order mark, unreadable) goes through the printer.
    let mut worker = init();
    for (&target, shared) in &shared {
        if shared.whole.load(Ordering::Relaxed) || shared.content.get().is_none_or(Option::is_none) {
            outputs.retain(|(other, _)| *other != target); // drop pieces searched before the NUL byte was seen
            let path = Path::new(&targets[target].path);
            worker.search(path, path, true);
            outputs.push((target, std::mem::replace(worker.printer.buffer(), writer.buffer())));
        }
    }
    outputs.sort_unstable_by_key(|(target, _)| *target);
    outputs.retain(|(_, buffer)| !buffer.is_empty());
    for (_, buffer) in &outputs {
        if writer.print(buffer).is_err() {
            break; // stdout is closed
        }
    }
    trace("print");
    !outputs.is_empty()
}

/// Writes the output for one split file from its pieces, in the format of ripgrep's printer.
fn join_pieces(args: &GrepArgs, path: &str, pieces: impl Iterator<Item = Found>, mut buffer: Buffer) -> Buffer {
    let (mut base, mut count) = (0, 0);
    // Writing to a memory buffer cannot fail.
    for piece in pieces {
        let Found::Piece { newlines, lines, bytes } = piece else { continue };
        let mut start = 0;
        for (line, end) in lines {
            count += 1;
            if !(args.count || args.files_with_matches) {
                let _ = write!(buffer, "{path}:");
                if !args.no_line_number {
                    let _ = write!(buffer, "{}:", base + line);
                }
                let _ = buffer.write_all(&bytes[start..end]);
            }
            start = end;
        }
        base += newlines;
    }
    if args.count && count > 0 {
        let _ = writeln!(buffer, "{path}:{count}");
    } else if args.files_with_matches && count > 0 {
        let _ = writeln!(buffer, "{path}");
    }
    buffer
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
    let mut out = std::io::BufWriter::new(std::io::stdout().lock());
    for file in &files {
        if out.write_all(&[file.as_os_str().as_encoded_bytes(), b"\n"].concat()).is_err() {
            break; // stdout is closed
        }
    }
    Ok(!files.is_empty())
}

/// A condition that the folded content of every matching file meets, for the index to pick candidates.
fn prefilter(args: &GrepArgs, patterns: &[String]) -> LitQuery {
    // These search past a NUL byte, where the index did not look.
    if args.multiline || args.text {
        return LitQuery::All;
    }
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
        .line_number(!args.no_line_number)
        .multi_line(args.multiline)
        .binary_detection(binary_detection(args, false))
        .bom_sniffing(bom_sniffing)
        .before_context(before)
        .after_context(after)
        .max_matches(args.max_count)
        .build()
}
