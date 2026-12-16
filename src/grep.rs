//! Exact search. It runs ripgrep's own library crates, so the results match ripgrep.

use std::cmp::Reverse;
use std::collections::HashMap;
use std::ffi::OsString;
use std::fs::{File, Metadata};
use std::io::{self, IsTerminal, Read, Seek, SeekFrom, Write};
use std::ops::Range;
use std::os::fd::AsFd;
use std::os::unix::fs::{FileExt, MetadataExt};
use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::{Arc, Condvar, Mutex, MutexGuard, PoisonError};
use std::time::{Duration, Instant, SystemTime};

use anyhow::{Context, Result, bail};
use grep_matcher::{LineTerminator, Matcher};
use grep_printer::{
    ColorSpecs, JSON, JSONBuilder, PathPrinterBuilder, Standard, StandardBuilder, Summary, SummaryBuilder, SummaryKind,
    UserColorSpec, default_color_specs,
};
use grep_regex::{RegexMatcher, RegexMatcherBuilder};
use grep_searcher::{BinaryDetection, Searcher, SearcherBuilder, Sink, SinkContext, SinkFinish, SinkMatch};
use ignore::{DirEntry, WalkBuilder, WalkState};
use regex_syntax::ast::{self, Ast, GroupKind};
use regex_syntax::hir::Look;
use termcolor::{Buffer, BufferWriter, BufferedStandardStream, ColorChoice};

use crate::index::Stamp;
use crate::litquery::{self, LitQuery};
use crate::scope::{BigFile, Found as InScope, Scope, Target, trace};

/// Flags keep ripgrep's names and meaning.
#[derive(clap::Args)]
#[allow(clippy::struct_excessive_bools)] // one bool per ripgrep flag
pub struct GrepArgs {
    /// PATTERN, then paths. With -e, all of them are paths
    args: Vec<OsString>,
    /// A pattern to search for; may be given several times
    #[arg(short = 'e', long = "regexp", allow_hyphen_values = true)]
    regexps: Vec<String>,
    /// Treat patterns as literal strings
    #[arg(short = 'F', long)]
    fixed_strings: bool,
    /// Case-insensitive search
    #[arg(short = 'i', long, overrides_with_all = ["smart_case", "case_sensitive"])]
    ignore_case: bool,
    /// Case-insensitive unless the pattern has an uppercase letter
    #[arg(short = 'S', long, overrides_with_all = ["ignore_case", "case_sensitive"])]
    smart_case: bool,
    /// Case-sensitive search (the default)
    #[arg(short = 's', long)]
    #[expect(dead_code, reason = "only undoes -i and -S")]
    case_sensitive: bool,
    /// Match only at word boundaries
    #[arg(short = 'w', long)]
    word_regexp: bool,
    /// Match only whole lines
    #[arg(short = 'x', long, overrides_with = "word_regexp")]
    line_regexp: bool,
    /// Print the lines that do not match
    #[arg(short = 'v', long)]
    invert_match: bool,
    /// Treat `\r\n` as a line break: `$` matches before it
    #[arg(long)]
    crlf: bool,
    /// Let a match span several lines
    #[arg(short = 'U', long)]
    multiline: bool,
    /// With -U, let `.` match a line break
    #[arg(long)]
    multiline_dotall: bool,
    /// Print only the paths that have a match
    #[arg(short = 'l', long, overrides_with_all = ["count", "json", "count_matches", "files"])]
    files_with_matches: bool,
    /// Print only the paths that have no match
    #[arg(long, overrides_with_all = ["files_with_matches", "count", "json", "count_matches", "files"])]
    files_without_match: bool,
    /// Print the number of matching lines per file, with -o the number of matches
    #[arg(short = 'c', long, overrides_with_all = ["files_with_matches", "json", "count_matches", "files"])]
    count: bool,
    /// Print only the found parts
    #[arg(short = 'o', long)]
    only_matching: bool,
    /// Print line numbers (the default)
    #[arg(short = 'n', long)]
    #[expect(dead_code, reason = "only undoes -N")]
    line_number: bool,
    /// Do not print line numbers
    #[arg(short = 'N', long, overrides_with = "line_number")]
    no_line_number: bool,
    /// Print the column of the first match
    #[arg(long)]
    column: bool,
    /// Print the byte offset of each line, with -o of each match
    #[arg(short = 'b', long)]
    byte_offset: bool,
    /// Print the path with each match (the default, except for one file as the only argument)
    #[arg(short = 'H', long)]
    with_filename: bool,
    /// Do not print the path with each match
    #[arg(short = 'I', long, overrides_with = "with_filename")]
    no_filename: bool,
    /// Print the path once, above the matches of its file (the default on a terminal)
    #[arg(long)]
    heading: bool,
    /// Print the path on each line
    #[arg(long, overrides_with = "heading")]
    no_heading: bool,
    /// Print a line for each match, with its line and column number
    #[arg(long)]
    vimgrep: bool,
    /// Print a NUL byte after each path
    #[arg(short = '0', long)]
    null: bool,
    /// Print a note instead of a matching line with more bytes than this; 0 is no limit
    #[arg(short = 'M', long, value_name = "NUM")]
    max_columns: Option<u64>,
    /// With -M, print the start of a long line
    #[arg(long)]
    max_columns_preview: bool,
    /// Remove the white space at the start of each line
    #[arg(long)]
    trim: bool,
    /// Print this text in place of each match; `$1` and `$name` stand for groups
    #[arg(short = 'r', long, value_name = "TEXT", allow_hyphen_values = true)]
    replace: Option<String>,
    /// When to use color
    #[arg(long, value_enum, value_name = "WHEN", default_value_t = When::Auto)]
    color: When,
    /// Change a color, as in `match:fg:blue`; may be given several times
    #[arg(long, value_name = "SPEC")]
    colors: Vec<UserColorSpec>,
    /// Print nothing; the exit code tells whether there is a match
    #[arg(short = 'q', long)]
    quiet: bool,
    /// Do not print an error for a file that cannot be read
    #[arg(long)]
    no_messages: bool,
    /// Has no effect: the output of each file is printed at once
    #[arg(long)]
    #[expect(dead_code, reason = "accepted for ripgrep's users")]
    line_buffered: bool,
    /// Sort the results by path, one directory level after the other, or by a time of the file
    #[arg(long, value_enum, value_name = "KEY", overrides_with = "sortr")]
    sort: Option<SortKey>,
    /// --sort, in descending order
    #[arg(long, value_enum, value_name = "KEY")]
    sortr: Option<SortKey>,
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
    /// Print the lines that do not match too
    #[arg(long, alias = "passthrough", overrides_with_all = ["after_context", "before_context", "context"])]
    passthru: bool,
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

#[derive(Clone, Copy, PartialEq, clap::ValueEnum)]
enum When {
    Never,
    Auto,
    Always,
    Ansi,
}

#[derive(Clone, Copy, PartialEq, clap::ValueEnum)]
enum SortKey {
    Path,
    Modified,
    Accessed,
    Created,
    None,
}

impl GrepArgs {
    fn context(&self) -> (usize, usize) {
        let side = |side: Option<usize>| side.or(self.context).unwrap_or(0);
        (side(self.before_context), side(self.after_context))
    }

    /// The kind of summary to print, or `None` to print matches.
    fn summary(&self) -> Option<SummaryKind> {
        let kind = if self.files_with_matches {
            Some(SummaryKind::PathWithMatch)
        } else if self.files_without_match {
            Some(SummaryKind::PathWithoutMatch)
        } else if self.count_matches && !self.invert_match || self.count && self.only_matching {
            Some(SummaryKind::CountMatches)
        } else {
            (self.count || self.count_matches).then_some(SummaryKind::Count)
        };
        match kind {
            Some(SummaryKind::PathWithoutMatch) if self.quiet => Some(SummaryKind::QuietWithoutMatch),
            _ if self.quiet => Some(SummaryKind::QuietWithMatch),
            kind => kind,
        }
    }

