use std::fs::File;
use std::io::{self, Read, Seek};
use std::ops::Range;
use std::os::unix::fs::FileExt;
use std::path::Path;
use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering};

use grep_matcher::Matcher;
use grep_regex::RegexMatcher;
use grep_searcher::{BinaryDetection, Searcher};
use termcolor::Buffer;

use super::pattern::{binary_detection, build_searcher};
use super::piece::{
    Collect, Lines, LongLine, LongLines, LongParts, Part, Piece, Share, Split, Task, read_piece, read_share,
};
use super::printer::{FileWriter, Printer};
use super::{FIRST_BUFFER, GrepArgs, LOOK, MAX_KEPT, PIECE, SCANNED, TAIL, identity, report};
use crate::scope::Target;

/// The first bytes of `file` if there is a NUL byte in them that is not UTF-16. They are fewer than the 64 KiB in which a
/// search over several lines looks for one, so it ends there as it would in the whole file.
pub(super) fn binary_start(file: &File) -> io::Result<Option<Vec<u8>>> {
    let mut start = vec![0; 8 << 10];
    let len = file.read_at(&mut start, 0)?;
    start.truncate(len);
    let is_utf16 = start.starts_with(&[0xFF, 0xFE]) || start.starts_with(&[0xFE, 0xFF]);
    Ok((!is_utf16 && start.contains(&0)).then_some(start))
}

/// Whether `text` starts with a byte order mark.
pub(super) fn has_mark(text: &[u8]) -> bool {
    [&b"\xEF\xBB\xBF"[..], b"\xFF\xFE", b"\xFE\xFF"].iter().any(|mark| text.starts_with(mark))
}

/// Twice as fast as `memchr_iter().count()`, which takes a fifth of the time of a search for a literal.
pub(super) fn count_newlines(text: &[u8]) -> u64 {
    // The parts are so short that a byte can count in them.
    let count = |part: &[u8]| u64::from(part.iter().map(|&b| u8::from(b == b'\n')).sum::<u8>());
    let (parts, rest) = text.as_chunks::<240>();
    parts.iter().map(|part| count(part)).sum::<u64>() + count(rest)
}

/// Whether there is a NUL byte in `file`. Leaves the position at the start.
pub(super) fn has_nul(mut file: &File) -> io::Result<bool> {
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
pub(super) struct Worker<'a> {
    args: &'a GrepArgs,
    /// A regex has one pool of caches for its threads, and the first of them writes to it on every search. What shares a
    /// cache line with that is slow for all of them, so each thread has a pool of its own.
    matcher: RegexMatcher,
    /// Every match has one of these, see `LitQuery::needles`.
    pub(super) needles: Option<&'a [&'a [u8]]>,
    /// Whether a line that is longer than a piece can be searched in parts: no match goes beyond what is read with a piece.
    pub(super) is_bounded: bool,
    /// Whether anything matched, in any thread.
    found: &'a AtomicBool,
    searcher: Searcher,
    /// For whole files. A piece is searched without: there it would cost as much as the search of a literal.
    pub(super) detection: BinaryDetection,
    /// The lines of a piece. Keeps its size: to clear it again for every piece costs as much as a read.
    pub(super) content: Vec<u8>,
    /// While there is a long line in `content`.
    long: Option<LongLine>,
    pub(super) writer: &'a FileWriter,
    pub(super) printer: Printer,
    /// Whether the output of the last file is only the line about a match in binary data.
    pub(super) is_message: bool,
    /// ripgrep maps files into memory when all its arguments are files, and then looks for NUL bytes in fewer places. A
    /// file below this size is read whole for that, and no file with 0.
    pub(super) stream_min: u64,
    /// Device and inode of the file that the output goes to, which must not become input. The walk sees to it itself.
    pub(super) output: Option<(u64, u64)>,
}

impl<'a> Worker<'a> {
    pub(super) fn new(
        args: &'a GrepArgs,
        matcher: &RegexMatcher,
        writer: &'a FileWriter,
        found: &'a AtomicBool,
    ) -> Self {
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
    pub(super) fn search_task(
        &mut self,
        task: &Task,
        targets: &[Target],
        is_awaited: impl Fn() -> bool,
    ) -> Option<Piece> {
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
    pub(super) fn search_long(
        &self,
        share: &Share,
        split: &Split,
        file: &Arc<File>,
    ) -> io::Result<Option<Box<LongParts>>> {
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

    pub(super) fn take_output(&mut self) -> Buffer {
        std::mem::replace(self.printer.buffer(), self.writer.buffer())
    }

    pub(super) fn shrink(&mut self) {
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
    pub(super) fn is_done(&self) -> bool {
        self.args.messages.quiet && self.found.load(Ordering::Relaxed)
    }

    pub(super) fn search(&mut self, path: &Path, shown: &Path, may_be_gone: bool) {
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
