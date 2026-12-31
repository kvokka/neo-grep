use std::fs::File;
use std::io;
use std::ops::Range;
use std::os::unix::fs::FileExt;
use std::sync::atomic::AtomicBool;
use std::sync::{Arc, Condvar, Mutex, MutexGuard, PoisonError};
use std::time::Duration;

use grep_matcher::Matcher;
use grep_printer::SummaryKind;
use grep_regex::RegexMatcher;
use grep_searcher::{Searcher, Sink, SinkMatch};

use super::worker::has_mark;
use super::{FIRST_BUFFER, GrepArgs, LOOK, PIECE, TAIL, identity};
use crate::index::Stamp;

/// A unit of work: some whole files, or one piece of a split file.
pub(super) struct Task {
    pub(super) targets: Range<usize>,
    pub(super) piece: u64,
    /// Whole files have none.
    pub(super) split: Option<Arc<Split>>,
    pub(super) taken: AtomicBool,
}

/// What the pieces of one file share.
pub(super) struct Split {
    /// The state of the file that the index describes.
    pub(super) stamp: Stamp,
    pub(super) pieces: u64,
    pub(super) file: Mutex<SplitFile>,
    /// With `-l` and `-q` one match is enough, and where ripgrep prints only that a binary file matches.
    pub(super) matched: AtomicBool,
    /// Else there must be a NUL byte in the first buffer.
    pub(super) is_text: bool,
    /// Then nobody has looked for a NUL byte. ripgrep looks for one in the first buffer and in the lines that it prints.
    pub(super) is_named: bool,
}

/// The first piece opens the file, and the last one closes it.
pub(super) enum SplitFile {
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
    pub(super) fn file(&self, path: &str, output: Option<(u64, u64)>) -> Option<(Arc<File>, Option<u64>)> {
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
pub(super) struct Piece {
    pub(super) is_last: bool,
    /// Line breaks in the piece, if the output needs them.
    pub(super) newlines: u64,
    pub(super) count: u64,
    /// The matching lines, or with `-o` the matches: the number of the line and where they are in the text of the piece.
    pub(super) lines: Vec<(u64, Range<usize>)>,
    /// The number of the last matching line, and where it ends.
    pub(super) last: (u64, usize),
    /// Where the first NUL byte is in a line that would be printed next. ripgrep prints that the file is binary and stops.
    pub(super) nul: Option<u64>,
    /// Few pieces have any, and many of them can wait for their turn.
    pub(super) long: Option<Box<LongParts>>,
}

pub(super) struct LongParts {
    /// Of a line that an earlier piece begins.
    pub(super) head: Option<Part>,
    /// Of a line that goes on in the next piece.
    pub(super) tail: Option<Part>,
    /// To print the line of `head`.
    pub(super) file: Arc<File>,
}

impl LongParts {
    pub(super) fn matched(&self) -> bool {
        [self.head, self.tail].into_iter().flatten().any(|part| part.matched)
    }
}

/// What one piece has of a line that is too long for the piece it starts in. Offsets are those of the file.
#[derive(Clone, Copy)]
pub(super) struct Part {
    pub(super) start: u64,
    /// After the line break, if the line ends here.
    pub(super) end: Option<u64>,
    pub(super) matched: bool,
    /// The first NUL byte, if anybody looked.
    pub(super) nul: Option<u64>,
}

impl Piece {
    pub(super) fn text_len(&self) -> usize {
        self.lines.iter().map(|(_, range)| range.len()).sum()
    }
}

/// Notes the matching lines of a slice in `piece`, or only counts them.
pub(super) struct Collect<'a> {
    pub(super) piece: &'a mut Piece,
    pub(super) args: &'a GrepArgs,
    pub(super) matcher: &'a RegexMatcher,
    /// `None` when the lines are printed.
    pub(super) summary: Option<SummaryKind>,
    /// Where the slice starts in the text of the piece.
    pub(super) start: usize,
    /// Where the text of the piece starts in the file.
    pub(super) offset: u64,
    /// `Split::is_named`
    pub(super) is_named: bool,
    /// The place to print for any match.
    pub(super) nul: Option<u64>,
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
        if is_by_match && (self.args.only_matching || self.args.listing.count_matches) {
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
pub(super) struct LongLine;

/// So many threads hold one, the second only when the first keeps its own for longer than `LONG_LINE_WAIT`: a literal is
/// found in a megabyte in less time, and a slow regex would take twice as long with one line at a time. Once a long line
/// was printed there is no limit: ripgrep holds all of them that a file has then.
const MAX_LONG_LINES: usize = 3;
const LONG_LINE_WAIT: Duration = Duration::from_micros(500);
static LONG_LINES: Mutex<LongLines> =
    Mutex::new(LongLines { max: MAX_LONG_LINES, held: 0, done: 0, buffers: Vec::new() });
static LONG_LINE_DONE: Condvar = Condvar::new();

pub(super) struct LongLines {
    pub(super) max: usize,
    held: usize,
    /// How many have been held and are not any more.
    done: usize,
    /// For the next ones. Freed and made again they would grow the heap of every thread that had one.
    pub(super) buffers: Vec<Vec<u8>>,
}

impl LongLines {
    pub(super) fn lock() -> MutexGuard<'static, Self> {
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
pub(super) struct Lines {
    /// Where they are in the buffer.
    pub(super) range: Range<usize>,
    /// Line breaks after them in the piece, at the end of a line that is left out.
    pub(super) skipped: u64,
    pub(super) long: Option<LongLine>,
}

/// Reads the lines that start in the share `piece` of `file` into `buffer`. The last one is left out if it is long and has
/// none of the `needles`. `ends`: the bytes that end a line.
pub(super) fn read_piece(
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
pub(super) struct Share {
    /// Where the buffer starts in the file, and how much is in it.
    pub(super) offset: u64,
    pub(super) len: usize,
    /// Of a line that an earlier piece begins and that is too long for it.
    pub(super) head: Option<Range<usize>>,
    pub(super) lines: Range<usize>,
    /// Of a line that starts here and goes on.
    pub(super) tail: Option<Range<usize>>,
}

/// `read_piece` for a pattern that needs no more than its part of a long line.
pub(super) fn read_share(file: &File, size: u64, piece: u64, buffer: &mut Vec<u8>) -> io::Result<Share> {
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