    /// Counting line breaks costs time, and a summary does not show them.
    fn has_line_numbers(&self) -> bool {
        !self.no_line_number && self.summary().is_none()
    }

    fn has_heading(&self) -> bool {
        !self.vimgrep && !self.no_heading && (self.heading || io::stdout().is_terminal())
    }

    fn line_limit(&self) -> Option<u64> {
        self.max_columns.filter(|&limit| limit > 0)
    }

    fn color_choice(&self) -> ColorChoice {
        match self.color {
            When::Never => ColorChoice::Never,
            When::Auto if !io::stdout().is_terminal() => ColorChoice::Never,
            When::Auto => ColorChoice::Auto,
            When::Always => ColorChoice::Always,
            When::Ansi => ColorChoice::AlwaysAnsi,
        }
    }

    fn color_specs(&self) -> ColorSpecs {
        ColorSpecs::new(&[default_color_specs(), self.colors.clone()].concat())
    }

    /// Whether `--sort` or `--sortr` decides the order.
    fn is_sorted(&self) -> bool {
        self.sort.or(self.sortr).is_some_and(|key| key != SortKey::None)
    }

    /// Puts `files` into the order of `--sort modified` and the like. Files with the same time stay as they are.
    /// Returns whether a time decides the order.
    fn sort_by_time<T>(&self, files: &mut [T], path: impl Fn(&T) -> &Path) -> bool {
        let read: fn(&Metadata) -> io::Result<SystemTime> = match self.sort.or(self.sortr) {
            Some(SortKey::Modified) => Metadata::modified,
            Some(SortKey::Accessed) => Metadata::accessed,
            Some(SortKey::Created) => Metadata::created,
            _ => return false,
        };
        let key = |file: &T| {
            let time = path(file).metadata().and_then(|meta| read(&meta)).ok();
            (time.is_none(), time) // what has no time comes last
        };
        if self.sortr.is_some() {
            files.sort_by_cached_key(|file| Reverse(key(file)));
        } else {
            files.sort_by_cached_key(key);
        }
        true
    }

    /// Whether one match in a file is enough.
    fn stops_at_match(&self) -> bool {
        self.files_with_matches || self.quiet
    }

