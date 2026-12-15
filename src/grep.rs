//! Exact search without an index. It runs ripgrep's own library crates, so the results match ripgrep.

use std::collections::HashMap;
use std::io::{IsTerminal, Write};
use std::path::{Path, PathBuf};
use std::sync::OnceLock;
use std::sync::atomic::{AtomicBool, Ordering};

use anyhow::{Context, Result, bail};
use grep_printer::{JSON, Standard, StandardBuilder, Summary, SummaryBuilder, SummaryKind};
use grep_regex::{RegexMatcher, RegexMatcherBuilder};
use grep_searcher::{BinaryDetection, Searcher, SearcherBuilder, Sink, SinkMatch};
use ignore::WalkState;
use termcolor::{Buffer, BufferWriter, ColorChoice};

use crate::litquery::{self, LitQuery};
use crate::scope::{Scope, Target, par_map, trace};

/// Flags keep ripgrep's names and meaning.
#[derive(clap::Args)]
#[allow(clippy::struct_excessive_bools)] // one bool per ripgrep flag
pub struct GrepArgs {
    /// PATTERN, then paths. With -e, all of them are paths
    args: Vec<String>,
    /// A pattern to search for; may be given several times
    #[arg(short = 'e', long = "regexp")]
    regexps: Vec<String>,
    /// Treat patterns as literal strings
    #[arg(short = 'F', long)]
    fixed_strings: bool,
    /// Case-insensitive search
    #[arg(short = 'i', long)]
    ignore_case: bool,
    /// Case-insensitive unless the pattern has an uppercase letter
    #[arg(short = 'S', long)]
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
    #[arg(short = 'l', long)]
    files_with_matches: bool,
    /// Print the number of matching lines per file
    #[arg(short = 'c', long)]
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
    /// Print results as JSON Lines, in ripgrep's format
    #[arg(long)]
    json: bool,
    /// Limit the matching lines per file
    #[arg(short = 'm', long)]
    max_count: Option<u64>,
    /// Lines of context after a match
    #[arg(short = 'A', long, default_value_t = 0)]
    after_context: usize,
    /// Lines of context before a match
    #[arg(short = 'B', long, default_value_t = 0)]
    before_context: usize,
    /// Lines of context around a match
    #[arg(short = 'C', long)]
    context: Option<usize>,
    /// Search binary files as text
    #[arg(short = 'a', long)]
    text: bool,
    /// Print the number of matches per file
    #[arg(long)]
    count_matches: bool,
    /// Print the files that would be searched, and search nothing
    #[arg(long)]
    files: bool,
    #[command(flatten)]
    scope: Scope,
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
        } else if args.files_with_matches || args.count || args.count_matches {
            let kind = match (args.count_matches, args.count) {
                (true, _) => SummaryKind::CountMatches,
                (_, true) => SummaryKind::Count,
                _ => SummaryKind::PathWithMatch,
            };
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

    fn search(
        &mut self,
        searcher: &mut Searcher,
        matcher: &RegexMatcher,
        path: &Path,
        shown: &Path,
    ) -> std::io::Result<()> {
        match self {
            Self::Standard(p) => searcher.search_path(matcher, path, p.sink_with_path(matcher, shown)),
            Self::Summary(p) => searcher.search_path(matcher, path, p.sink_with_path(matcher, shown)),
            Self::Json(p) => searcher.search_path(matcher, path, p.sink_with_path(matcher, shown)),
        }
    }
}

/// One thread's searcher and printer. After `search`, the buffer holds the output of that file only.
struct Worker<'a> {
    matcher: &'a RegexMatcher,
    searcher: Searcher,
    printer: Printer,
}

impl<'a> Worker<'a> {
    fn new(args: &GrepArgs, matcher: &'a RegexMatcher, buffer: Buffer, with_path: bool) -> Self {
        Self { matcher, searcher: build_searcher(args), printer: Printer::new(args, buffer, with_path) }
    }

    fn search(&mut self, path: &Path, shown: &Path, may_be_gone: bool) -> &mut Buffer {
        self.printer.buffer().clear();
        if let Err(err) = self.printer.search(&mut self.searcher, self.matcher, path, shown)
            && !(may_be_gone && err.kind() == std::io::ErrorKind::NotFound)
        {
            eprintln!("ng: {}: {err}", shown.display());
        }
        self.printer.buffer()
    }
}

