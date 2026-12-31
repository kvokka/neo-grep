use std::fs::File;
use std::io::{self, Read, Write};
use std::os::unix::fs::FileExt;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Mutex, PoisonError};
use std::time::{Duration, Instant};

use anyhow::Result;
use grep_printer::{JSON, JSONBuilder, PathPrinterBuilder, Standard, StandardBuilder, Summary, SummaryBuilder};
use grep_regex::RegexMatcher;
use grep_searcher::{BinaryDetection, Searcher, Sink, SinkContext, SinkFinish, SinkMatch};
use ignore::{DirEntry, WalkState};
use termcolor::{Buffer, BufferWriter, BufferedStandardStream};

use super::pattern::build_searcher;
use super::schedule::{sort_targets, walk_sorted};
use super::worker::{Worker, binary_start, has_mark, has_nul};
use super::{FIRST_BUFFER, GrepArgs, PIECE, is_searched, report, shown};
use crate::scope::{Target, trace};

pub(super) enum Printer {
    Standard(Standard<Buffer>),
    Summary(Summary<Buffer>),
    Json(JSON<Buffer>),
}

impl Printer {
    pub(super) fn new(args: &GrepArgs, buffer: Buffer, with_path: bool) -> Self {
        let path_terminator = args.display.null.then_some(0);
        if let Some(kind) = args.summary() {
            let mut builder = SummaryBuilder::new();
            builder.kind(kind).path(with_path).path_terminator(path_terminator).color_specs(args.color_specs());
            Self::Summary(builder.build(buffer))
        } else if args.output.json {
            Self::Json(JSONBuilder::new().replacement(args.replace.clone().map(Into::into)).build(buffer))
        } else {
            Self::Standard(
                StandardBuilder::new()
                    .heading(args.has_heading())
                    .path(with_path)
                    .path_terminator(path_terminator)
                    .column(args.numbers.column || args.headings.vimgrep)
                    .byte_offset(args.paths.byte_offset)
                    .only_matching(args.only_matching)
                    .per_match(args.headings.vimgrep)
                    .per_match_one_line(true)
                    .max_columns(args.line_limit())
                    .max_columns_preview(args.display.max_columns_preview)
                    .trim_ascii(args.display.trim)
                    .replacement(args.replace.clone().map(Into::into))
                    .color_specs(args.color_specs())
                    .build(buffer),
            )
        }
    }

    pub(super) fn buffer(&mut self) -> &mut Buffer {
        match self {
            Self::Standard(p) => p.get_mut(),
            Self::Summary(p) => p.get_mut(),
            Self::Json(p) => p.get_mut(),
        }
    }

    /// Returns whether anything matched, and whether a NUL byte was found.
    pub(super) fn search(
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
    pub(super) fn search_content(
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
pub(super) struct Mapped {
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

/// Prints the output of one file after the other, with what ripgrep prints between them.
pub(super) struct FileWriter {
    writer: BufferWriter,
    pub(super) separator: Option<Vec<u8>>,
    /// Whether ripgrep prints all files with one printer, which does it only in front of a line of a file.
    is_one_printer: bool,
    pub(super) with_path: bool,
    has_printed: AtomicBool,
}

impl FileWriter {
    pub(super) fn new(args: &GrepArgs, with_path: bool) -> Self {
        let has_lines = !args.output.json && args.summary().is_none();
        let separator = if args.has_heading() { Some("") } else { (args.context() != (0, 0)).then_some("--") };
        let is_one_printer = args.is_sorted() || args.scope.threads() == 1;
        // The printer ends this line as any other, several threads always with `\n`.
        let end = if args.lines.crlf && is_one_printer { "\r\n" } else { "\n" };
        Self {
            writer: BufferWriter::stdout(args.color_choice()),
            separator: separator.filter(|_| has_lines).map(|separator| [separator, end].concat().into_bytes()),
            is_one_printer,
            with_path,
            has_printed: AtomicBool::new(false),
        }
    }

    pub(super) fn buffer(&self) -> Buffer {
        self.writer.buffer()
    }

    /// `is_message`: whether there is only the line about a match in binary data.
    pub(super) fn print(&self, output: &Buffer, is_message: bool) -> io::Result<()> {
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
pub(super) struct Pending<'a> {
    pub(super) worker: Worker<'a>,
    /// The last time it printed.
    pub(super) since: Instant,
}

impl Pending<'_> {
    pub(super) fn is_due(&mut self) -> bool {
        let len = self.worker.printer.buffer().len();
        // Nobody has to wait for a result for longer than an eye can see.
        self.worker.writer.separator.is_some()
            || len as u64 > PIECE
            || len > 0 && self.since.elapsed() > Duration::from_millis(10)
    }

    pub(super) fn print(&mut self) -> io::Result<()> {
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
pub(super) fn list_files(args: &GrepArgs, paths: &[PathBuf]) -> Result<bool> {
    // Printed as they come: all the paths together are the most memory of this search.
    let mut printer = PathPrinterBuilder::new()
        .color_specs(args.color_specs())
        .terminator(if args.display.null { 0 } else { b'\n' })
        .build(BufferedStandardStream::stdout(args.color_choice()));
    let mut any = false;
    let mut print = |path: &Path| {
        any = true;
        if !args.messages.quiet {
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