    /// Whether `Output::print_piece` can format the results. It does so by hand, for the plain output modes only.
    fn is_plain(&self) -> bool {
        !(self.json || self.column || self.vimgrep || self.byte_offset)
            && !(self.files_without_match || self.multiline || self.crlf)
            && !((self.only_matching || self.count_matches) && self.invert_match)
            && !(self.only_matching && self.line_limit().is_some())
            && !(self.trim || self.passthru || self.max_columns_preview || self.has_heading())
            && self.replace.is_none()
            && self.max_count.is_none()
            && self.context() == (0, 0)
            && self.color_choice() == ColorChoice::Never
    }
}

/// Whether something went wrong. The search goes on, and the exit code is 2 at the end.
static FAILED: AtomicBool = AtomicBool::new(false);
/// `--no-messages`
static SILENT: AtomicBool = AtomicBool::new(false);

fn report(err: impl std::fmt::Display) {
    if !SILENT.load(Ordering::Relaxed) {
        eprintln!("ng: {err}");
    }
    FAILED.store(true, Ordering::Relaxed);
}

/// What is known of the patterns.
struct Pattern {
    matcher: RegexMatcher,
    query: LitQuery,
    /// See `sees_file_ends`.
    sees_ends: bool,
    /// See `Worker::is_bounded`.
    is_bounded: bool,
}

enum Printer {
    Standard(Standard<Buffer>),
    Summary(Summary<Buffer>),
    Json(JSON<Buffer>),
}

impl Printer {
    fn new(args: &GrepArgs, buffer: Buffer, with_path: bool) -> Self {
        let path_terminator = args.null.then_some(0);
        if let Some(kind) = args.summary() {
            let mut builder = SummaryBuilder::new();
            builder.kind(kind).path(with_path).path_terminator(path_terminator).color_specs(args.color_specs());
            Self::Summary(builder.build(buffer))
        } else if args.json {
            Self::Json(JSONBuilder::new().replacement(args.replace.clone().map(Into::into)).build(buffer))
        } else {
            Self::Standard(
                StandardBuilder::new()
                    .heading(args.has_heading())
                    .path(with_path)
                    .path_terminator(path_terminator)
                    .column(args.column || args.vimgrep)
                    .byte_offset(args.byte_offset)
                    .only_matching(args.only_matching)
                    .per_match(args.vimgrep)
                    .per_match_one_line(true)
                    .max_columns(args.line_limit())
                    .max_columns_preview(args.max_columns_preview)
                    .trim_ascii(args.trim)
                    .replacement(args.replace.clone().map(Into::into))
                    .color_specs(args.color_specs())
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

    /// Returns whether anything matched, and whether a NUL byte was found.
    fn search(
        &mut self,
        args: &GrepArgs,
        searcher: &mut Searcher,
        matcher: &RegexMatcher,
        mut file: &File,
        shown: &Path,
        stream_min: u64,
    ) -> io::Result<(bool, bool)> {
        let size = if stream_min > 0 { file.metadata()?.len() } else { 0 };
        let is_multi_line = searcher.multi_line_with_matcher(matcher);
        let mut mapped = None;
        // shortcut: these take as much memory as the file is long, map it once there is a safe way. The JSON of a file with
        // a NUL byte has numbers that only the searcher can give to the printer.
        let is_whole = |json: bool| Ok::<_, io::Error>(size < stream_min || is_multi_line || json && has_nul(file)?);
        let content = if size > 0 && is_whole(matches!(self, Self::Json(_)))? {
            let mut content = Vec::new();
            file.read_to_end(&mut content)?;
            Some(content)
        } else if is_multi_line && searcher.binary_detection().quit_byte().is_some() {
            // The searcher reads all of a file, a git pack of gigabytes too, before it looks at the start of it and quits.
            binary_start(file)?
        } else {
            if size > 0 && searcher.binary_detection().convert_byte().is_some() {
                let mut start = vec![0; FIRST_BUFFER];
                let len = file.read_at(&mut start, 0)?;
                if !has_mark(&start) {
                    let nul = memchr::memchr(0, &start[..len]).map(|at| at as u64);
                    let mut shown = build_searcher(args, true);
                    shown.set_binary_detection(searcher.binary_detection().clone());
                    trace("search as mapped");
                    mapped = Some(Mapped { searcher: shown, nul });
                    searcher.set_binary_detection(BinaryDetection::none());
                }
            }
            None
        };
        self.search_content(searcher, matcher, file, content, mapped, shown)
    }

    /// `search` in `content` instead of `file` if there is any.
    fn search_content(
        &mut self,
        searcher: &mut Searcher,
        matcher: &RegexMatcher,
        file: &File,
        content: Option<Vec<u8>>,
        mapped: Option<Mapped>,
        shown: &Path,
    ) -> io::Result<(bool, bool)> {
        macro_rules! search {
            ($printer:expr) => {{
                let mut sink = $printer.sink_with_path(matcher, shown);
                match (content, mapped) {
                    (Some(content), _) => searcher.search_slice(matcher, &content, &mut sink),
                    (None, None) => searcher.search_file(matcher, file, &mut sink),
                    (None, mapped) => {
                        let mut sink = MappedSink { sink: &mut sink, mapped };
                        searcher.search_file(matcher, file, &mut sink)
                    }
                }?;
                (sink.has_match(), sink.binary_byte_offset().is_some())
            }};
        }
        Ok(match self {
            Self::Standard(p) => search!(p),
            Self::Summary(p) => search!(p),
            Self::Json(p) => search!(p),
        })
    }
}

/// What makes the search of a stream print what ripgrep prints of the same file in memory.
struct Mapped {
    /// What the printer sees: one that looks for NUL bytes. The one that searches does not, or it would take them for line
    /// breaks.
    searcher: Searcher,
    /// The first NUL byte that ripgrep finds: at the start of the file, else in a line that it prints.
    nul: Option<u64>,
}

struct MappedSink<S> {
    sink: S,
    mapped: Option<Mapped>,
}

impl<S: Sink> MappedSink<S> {
    /// Looks for a NUL byte in a line that will be printed.
    fn look(&mut self, line: &[u8], offset: u64) -> Result<(), S::Error> {
        if let Some(Mapped { searcher, nul: nul @ None }) = &mut self.mapped
            && let Some(at) = memchr::memchr(0, line)
        {
            let at = *nul.insert(offset + at as u64);
            self.sink.binary_data(searcher, at)?;
        }
        Ok(())
    }
}

impl<S: Sink> Sink for MappedSink<S> {
    type Error = S::Error;

    fn begin(&mut self, searcher: &Searcher) -> Result<bool, S::Error> {
        let Some(Mapped { searcher, nul }) = &self.mapped else { return self.sink.begin(searcher) };
        Ok(self.sink.begin(searcher)? && nul.map_or(Ok(true), |at| self.sink.binary_data(searcher, at))?)
    }

    fn matched(&mut self, searcher: &Searcher, found: &SinkMatch<'_>) -> Result<bool, S::Error> {
        self.look(found.bytes(), found.absolute_byte_offset())?;
        self.sink.matched(self.mapped.as_ref().map_or(searcher, |mapped| &mapped.searcher), found)
    }

    fn context(&mut self, searcher: &Searcher, context: &SinkContext<'_>) -> Result<bool, S::Error> {
        self.look(context.bytes(), context.absolute_byte_offset())?;
        self.sink.context(self.mapped.as_ref().map_or(searcher, |mapped| &mapped.searcher), context)
    }

    fn context_break(&mut self, searcher: &Searcher) -> Result<bool, S::Error> {
        self.sink.context_break(searcher)
    }

    fn binary_data(&mut self, searcher: &Searcher, offset: u64) -> Result<bool, S::Error> {
        self.sink.binary_data(searcher, offset)
    }

    fn finish(&mut self, searcher: &Searcher, finish: &SinkFinish) -> Result<(), S::Error> {
        self.sink.finish(self.mapped.as_ref().map_or(searcher, |mapped| &mapped.searcher), finish)
    }
}

/// The first bytes of `file` if there is a NUL byte in them that is not UTF-16. They are fewer than the 64 KiB in which a
/// search over several lines looks for one, so it ends there as it would in the whole file.
fn binary_start(file: &File) -> io::Result<Option<Vec<u8>>> {
    let mut start = vec![0; 8 << 10];
    let len = file.read_at(&mut start, 0)?;
    start.truncate(len);
    let is_utf16 = start.starts_with(&[0xFF, 0xFE]) || start.starts_with(&[0xFE, 0xFF]);
    Ok((!is_utf16 && start.contains(&0)).then_some(start))
}

/// Whether `text` starts with a byte order mark.
fn has_mark(text: &[u8]) -> bool {
    [&b"\xEF\xBB\xBF"[..], b"\xFF\xFE", b"\xFE\xFF"].iter().any(|mark| text.starts_with(mark))
}

/// Twice as fast as `memchr_iter().count()`, which takes a fifth of the time of a search for a literal.
fn count_newlines(text: &[u8]) -> u64 {
    // The parts are so short that a byte can count in them.
    let count = |part: &[u8]| u64::from(part.iter().map(|&b| u8::from(b == b'\n')).sum::<u8>());
    let (parts, rest) = text.as_chunks::<240>();
    parts.iter().map(|part| count(part)).sum::<u64>() + count(rest)
}

/// Whether there is a NUL byte in `file`. Leaves the position at the start.
fn has_nul(mut file: &File) -> io::Result<bool> {
    let mut buffer = vec![0; 64 << 10];
    loop {
        let len = file.read(&mut buffer)?;
        let found = memchr::memchr(0, &buffer[..len]).is_some();
        if found || len == 0 {
            file.rewind()?;
            return Ok(found);
        }
    }
}

/// One thread's searcher and printer. `search` adds the output of a file to the buffer.
struct Worker<'a> {
    args: &'a GrepArgs,
    /// A regex has one pool of caches for its threads, and the first of them writes to it on every search. What shares a
    /// cache line with that is slow for all of them, so each thread has a pool of its own.
    matcher: RegexMatcher,
    /// Every match has one of these, see `LitQuery::needles`.
    needles: Option<&'a [&'a [u8]]>,
    /// Whether a line that is longer than a piece can be searched in parts: no match goes beyond what is read with a piece.
    is_bounded: bool,
    /// Whether anything matched, in any thread.
    found: &'a AtomicBool,
    searcher: Searcher,
    /// For whole files. A piece is searched without: there it would cost as much as the search of a literal.
    detection: BinaryDetection,
    /// The lines of a piece. Keeps its size: to clear it again for every piece costs as much as a read.
    content: Vec<u8>,
    /// While there is a long line in `content`.
    long: Option<LongLine>,
    writer: &'a FileWriter,
    printer: Printer,
    /// Whether the output of the last file is only the line about a match in binary data.
    is_message: bool,
    /// ripgrep maps files into memory when all its arguments are files, and then looks for NUL bytes in fewer places. A
    /// file below this size is read whole for that, and no file with 0.
    stream_min: u64,
    /// Device and inode of the file that the output goes to, which must not become input. The walk sees to it itself.
    output: Option<(u64, u64)>,
}

impl<'a> Worker<'a> {
    fn new(args: &'a GrepArgs, matcher: &RegexMatcher, writer: &'a FileWriter, found: &'a AtomicBool) -> Self {
        let matcher = matcher.clone();
        // The lazy DFA uses its literal prefilter only in states that it first met as a start state. For `^literal` the one
        // it is in most of the time, inside of a line, is met as that here, and else in few trees.
        let _ = matcher.shortest_match_at(&[b'x'; 1 << 10], 1);
        Self {
            args,
            matcher,
            needles: None,
            is_bounded: false,
            found,
            searcher: build_searcher(args, true),
            detection: binary_detection(args, false),
            content: Vec::new(),
            long: None,
            writer,
            printer: Printer::new(args, writer.buffer(), writer.with_path),
            is_message: false,
            stream_min: 0,
            output: None,
        }
    }