/// Returns whether anything matched.
pub fn run(args: &GrepArgs) -> Result<bool> {
    trace("start");
    let (patterns, paths) = split_patterns_and_paths(args)?;
    if let Some(missing) = paths.iter().find(|p| !p.exists()) {
        bail!("path does not exist: {}", missing.display());
    }
    if args.files {
        return list_files(args, &paths);
    }
    // The regex compiles while the index picks the candidate files: both cost milliseconds.
    let (matcher, targets) = std::thread::scope(|scope| {
        // `--text` searches past NUL bytes, where the index did not look.
        let targets =
            scope.spawn(|| if args.text { Ok(None) } else { args.scope.indexed(&paths, &prefilter(args, &patterns)) });
        (build_matcher(args, &patterns), targets.join().expect("index thread panicked"))
    });
    let (matcher, targets) = (matcher?, targets?);
    // ripgrep prints no path when the only target is one file.
    let with_path = !(paths.len() == 1 && paths[0].is_file());
    let color = if std::io::stdout().is_terminal() { ColorChoice::Auto } else { ColorChoice::Never };
    let mut writer = BufferWriter::stdout(color);
    if args.context.unwrap_or(args.before_context.max(args.after_context)) > 0 {
        writer.separator(Some(b"--".to_vec()));
    }
    trace("setup");
    if let Some(targets) = targets {
        return Ok(search_targets(args, &matcher, &writer, &targets));
    }

    let found = AtomicBool::new(false);
    args.scope.walker(&paths)?.build_parallel().run(|| {
        let mut worker = Worker::new(args, &matcher, writer.buffer(), with_path);
        let (writer, found) = (&writer, &found);
        Box::new(move |entry| {
            let entry = match entry {
                Ok(entry) => entry,
                Err(err) => {
                    eprintln!("ng: {err}");
                    return WalkState::Continue;
                }
            };
            if !entry.file_type().is_some_and(|t| t.is_file()) {
                return WalkState::Continue;
            }
            let path = entry.path();
            let buffer = worker.search(path, path.strip_prefix("./").unwrap_or(path), false);
            if !buffer.is_empty() {
                found.store(true, Ordering::Relaxed);
                if writer.print(buffer).is_err() {
                    return WalkState::Quit; // stdout is closed
                }
            }
            WalkState::Continue
        })
    });
    trace("walk and search");
    Ok(found.load(Ordering::Relaxed))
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
    /// handles for a file but not for a slice.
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
        && args.context.unwrap_or(args.before_context.max(args.after_context)) == 0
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
            let buffer = worker.search(path, path, true);
            return (!buffer.is_empty())
                .then(|| (task.target, Found::Printed(std::mem::replace(buffer, writer.buffer()))));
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
        worker.searcher.search_slice(matcher, slice, &mut collect).ok()?;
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
            let buffer = worker.search(path, path, true);
            outputs.push((target, std::mem::replace(buffer, writer.buffer())));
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
    let mut files: Vec<String> = if let Some(targets) = args.scope.indexed(paths, &LitQuery::All)? {
        targets.into_iter().map(|target| target.path).collect()
    } else {
        let entries = args.scope.walker(paths)?.build().filter_map(Result::ok);
        let files = entries.filter(|entry| entry.file_type().is_some_and(|t| t.is_file()));
        files.map(|entry| entry.path().strip_prefix("./").unwrap_or(entry.path()).display().to_string()).collect()
    };
    files.sort_unstable();
    let mut out = std::io::BufWriter::new(std::io::stdout().lock());
    for file in &files {
        if writeln!(out, "{file}").is_err() {
            break; // stdout is closed
        }
    }
    Ok(!files.is_empty())
}

/// A condition that the folded content of every matching file meets, for the index to pick candidates.
fn prefilter(args: &GrepArgs, patterns: &[String]) -> LitQuery {
    let mut parser = regex_syntax::ParserBuilder::new();
    // Smart case may or may not ignore case; the case-insensitive condition is the weaker one and holds for both.
    // `-w` and the line terminator only restrict where a match can be, so the plain pattern is a safe superset.
    parser
        .utf8(false)
        .multi_line(true)
        .dot_matches_new_line(args.multiline_dotall)
        .case_insensitive(args.ignore_case || args.smart_case);
    let queries = patterns.iter().map(|pattern| {
        let pattern = if args.fixed_strings { regex_syntax::escape(pattern) } else { pattern.clone() };
        // Three bytes: the index is made of trigrams.
        parser.build().parse(&pattern).map_or(LitQuery::All, |hir| litquery::from_hir(&hir, 3))
    });
    LitQuery::Or(queries.collect())
}

fn split_patterns_and_paths(args: &GrepArgs) -> Result<(Vec<String>, Vec<PathBuf>)> {
    let mut rest = args.args.iter();
    let patterns = if args.files {
        Vec::new()
    } else if args.regexps.is_empty() {
        vec![rest.next().context("no pattern given")?.clone()]
    } else {
        args.regexps.clone()
    };
    let mut paths: Vec<PathBuf> = rest.map(PathBuf::from).collect();
    if paths.is_empty() {
        paths.push(PathBuf::from("./"));
    }
    Ok((patterns, paths))
}

fn build_matcher(args: &GrepArgs, patterns: &[String]) -> Result<RegexMatcher> {
    let mut builder = RegexMatcherBuilder::new();
    builder
        .case_insensitive(args.ignore_case)
        .case_smart(args.smart_case && !args.ignore_case)
        .word(args.word_regexp)
        .fixed_strings(args.fixed_strings)
        .multi_line(true);
    if args.multiline {
        builder.dot_matches_new_line(args.multiline_dotall);
    } else {
        // Lets the searcher work line by line with no match spanning lines: ripgrep's fast path.
        builder.line_terminator(Some(b'\n'));
    }
    builder.build_many(patterns).context("invalid pattern")
}

fn build_searcher(args: &GrepArgs) -> Searcher {
    let binary = if args.text || args.scope.unrestricted >= 3 {
        BinaryDetection::none()
    } else {
        BinaryDetection::quit(b'\x00')
    };
    SearcherBuilder::new()
        .line_number(!args.no_line_number)
        .multi_line(args.multiline)
        .binary_detection(binary)
        .before_context(args.context.unwrap_or(args.before_context))
        .after_context(args.context.unwrap_or(args.after_context))
        .max_matches(args.max_count)
        .build()
}