    /// Leaves the output for whole files in the printer, or returns what is in a piece, whose text is in `content`.
    /// `is_awaited`: whether another thread waits until this result is printed.
    fn search_task(&mut self, task: &Task, targets: &[Target], is_awaited: impl Fn() -> bool) -> Option<Piece> {
        self.printer.buffer().clear();
        let targets = &targets[task.targets.clone()];
        let path = &targets[0].path;
        let whole = |worker: &mut Self| {
            for path in targets.iter().map(|target| Path::new(&target.path)) {
                worker.search(path, path, worker.stream_min == 0);
                if worker.is_done() {
                    break;
                }
            }
            None
        };
        let Some(split) = &task.split else { return whole(self) };
        let Some((file, nul)) = split.file(path, self.output) else {
            return if task.piece == 0 { whole(self) } else { None };
        };
        if !split.is_text {
            if !split.matched.load(Ordering::Relaxed) {
                let pieces = task.piece * SCANNED..split.stamp.size.div_ceil(PIECE).min((task.piece + 1) * SCANNED);
                for piece in pieces {
                    match self.search_past_nul(&file, split, piece, Path::new(path)) {
                        Ok(true) => {}
                        Ok(false) => return whole(self),
                        Err(err) => {
                            report(format_args!("{path}: {err}"));
                            break;
                        }
                    }
                }
            }
            return None;
        }
        let mut piece = Piece { is_last: task.piece + 1 == split.pieces, ..Piece::default() };
        if split.matched.load(Ordering::Relaxed) {
            return Some(piece);
        }
        // ripgrep prints one line for any match in a file with a NUL byte at its start.
        let nul = nul.filter(|_| self.args.summary().is_none());
        let stops_at_match = self.args.stops_at_match() || nul.is_some();
        let search = || {
            let (lines, skipped, offset) = if self.is_bounded {
                let share = read_share(&file, split.stamp.size, task.piece, &mut self.content)?;
                piece.long = self.search_long(&share, split, &file)?;
                if stops_at_match && piece.long.as_ref().is_some_and(|parts| parts.matched()) {
                    (piece.count, piece.nul, piece.long) = (1, nul, None);
                    return Ok(());
                }
                (share.lines, 0, share.offset)
            } else {
                let Lines { range, skipped, long } = read_piece(
                    &file,
                    split.stamp.size,
                    task.piece,
                    *b"\n\n",
                    self.needles,
                    &mut self.content,
                    is_awaited,
                )?;
                self.long = long;
                (range, skipped, (task.piece * PIECE).saturating_sub(1))
            };
            let mut sink = Collect {
                piece: &mut piece,
                args: self.args,
                matcher: &self.matcher,
                summary: self.args.summary(),
                start: lines.start,
                offset,
                is_named: split.is_named,
                nul,
            };
            let text = &self.content[lines.clone()];
            // In a piece the bytes of a byte order mark are plain content. A second searcher for all pieces would take
            // 72 KB per thread.
            if has_mark(text) {
                let mut searcher = build_searcher(self.args, false);
                searcher.set_binary_detection(BinaryDetection::none());
                searcher.search_slice(&self.matcher, text, &mut sink)?;
            } else {
                self.searcher.set_binary_detection(BinaryDetection::none());
                self.searcher.search_slice(&self.matcher, text, &mut sink)?;
            }
            if self.args.has_line_numbers() {
                let (before, from) = if piece.count > 0 { piece.last } else { (0, lines.start) };
                piece.newlines = before + count_newlines(&self.content[from..lines.end]) + skipped;
            }
            Ok::<_, io::Error>(())
        };
        if let Err(err) = search() {
            report(format_args!("{path}: {err}"));
        }
        if piece.text_len() as u64 > PIECE {
            LongLines::lock().max = usize::MAX;
        }
        if piece.count > 0 || piece.long.as_ref().is_some_and(|parts| parts.matched()) {
            self.found.store(true, Ordering::Relaxed);
            split.matched.store(stops_at_match, Ordering::Relaxed);
        }
        Some(piece)
    }

    /// Searches the parts of long lines that are in `content`.
    fn search_long(&self, share: &Share, split: &Split, file: &Arc<File>) -> io::Result<Option<Box<LongParts>>> {
        if share.head.is_none() && share.tail.is_none() {
            return Ok(None);
        }
        let part = |part: &Option<_>| part.clone().map(|part| self.search_part(share, part, split)).transpose();
        Ok(Some(Box::new(LongParts { head: part(&share.head)?, tail: part(&share.tail)?, file: file.clone() })))
    }

    /// Searches a part of a long line that is in `content`.
    fn search_part(&self, share: &Share, part: Range<usize>, split: &Split) -> io::Result<Part> {
        let at = |at: usize| share.offset + at as u64;
        let end = Some(at(part.end)).filter(|&end| self.content[part.end - 1] == b'\n' || end == split.stamp.size);
        // The bytes around the part tell `\b` and the like what is there. What they look at must have been read: else it is a
        // match of the next part.
        let text = &self.content[..if end.is_some() { part.end } else { share.len }];
        let text = text.strip_suffix(b"\n").unwrap_or(text);
        let found = self.matcher.shortest_match_at(text, part.start).map_err(io::Error::other)?;
        let nul = memchr::memchr(0, &self.content[part.clone()]).filter(|_| split.is_named);
        Ok(Part {
            start: at(part.start),
            end,
            matched: found.is_some_and(|at| end.is_some() || at as u64 + LOOK <= text.len() as u64),
            nul: nul.map(|nul| at(part.start + nul)),
        })
    }

    /// Searches a piece of a file with a NUL byte in its first buffer. What `-uuu` prints for that is one line, and only
    /// tells that there is a match. Returns `false` when there is one in the first buffer too, which can print more.
    fn search_past_nul(&mut self, file: &File, split: &Split, piece: u64, path: &Path) -> io::Result<bool> {
        // ripgrep takes a NUL byte for a line break there.
        let to_lines = |text: &mut [u8]| text.iter_mut().for_each(|b| *b = if *b == 0 { b'\n' } else { *b });
        let lines = read_piece(file, split.stamp.size, piece, *b"\n\0", self.needles, &mut self.content, || false)?;
        let text = &mut self.content[lines.range];
        to_lines(text);
        if !self.matcher.is_match(text)? || split.matched.swap(true, Ordering::Relaxed) {
            return Ok(true);
        }
        let mut start = vec![0; FIRST_BUFFER];
        file.read_exact_at(&mut start, 0)?;
        let found = [&start[..], b"\n", text].concat();
        to_lines(&mut start);
        if self.matcher.is_match(&start)? {
            return Ok(false);
        }
        self.searcher.set_binary_detection(self.detection.clone());
        self.printer.search_content(&mut self.searcher, &self.matcher, file, Some(found), None, path)?;
        self.found.store(true, Ordering::Relaxed);
        Ok(true)
    }

    fn take_output(&mut self) -> Buffer {
        std::mem::replace(self.printer.buffer(), self.writer.buffer())
    }

    fn shrink(&mut self) {
        if self.printer.buffer().len() > MAX_KEPT {
            self.take_output();
        }
        if self.content.len() as u64 > LOOK + PIECE + TAIL {
            let content = std::mem::take(&mut self.content);
            LongLines::lock().buffers.push(content);
        }
        self.long = None;
    }

    /// Whether the rest of the files cannot change the result any more.
    fn is_done(&self) -> bool {
        self.args.quiet && self.found.load(Ordering::Relaxed)
    }

    fn search(&mut self, path: &Path, shown: &Path, may_be_gone: bool) {
        let result = File::open(path).and_then(|file| {
            if self.output.is_some() && self.output == Some(identity(&file.metadata()?)) {
                return Ok(false);
            }
            self.searcher.set_binary_detection(self.detection.clone());
            let (matched, is_binary) =
                self.printer.search(self.args, &mut self.searcher, &self.matcher, &file, shown, self.stream_min)?;
            let lines = |text: &[u8]| memchr::memchr_iter(b'\n', text).count();
            self.is_message = matched
                && is_binary
                && self.writer.separator.is_some()
                && lines(self.printer.buffer().as_slice()) == 1 + lines(shown.as_os_str().as_encoded_bytes());
            // A pipe has no position.
            if (&file).stream_position().unwrap_or(u64::MAX) > MAX_KEPT as u64 {
                self.searcher = build_searcher(self.args, true); // its buffer grows with the longest line
            }
            Ok(matched)
        });
        match result {
            Ok(true) => self.found.store(true, Ordering::Relaxed),
            Ok(false) => {}
            Err(err) if may_be_gone && err.kind() == io::ErrorKind::NotFound => {}
            Err(err) => report(format_args!("{}: {err}", shown.display())),
        }
    }
}

/// Exit codes follow ripgrep: 0 = match, 1 = no match, 2 = an error on the way, which counts less than a match with `-q`.
pub fn run(args: &GrepArgs) -> Result<ExitCode> {
    trace("start");
    SILENT.store(args.no_messages, Ordering::Relaxed);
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
    if FAILED.load(Ordering::Relaxed) && !(found && args.quiet) {
        report("the result is not complete");
        return Ok(ExitCode::from(2));
    }
    Ok(ExitCode::from(u8::from(!found)))
}

fn search(args: &GrepArgs, patterns: &[String], paths: &[PathBuf]) -> Result<bool> {
    // These search past a NUL byte, where the index did not look.
    let past_nul = args.multiline || args.text || args.scope.unrestricted >= 3;
    let sees_ends = sees_file_ends(args, patterns);
    // Named files are searched whatever the index says, so it is not even opened.
    let only_files = !paths.is_empty() && paths.iter().all(|path| path.is_file());
    // What ripgrep prints for both depends on how much it holds in memory.
    let sees_size = args.invert_match && args.max_count.is_some();
    let stream_min = stream_min(paths, sees_ends || sees_size);
    let (matcher, query, in_scope) = if only_files {
        args.scope.walker(paths)?; // reports a wrong glob or type, though none applies to these files
        let files = named_files(paths, stream_min);
        // Only for the long lines of a big file.
        let has_big = files.iter().flat_map(|files| &files.targets).any(|file| file.text.is_some());
        let query = if has_big { prefilter(args, patterns) } else { LitQuery::All };
        (build_matcher(args, patterns), query, Ok(files))
    } else {
        // The regex compiles while the index picks the candidate files: both cost milliseconds.
        std::thread::scope(|scope| {
            let matcher = scope.spawn(|| build_matcher(args, patterns));
            let query = prefilter(args, patterns);
            // With `--hidden` and nothing to narrow, two indexes are opened and compared with the disk to list every
            // file: 127 ms on t3code, where the walk takes 111.
            let no_gain = args.scope.hidden() && query.is_all();
            let in_scope = if no_gain { Ok(None) } else { args.scope.find(paths, &query, past_nul) };
            (matcher.join().expect("regex thread panicked"), query, in_scope)
        })
    };
    let (matcher, in_scope) = (matcher?, in_scope?);
    // ripgrep prints no path when the only target is one file.
    let is_one_file = paths.len() == 1 && !paths[0].is_dir();
    let with_path = args.with_filename || !args.no_filename && (args.vimgrep || !is_one_file);
    let writer = FileWriter::new(args, with_path);
    trace("setup");
    let (found, searched) = match in_scope {
        Some(InScope { mut targets, any }) => {
            sort_targets(args, paths, &mut targets);
            let stream_min = only_files.then_some(stream_min);
            let has_pieces = targets.iter().any(|target| target.text.is_some());
            let is_bounded = has_pieces && longest_match(args, patterns).is_some_and(|len| len as u64 + LOOK <= TAIL);
            let pattern = Pattern { matcher, query, sees_ends, is_bounded };
            (search_targets(args, &pattern, &writer, &targets, stream_min), any)
        }
        None => walk_and_search(args, paths, &matcher, &writer, stream_min)?,
    };
    if paths.is_empty() && !searched {
        report("no file was searched, the filters or the ignore files exclude everything");
    }
    Ok(found)
}

/// `Worker::stream_min` for a search in `paths`.
fn stream_min(paths: &[PathBuf], is_whole: bool) -> u64 {
    let is_mapped =
        !cfg!(target_os = "macos") && (1..=10).contains(&paths.len()) && paths.iter().all(|path| path.is_file());
    // The buffers of a stream have a start and an end of their own.
    match (is_mapped, is_whole) {
        (false, _) => 0,
        (true, true) => u64::MAX,
        (true, false) => STREAM_MIN,
    }
}

/// The files that the user named, for `search_targets`: no filter applies to them. `None` when a path is not UTF-8.
fn named_files(paths: &[PathBuf], stream_min: u64) -> Option<InScope> {
    let target = |path: &PathBuf| {
        let stamp = Stamp::new(path.metadata()).unwrap_or_default();
        let is_big = stamp.size >= SPLIT_MIN && stream_min == STREAM_MIN;
        let text = is_big.then(|| Box::new(BigFile { stamp, is_text: true }));
        Some(Target { path: path.to_str()?.to_owned(), size: stamp.size, text })
    };
    Some(InScope { targets: paths.iter().map(target).collect::<Option<_>>()?, any: true })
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

/// Prints the output of one file after the other, with what ripgrep prints between them.
struct FileWriter {
    writer: BufferWriter,
    separator: Option<Vec<u8>>,
    /// Whether ripgrep prints all files with one printer, which does it only in front of a line of a file.
    is_one_printer: bool,
    with_path: bool,
    has_printed: AtomicBool,
}

impl FileWriter {
    fn new(args: &GrepArgs, with_path: bool) -> Self {
        let has_lines = !args.json && args.summary().is_none();
        let separator = if args.has_heading() { Some("") } else { (args.context() != (0, 0)).then_some("--") };
        let is_one_printer = args.is_sorted() || args.scope.threads() == 1;
        // The printer ends this line as any other, several threads always with `\n`.
        let end = if args.crlf && is_one_printer { "\r\n" } else { "\n" };
        Self {
            writer: BufferWriter::stdout(args.color_choice()),
            separator: separator.filter(|_| has_lines).map(|separator| [separator, end].concat().into_bytes()),
            is_one_printer,
            with_path,
            has_printed: AtomicBool::new(false),
        }
    }

    fn buffer(&self) -> Buffer {
        self.writer.buffer()
    }

    /// `is_message`: whether there is only the line about a match in binary data.
    fn print(&self, output: &Buffer, is_message: bool) -> io::Result<()> {
        if output.is_empty() {
            return Ok(());
        }
        let _together = self.separator.as_ref().map(|_| io::stdout().lock());
        if self.has_printed.swap(true, Ordering::Relaxed)
            && !(is_message && self.is_one_printer)
            && let Some(separator) = &self.separator
        {
            let mut buffer = self.buffer();
            buffer.write_all(separator)?;
            self.writer.print(&buffer)?;
        }
        self.writer.print(output)
    }
}

/// A thread of the walk with output that it has not printed. A `write` per file keeps the other threads waiting: they hold
/// the lock of stdout one after the other.
struct Pending<'a> {
    worker: Worker<'a>,
    /// The last time it printed.
    since: Instant,
}

impl Pending<'_> {
    fn is_due(&mut self) -> bool {
        let len = self.worker.printer.buffer().len();
        // Nobody has to wait for a result for longer than an eye can see.
        self.worker.writer.separator.is_some()
            || len as u64 > PIECE
            || len > 0 && self.since.elapsed() > Duration::from_millis(10)
    }

    fn print(&mut self) -> io::Result<()> {
        let printed = self.worker.writer.print(self.worker.printer.buffer(), self.worker.is_message);
        self.worker.printer.buffer().clear();
        self.since = Instant::now();
        printed
    }
}

impl Drop for Pending<'_> {
    fn drop(&mut self) {
        let _ = self.print(); // an error: stdout is closed
    }
}

/// Searches what ripgrep would search. Returns whether anything matched, and whether there was any file.
fn walk_and_search(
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
fn walk_sorted(args: &GrepArgs, walker: &mut WalkBuilder) -> Vec<DirEntry> {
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
fn sort_targets(args: &GrepArgs, paths: &[PathBuf], targets: &mut [Target]) {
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

/// A file of at least this size is searched in pieces on all cores: one file must not bound the wall time.
pub const SPLIT_MIN: u64 = 1 << 20;
/// From this size a file that the user named is read whole only if it must be.
const STREAM_MIN: u64 = 64 << 10;
/// With its buffer still in the heap of the thread: glibc maps 128 KiB and more on their own.
const PIECE: u64 = 60 << 10;
/// To copy and search a named file for a literal, so many threads take all the bandwidth of the memory. The others are only
/// started when the first thread has not done `FAST_PIECES` after `FAST_TIME`, twice of what a literal takes.
const FAST_THREADS: usize = 3;
const FAST_PIECES: usize = 16;
const FAST_TIME: Duration = Duration::from_micros(190);
/// So many pieces of a file that is not text are one task: a pack of git has gigabytes, and a task takes 100 bytes.
const SCANNED: u64 = 16;
/// What the searcher reads of a file before it searches.
const FIRST_BUFFER: usize = 64 << 10;
/// Read with a piece, for the rest of its last line.
const TAIL: u64 = 4 << 10;
/// A character around a match, which `\b` looks at. In front of a piece it is read too.
const LOOK: u64 = 4;
/// With more of them it is faster to search a long line than to look for them.
const MAX_NEEDLES: usize = 8;
/// Output that waits for an earlier file may take this much memory.
const MAX_EARLY: usize = 1 << 20;
/// Files up to this number and size together are one task: each task costs a lock, a buffer and a `write`.
const MAX_GROUP: usize = 16;
const MAX_GROUP_BYTES: u64 = 256 << 10;
/// A thread frees its printer's buffer after a file that made it larger than this.
const MAX_KEPT: usize = 1 << 20;

/// A unit of work: some whole files, or one piece of a split file.
struct Task {
    targets: Range<usize>,
    piece: u64,
    /// Whole files have none.
    split: Option<Arc<Split>>,
    taken: AtomicBool,
}

/// What the pieces of one file share.
struct Split {
    /// The state of the file that the index describes.
    stamp: Stamp,
    pieces: u64,
    file: Mutex<SplitFile>,
    /// With `-l` and `-q` one match is enough, and where ripgrep prints only that a binary file matches.
    matched: AtomicBool,
    /// Else there must be a NUL byte in the first buffer.
    is_text: bool,
    /// Then nobody has looked for a NUL byte. ripgrep looks for one in the first buffer and in the lines that it prints.
    is_named: bool,
}

/// The first piece opens the file, and the last one closes it.
enum SplitFile {
    Closed,
    Open {
        file: Arc<File>,
        /// Where a NUL byte is in the first buffer, if anybody looked.
        nul: Option<u64>,
        /// Pieces that have not asked for the file yet.
        left: u64,
    },
    Unsuitable,
}

impl Split {
    /// The file to read a piece from. `None`: it has changed, is the output, or has a byte order mark, which the searcher
    /// handles for a file but not for a slice. All pieces get the same answer.
    /// With the place of a NUL byte in the first buffer.
    fn file(&self, path: &str, output: Option<(u64, u64)>) -> Option<(Arc<File>, Option<u64>)> {
        let open = || {
            let file = File::open(path).ok()?; // the search of the whole file reports it
            let is_known = self.is_text && !self.is_named;
            let mut start = vec![0; if is_known { 3 } else { FIRST_BUFFER }];
            file.read_exact_at(&mut start, 0).ok()?;
            let meta = file.metadata().ok()?;
            let suitable = output != Some(identity(&meta)) && Stamp::new(Ok(meta)).ok()? == self.stamp;
            let nul = memchr::memchr(0, &start).filter(|_| !is_known).map(|at| at as u64);
            (suitable && !has_mark(&start) && (self.is_text || nul.is_some())).then(|| (Arc::new(file), nul))
        };
        let mut state = self.file.lock().unwrap_or_else(PoisonError::into_inner);
        if matches!(*state, SplitFile::Closed) {
            *state =
                open().map_or(SplitFile::Unsuitable, |(file, nul)| SplitFile::Open { file, nul, left: self.pieces });
        }
        let SplitFile::Open { file, nul, left } = &mut *state else { return None };
        let file = (file.clone(), *nul);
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
    /// The matching lines, or with `-o` the matches: the number of the line and where they are in the text of the piece.
    lines: Vec<(u64, Range<usize>)>,
    /// The number of the last matching line, and where it ends.
    last: (u64, usize),
    /// Where the first NUL byte is in a line that would be printed next. ripgrep prints that the file is binary and stops.
    nul: Option<u64>,
    /// Few pieces have any, and many of them can wait for their turn.
    long: Option<Box<LongParts>>,
}

struct LongParts {
    /// Of a line that an earlier piece begins.
    head: Option<Part>,
    /// Of a line that goes on in the next piece.
    tail: Option<Part>,
    /// To print the line of `head`.
    file: Arc<File>,
}

impl LongParts {
    fn matched(&self) -> bool {
        [self.head, self.tail].into_iter().flatten().any(|part| part.matched)
    }
}

/// What one piece has of a line that is too long for the piece it starts in. Offsets are those of the file.
#[derive(Clone, Copy)]
struct Part {
    start: u64,
    /// After the line break, if the line ends here.
    end: Option<u64>,
    matched: bool,
    /// The first NUL byte, if anybody looked.
    nul: Option<u64>,
}

impl Piece {
    fn text_len(&self) -> usize {
        self.lines.iter().map(|(_, range)| range.len()).sum()
    }
}

/// Notes the matching lines of a slice in `piece`, or only counts them.
struct Collect<'a> {
    piece: &'a mut Piece,
    args: &'a GrepArgs,
    matcher: &'a RegexMatcher,
    /// `None` when the lines are printed.
    summary: Option<SummaryKind>,
    /// Where the slice starts in the text of the piece.
    start: usize,
    /// Where the text of the piece starts in the file.
    offset: u64,
    /// `Split::is_named`
    is_named: bool,
    /// The place to print for any match.
    nul: Option<u64>,
}

impl Sink for Collect<'_> {
    type Error = io::Error;

    fn matched(&mut self, _: &Searcher, found: &SinkMatch<'_>) -> io::Result<bool> {
        let line = found.bytes_range_in_buffer();
        let number = found.line_number().unwrap_or(0);
        let in_line = || {
            let at = memchr::memchr(0, found.bytes()).filter(|_| self.is_named && self.summary.is_none());
            at.map(|at| self.offset + (self.start + line.start + at) as u64)
        };
        if let Some(nul) = self.nul.or_else(in_line) {
            (self.piece.count, self.piece.nul) = (self.piece.count + 1, Some(nul));
            return Ok(false);
        }
        self.piece.last = (number, self.start + line.end);
        let mut add = |range: Range<usize>| {
            self.piece.count += 1;
            if self.summary.is_none() {
                self.piece.lines.push((number, self.start + range.start..self.start + range.end));
            }
        };
        let is_by_match = matches!(self.summary, None | Some(SummaryKind::CountMatches));
        if is_by_match && (self.args.only_matching || self.args.count_matches) {
            // As the printer does it: without the line break, and the whole line when there is no match to be found.
            let text = &found.buffer()[..line.end];
            let text = text.strip_suffix(b"\n").unwrap_or(text);
            let mut any = false;
            self.matcher
                .find_iter_at(text, line.start, |at| {
                    let is_in_line = at.start() < line.end;
                    if is_in_line {
                        any = true;
                        add(at.start()..at.end());
                    }
                    is_in_line
                })
                .map_err(io::Error::other)?;
            if !any {
                add(line);
            }
        } else {
            add(line);
        }
        Ok(!self.args.stops_at_match())
    }
}

/// The right to hold a line that goes far beyond its piece, up to megabytes: a minified file has many, and one per thread
/// takes more memory than everything else. ripgrep holds one per file too.
struct LongLine;

/// So many threads hold one, the second only when the first keeps its own for longer than `LONG_LINE_WAIT`: a literal is
/// found in a megabyte in less time, and a slow regex would take twice as long with one line at a time. Once a long line
/// was printed there is no limit: ripgrep holds all of them that a file has then.
const MAX_LONG_LINES: usize = 3;
const LONG_LINE_WAIT: Duration = Duration::from_micros(500);
static LONG_LINES: Mutex<LongLines> =
    Mutex::new(LongLines { max: MAX_LONG_LINES, held: 0, done: 0, buffers: Vec::new() });
static LONG_LINE_DONE: Condvar = Condvar::new();

struct LongLines {
    max: usize,
    held: usize,
    /// How many have been held and are not any more.
    done: usize,
    /// For the next ones. Freed and made again they would grow the heap of every thread that had one.
    buffers: Vec<Vec<u8>>,
}

impl LongLines {
    fn lock() -> MutexGuard<'static, Self> {
        LONG_LINES.lock().unwrap_or_else(PoisonError::into_inner)
    }
}

impl LongLine {
    /// Waits for it. `is_awaited`: whether who holds one can wait for the result of this thread.
    fn take(is_awaited: impl Fn() -> bool) -> Self {
        let mut lines = LongLines::lock();
        while lines.held > 0 {
            let before = lines.done;
            let wait = LONG_LINE_DONE.wait_timeout_while(lines, LONG_LINE_WAIT, |lines| lines.done == before);
            let (now, timeout) = wait.unwrap_or_else(PoisonError::into_inner);
            lines = now;
            if timeout.timed_out() && lines.held < lines.max || is_awaited() {
                break;
            }
        }
        lines.held += 1;
        Self
    }

    /// A buffer of `len` bytes, with anything in it.
    fn buffer(len: usize) -> Vec<u8> {
        let used = LongLines::lock().buffers.pop().filter(|used| used.capacity() >= len);
        // Never grown: that takes twice the memory for a moment. What is not used of it takes none.
        let mut buffer = used.unwrap_or_else(|| vec![0; len.max(8 << 20)]);
        buffer.resize(buffer.len().max(len), 0);
        buffer
    }
}

impl Drop for LongLine {
    fn drop(&mut self) {
        let mut lines = LongLines::lock();
        (lines.held, lines.done) = (lines.held - 1, lines.done + 1);
        LONG_LINE_DONE.notify_all();
    }
}

/// What `read_piece` has read.
struct Lines {
    /// Where they are in the buffer.
    range: Range<usize>,
    /// Line breaks after them in the piece, at the end of a line that is left out.
    skipped: u64,
    long: Option<LongLine>,
}

/// Reads the lines that start in the share `piece` of `file` into `buffer`. The last one is left out if it is long and has
/// none of the `needles`. `ends`: the bytes that end a line.
fn read_piece(
    file: &File,
    size: u64,
    piece: u64,
    ends: [u8; 2],
    needles: Option<&[&[u8]]>,
    buffer: &mut Vec<u8>,
    is_awaited: impl Fn() -> bool,
) -> io::Result<Lines> {
    let short = |range| Ok(Lines { range, skipped: 0, long: None });
    // One byte more: the line break in front tells that a line starts right at the edge.
    let from = (piece * PIECE).saturating_sub(1);
    let len_to = |offset: u64| usize::try_from(offset.min(size) - from).map_err(io::Error::other);
    let share = len_to((piece + 1) * PIECE)?;
    let len = len_to((piece + 1) * PIECE + TAIL)?;
    buffer.resize(buffer.len().max(len), 0);
    file.read_exact_at(&mut buffer[..len], from)?;
    let start = if piece == 0 { Some(0) } else { memchr::memchr2(ends[0], ends[1], &buffer[..share]).map(|at| at + 1) };
    let Some(start) = start.filter(|&start| start < share) else { return short(0..0) };
    // The last byte that can end a line of this piece or be in the middle of one.
    if let Some(at) = memchr::memchr2(ends[0], ends[1], &buffer[share - 1..len]) {
        return short(start..share + at);
    }
    if len_to(size)? == len {
        return short(start..len);
    }
    let last = memchr::memrchr2(ends[0], ends[1], &buffer[start..share]).map_or(start, |at| start + at + 1);
    let line = scan_line(file, from + last as u64, ends, needles)?;
    if !line.can_match {
        return Ok(Lines { range: start..last, skipped: line.newlines, long: None });
    }
    let long = LongLine::take(is_awaited);
    let end = len_to(line.end)?;
    let mut big = LongLine::buffer(end);
    big[..len].copy_from_slice(&buffer[..len]);
    file.read_exact_at(&mut big[len..end], from + len as u64)?;
    *buffer = big;
    Ok(Lines { range: start..end, skipped: 0, long: Some(long) })
}

/// What `read_share` has read, as places in the buffer.
struct Share {
    /// Where the buffer starts in the file, and how much is in it.
    offset: u64,
    len: usize,
    /// Of a line that an earlier piece begins and that is too long for it.
    head: Option<Range<usize>>,
    lines: Range<usize>,
    /// Of a line that starts here and goes on.
    tail: Option<Range<usize>>,
}

/// `read_piece` for a pattern that needs no more than its part of a long line.
fn read_share(file: &File, size: u64, piece: u64, buffer: &mut Vec<u8>) -> io::Result<Share> {
    let offset = (piece * PIECE).saturating_sub(LOOK);
    let len_to = |to: u64| usize::try_from(to.min(size) - offset).map_err(io::Error::other);
    let (first, end, len) = (len_to(piece * PIECE)?, len_to((piece + 1) * PIECE)?, len_to((piece + 1) * PIECE + TAIL)?);
    buffer.resize(buffer.len().max(len), 0);
    file.read_exact_at(&mut buffer[..len], offset)?;
    let is_end = offset + len as u64 == size;
    // Where the line that is at `at` ends, if that has been read.
    let line_end = |at: usize| memchr::memchr(b'\n', &buffer[at..len]).map(|n| at + n + 1).or(is_end.then_some(len));
    let (mut head, mut start) = (None, 0);
    if piece > 0 {
        let line = line_end(first - 1);
        start = line.unwrap_or(end);
        // Else the piece before has read it to its end.
        head = (offset + start as u64 > piece * PIECE + TAIL).then_some(first..start);
    }
    let start = start.min(end);
    let (lines, tail) = match line_end(end - 1) {
        _ if start == end => (end..end, None),
        Some(line) => (start..line, None),
        None => {
            let last = memchr::memrchr(b'\n', &buffer[start..end]).map_or(start, |at| start + at + 1);
            (start..last, Some(last..end))
        }
    };
    Ok(Share { offset, len, head, lines, tail })
}

struct LineScan {
    end: u64,
    /// At the end of the line: 0 in the last one of some files, else 1.
    newlines: u64,
    /// Whether it has one of the needles.
    can_match: bool,
}

/// Reads the line at `at` in parts: a minified file has lines of megabytes.
fn scan_line(file: &File, mut at: u64, ends: [u8; 2], needles: Option<&[&[u8]]>) -> io::Result<LineScan> {
    let overlap = needles.into_iter().flatten().map(|needle| needle.len()).max().unwrap_or(0);
    let mut buffer = vec![0; (32 << 10) + 2 * overlap];
    let mut kept = 0;
    let mut can_match = needles.is_none();
    loop {
        let len = kept + file.read_at(&mut buffer[kept..], at)?;
        let end = memchr::memchr2(ends[0], ends[1], &buffer[kept..len]).map(|end| kept + end);
        if let Some(needles) = needles.filter(|_| !can_match) {
            let part = &mut buffer[..end.unwrap_or(len)];
            // Only these two signs fold to ASCII letters, see `litquery::fold`.
            let is_odd = memchr::memchr2(0xE2, 0xC5, part).is_some()
                && ["\u{212A}", "\u{17F}"].iter().any(|sign| memchr::memmem::find(part, sign.as_bytes()).is_some());
            part.make_ascii_lowercase();
            can_match = is_odd || needles.iter().any(|needle| memchr::memmem::find(part, needle).is_some());
        }
        if let Some(end) = end {
            return Ok(LineScan { end: at + (end + 1 - kept) as u64, newlines: 1, can_match });
        }
        at += (len - kept) as u64;
        if len == kept {
            return Ok(LineScan { end: at, newlines: 0, can_match });
        }
        kept = overlap.min(len);
        buffer.copy_within(len - kept..len, 0);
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
        let path_end = |end| if self.args.null { '\0' } else { end };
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
        if self.args.files_with_matches && progress.count == 0 && piece.count > 0 {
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
            if (self.args.count || self.args.count_matches) && progress.count > 0 {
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
    let past_nul = args.scope.unrestricted >= 3 && !args.text && !args.invert_match;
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
fn search_targets(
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
            worker.is_bounded = pattern.is_bounded && !(args.invert_match || args.only_matching || args.count_matches);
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

/// The files that one thread has found. A lock for each of them would keep the others waiting.
struct Batch<'a, F: FnMut(&Path)> {
    files: Vec<DirEntry>,
    paths: &'a [PathBuf],
    print: &'a Mutex<F>,
}

impl<F: FnMut(&Path)> Batch<'_, F> {
    fn print(&mut self) {
        let mut print = self.print.lock().unwrap_or_else(PoisonError::into_inner);
        self.files.drain(..).for_each(|entry| print(shown(entry.path(), self.paths)));
    }
}

impl<F: FnMut(&Path)> Drop for Batch<'_, F> {
    fn drop(&mut self) {
        self.print();
    }
}

/// `--files`: the paths a search would cover, sorted when they come from the index.
fn list_files(args: &GrepArgs, paths: &[PathBuf]) -> Result<bool> {
    // Printed as they come: all the paths together are the most memory of this search.
    let mut printer = PathPrinterBuilder::new()
        .color_specs(args.color_specs())
        .terminator(if args.null { 0 } else { b'\n' })
        .build(BufferedStandardStream::stdout(args.color_choice()));
    let mut any = false;
    let mut print = |path: &Path| {
        any = true;
        if !args.quiet {
            let _ = printer.write(path); // an error: stdout is closed
        }
    };
    let mut targets = Vec::new();
    let each = |target: Target| if args.is_sorted() { targets.push(target) } else { print(Path::new(&target.path)) };
    if args.scope.list(paths, each)?.is_some() {
        sort_targets(args, paths, &mut targets);
        for target in &targets {
            print(Path::new(&target.path));
        }
    } else if args.is_sorted() {
        for entry in walk_sorted(args, &mut args.scope.walker(paths)?) {
            print(shown(entry.path(), paths));
        }
    } else {
        let print = Mutex::new(print);
        args.scope.walker(paths)?.build_parallel().run(|| {
            let mut batch = Batch { files: Vec::new(), paths, print: &print };
            Box::new(move |entry| {
                batch.files.extend(entry.map_err(report).ok().filter(is_searched));
                if batch.files.len() == 256 {
                    batch.print();
                }
                WalkState::Continue
            })
        });
    }
    Ok(any)
}

/// A condition that the folded content of every matching file meets, for the index to pick candidates.
fn prefilter(args: &GrepArgs, patterns: &[String]) -> LitQuery {
    if args.invert_match || args.files_without_match || args.passthru {
        return LitQuery::All; // a file without a match has something to print
    }
    // `-w`, `-x`, `--crlf` and the line terminator only restrict where a match can be, so the plain pattern is a safe superset.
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

/// How long a match can be in bytes, `None` without a limit.
fn longest_match(args: &GrepArgs, patterns: &[String]) -> Option<usize> {
    let longest = |pattern: &String| {
        let pattern = if args.fixed_strings { regex_syntax::escape(pattern) } else { pattern.clone() };
        let mut parser = regex_syntax::ParserBuilder::new();
        // A letter in the other case can be longer.
        parser.utf8(false).multi_line(true).case_insensitive(args.ignore_case || args.smart_case);
        parser.build().parse(&pattern).ok()?.properties().maximum_len()
    };
    patterns.iter().map(longest).try_fold(0, |max, len| Some(max.max(len?)))
}

/// Whether a pattern tells the start or the end of the file from those of its lines, as `\A`, `\z` and `(?-m)$` do. A
/// piece of the file has both elsewhere.
fn sees_file_ends(args: &GrepArgs, patterns: &[String]) -> bool {
    let sees = |pattern: &String| {
        let hir = regex_syntax::ParserBuilder::new().utf8(false).multi_line(true).build().parse(pattern);
        hir.is_ok_and(|hir| {
            let looks = hir.properties().look_set();
            looks.contains(Look::Start) || looks.contains(Look::End)
        })
    };
    !args.fixed_strings && patterns.iter().any(sees)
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
        .whole_line(args.line_regexp)
        .fixed_strings(args.fixed_strings)
        .multi_line(true);
    if args.multiline {
        builder.dot_matches_new_line(args.multiline_dotall).crlf(args.crlf);
        if args.crlf {
            builder.line_terminator(None);
        }
    } else {
        // Lets the searcher work line by line with no match spanning lines: ripgrep's fast path.
        builder.line_terminator(Some(b'\n'));
        if args.crlf {
            builder.crlf(true); // replaces the line terminator
        }
    }
    if !args.text {
        builder.ban_byte(Some(b'\0'));
    }
    // Only `-r` can refer to a group. The limit is a tenth of the usual one, so that a pattern that is too large for
    // ripgrep only with its groups is not taken. And an error shows the pattern of the user.
    let plain = || {
        let patterns: Vec<_> = patterns.iter().map(|pattern| without_captures(pattern)).collect();
        builder.clone().size_limit(10 << 20).build_many(&patterns).ok()
    };
    let matcher = if args.fixed_strings || args.replace.is_some() { None } else { plain() };
    matcher.map_or_else(|| builder.build_many(patterns), Ok).context("invalid pattern")
}

/// `pattern` with `(?:a)` in place of `(a)`. With a group whose text can be asked for, the regex builds another automaton,
/// up to 1 MB of it, and the cache of each thread is larger.
fn without_captures(pattern: &str) -> String {
    struct Groups(Vec<usize>);
    impl ast::Visitor for Groups {
        type Output = Vec<usize>;
        type Err = ();
        fn finish(self) -> Result<Vec<usize>, ()> {
            Ok(self.0)
        }
        fn visit_pre(&mut self, ast: &Ast) -> Result<(), ()> {
            if let Ast::Group(group) = ast
                && matches!(group.kind, GroupKind::CaptureIndex(_))
            {
                self.0.push(group.span.start.offset + 1);
            }
            Ok(())
        }
    }
    let groups =
        ast::parse::Parser::new().parse(pattern).ok().and_then(|ast| ast::visit(&ast, Groups(Vec::new())).ok());
    let mut plain = pattern.to_owned();
    // From the end, so that the offsets stay right: an outer group and an earlier one come first.
    for at in groups.unwrap_or_default().into_iter().rev() {
        plain.insert_str(at, "?:");
    }
    plain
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
        .line_terminator(if args.crlf { LineTerminator::crlf() } else { LineTerminator::byte(b'\n') })
        .invert_match(args.invert_match)
        .passthru(args.passthru)
        .multi_line(args.multiline)
        .binary_detection(binary_detection(args, false))
        .bom_sniffing(bom_sniffing)
        .before_context(before)
        .after_context(after)
        .max_matches(args.max_count)
        .build()
}

#[cfg(test)]
mod tests {
    #[test]
    fn count_newlines() {
        let text: Vec<u8> = (0..1000).map(|i| if i % 7 < 5 { b'\n' } else { b'x' }).collect();
        for len in 0..text.len() {
            let expected = memchr::memchr_iter(b'\n', &text[..len]).count() as u64;
            assert_eq!(super::count_newlines(&text[..len]), expected);
        }
    }

    #[test]
    fn without_captures() {
        for (pattern, expected) in [
            (r"(a(b)|[(]\()(?:c)(?P<n>d)(?i)é(e)+", r"(?:a(?:b)|[(]\()(?:c)(?P<n>d)(?i)é(?:e)+"),
            ("(?x) ( a # (b)\n )", "(?x) (?: a # (b)\n )"),
            ("not a (pattern", "not a (pattern"),
        ] {
            assert_eq!(super::without_captures(pattern), expected);
        }
    }
}
