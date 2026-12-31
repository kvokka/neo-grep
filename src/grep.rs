//! Exact search. It runs ripgrep's own library crates, so the results match ripgrep.

mod options;
mod pattern;
mod piece;
mod printer;
mod schedule;
mod worker;

use std::ffi::OsString;
use std::fs::Metadata;
use std::os::unix::fs::MetadataExt;
use std::path::{Path, PathBuf};
use std::process::ExitCode;
use std::sync::atomic::{AtomicBool, Ordering};
use std::time::Duration;

use anyhow::{Result, bail};
use grep_printer::UserColorSpec;
use ignore::DirEntry;

use crate::index::Stamp;
use crate::litquery::LitQuery;
use crate::scope::{BigFile, Found as InScope, Scope, Target, trace};
use pattern::{Pattern, build_matcher, longest_match, prefilter, sees_file_ends, split_patterns_and_paths};
use printer::{FileWriter, list_files};
use schedule::{search_targets, sort_targets, walk_and_search};

/// Flags keep ripgrep's names and meaning.
#[derive(clap::Args)]
pub struct GrepArgs {
    /// PATTERN, then paths. With -e, all of them are paths
    args: Vec<OsString>,
    /// A pattern to search for; may be given several times
    #[arg(short = 'e', long = "regexp", allow_hyphen_values = true)]
    regexps: Vec<String>,
    /// Treat patterns as literal strings
    #[arg(short = 'F', long)]
    fixed_strings: bool,
    #[command(flatten)]
    case: CaseFlags,
    #[command(flatten)]
    matching: MatchFlags,
    #[command(flatten)]
    lines: LineBreaks,
    #[command(flatten)]
    summary: SummaryFlags,
    /// Print only the found parts
    #[arg(short = 'o', long)]
    only_matching: bool,
    #[command(flatten)]
    numbers: LineOutput,
    #[command(flatten)]
    paths: PathOutput,
    #[command(flatten)]
    headings: Headings,
    #[command(flatten)]
    display: DisplayFlags,
    /// Print this text in place of each match; `$1` and `$name` stand for groups
    #[arg(short = 'r', long, value_name = "TEXT", allow_hyphen_values = true)]
    replace: Option<String>,
    /// When to use color
    #[arg(long, value_enum, value_name = "WHEN", default_value_t = When::Auto)]
    color: When,
    /// Change a color, as in `match:fg:blue`; may be given several times
    #[arg(long, value_name = "SPEC")]
    colors: Vec<UserColorSpec>,
    #[command(flatten)]
    messages: MessageFlags,
    /// Sort the results by path, one directory level after the other, or by a time of the file
    #[arg(long, value_enum, value_name = "KEY", overrides_with = "sortr")]
    sort: Option<SortKey>,
    /// --sort, in descending order
    #[arg(long, value_enum, value_name = "KEY")]
    sortr: Option<SortKey>,
    #[command(flatten)]
    output: OutputFlags,
    /// Search binary files as text
    #[arg(short = 'a', long)]
    text: bool,
    #[command(flatten)]
    listing: ListFlags,
    #[command(flatten)]
    scope: Scope,
}

#[derive(clap::Args)]
struct CaseFlags {
    /// Case-insensitive search
    #[arg(short = 'i', long, overrides_with_all = ["smart_case", "case_sensitive"])]
    ignore_case: bool,
    /// Case-insensitive unless the pattern has an uppercase letter
    #[arg(short = 'S', long, overrides_with_all = ["ignore_case", "case_sensitive"])]
    smart_case: bool,
    /// Case-sensitive search (the default)
    #[arg(short = 's', id = "case_sensitive", long = "case-sensitive")]
    _case_sensitive: bool,
}

#[derive(clap::Args)]
struct MatchFlags {
    /// Match only at word boundaries
    #[arg(short = 'w', long)]
    word_regexp: bool,
    /// Match only whole lines
    #[arg(short = 'x', long, overrides_with = "word_regexp")]
    line_regexp: bool,
    /// Print the lines that do not match
    #[arg(short = 'v', long)]
    invert_match: bool,
}

#[derive(clap::Args)]
struct LineBreaks {
    /// Treat `\r\n` as a line break: `$` matches before it
    #[arg(long)]
    crlf: bool,
    /// Let a match span several lines
    #[arg(short = 'U', long)]
    multiline: bool,
    /// With -U, let `.` match a line break
    #[arg(long)]
    multiline_dotall: bool,
}

#[derive(clap::Args)]
struct SummaryFlags {
    /// Print only the paths that have a match
    #[arg(short = 'l', long, overrides_with_all = ["count", "json", "count_matches", "files"])]
    files_with_matches: bool,
    /// Print only the paths that have no match
    #[arg(long, overrides_with_all = ["files_with_matches", "count", "json", "count_matches", "files"])]
    files_without_match: bool,
    /// Print the number of matching lines per file, with -o the number of matches
    #[arg(short = 'c', long, overrides_with_all = ["files_with_matches", "json", "count_matches", "files"])]
    count: bool,
}

#[derive(clap::Args)]
struct LineOutput {
    /// Print line numbers (the default)
    #[arg(short = 'n', id = "line_number", long = "line-number")]
    _line_number: bool,
    /// Do not print line numbers
    #[arg(short = 'N', long, overrides_with = "line_number")]
    no_line_number: bool,
    /// Print the column of the first match
    #[arg(long)]
    column: bool,
}

#[derive(clap::Args)]
struct PathOutput {
    /// Print the byte offset of each line, with -o of each match
    #[arg(short = 'b', long)]
    byte_offset: bool,
    /// Print the path with each match (the default, except for one file as the only argument)
    #[arg(short = 'H', long)]
    with_filename: bool,
    /// Do not print the path with each match
    #[arg(short = 'I', long, overrides_with = "with_filename")]
    no_filename: bool,
}

#[derive(clap::Args)]
struct Headings {
    /// Print the path once, above the matches of its file (the default on a terminal)
    #[arg(long)]
    heading: bool,
    /// Print the path on each line
    #[arg(long, overrides_with = "heading")]
    no_heading: bool,
    /// Print a line for each match, with its line and column number
    #[arg(long)]
    vimgrep: bool,
}

#[derive(clap::Args)]
struct DisplayFlags {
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
}

#[derive(clap::Args)]
struct MessageFlags {
    /// Print nothing; the exit code tells whether there is a match
    #[arg(short = 'q', long)]
    quiet: bool,
    /// Do not print an error for a file that cannot be read
    #[arg(long)]
    no_messages: bool,
    /// Has no effect: the output of each file is printed at once
    #[arg(id = "line_buffered", long = "line-buffered")]
    _line_buffered: bool,
}

#[derive(clap::Args)]
struct OutputFlags {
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
}

#[derive(clap::Args)]
struct ListFlags {
    /// Print the number of matches per file
    #[arg(long, overrides_with_all = ["files_with_matches", "count", "json", "files"])]
    count_matches: bool,
    /// Print the files that would be searched, and search nothing
    #[arg(long, overrides_with_all = ["files_with_matches", "count", "json", "count_matches"])]
    files: bool,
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

/// Exit codes follow ripgrep: 0 = match, 1 = no match, 2 = an error on the way, which counts less than a match with `-q`.
pub fn run(args: &GrepArgs) -> Result<ExitCode> {
    trace("start");
    SILENT.store(args.messages.no_messages, Ordering::Relaxed);
    let (patterns, paths) = split_patterns_and_paths(args)?;
    if paths.iter().any(|path| path == "-") {
        bail!("stdin is not supported");
    }
    let found = if args.listing.files {
        list_files(args, &paths)?
    } else if args.output.max_count == Some(0) {
        false // ripgrep does not even look at the paths
    } else {
        search(args, &patterns, &paths)?
    };
    if FAILED.load(Ordering::Relaxed) && !(found && args.messages.quiet) {
        report("the result is not complete");
        return Ok(ExitCode::from(2));
    }
    Ok(ExitCode::from(u8::from(!found)))
}

fn search(args: &GrepArgs, patterns: &[String], paths: &[PathBuf]) -> Result<bool> {
    // These search past a NUL byte, where the index did not look.
    let past_nul = args.lines.multiline || args.text || args.scope.unrestricted >= 3;
    let sees_ends = sees_file_ends(args, patterns);
    // Named files are searched whatever the index says, so it is not even opened.
    let only_files = !paths.is_empty() && paths.iter().all(|path| path.is_file());
    // What ripgrep prints for both depends on how much it holds in memory.
    let sees_size = args.matching.invert_match && args.output.max_count.is_some();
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
    let with_path = args.paths.with_filename || !args.paths.no_filename && (args.headings.vimgrep || !is_one_file);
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

#[cfg(test)]
mod tests {
    #[test]
    fn count_newlines() {
        let text: Vec<u8> = (0..1000).map(|i| if i % 7 < 5 { b'\n' } else { b'x' }).collect();
        for len in 0..text.len() {
            let expected = memchr::memchr_iter(b'\n', &text[..len]).count() as u64;
            assert_eq!(super::worker::count_newlines(&text[..len]), expected);
        }
    }

    #[test]
    fn without_captures() {
        for (pattern, expected) in [
            (r"(a(b)|[(]\()(?:c)(?P<n>d)(?i)é(e)+", r"(?:a(?:b)|[(]\()(?:c)(?P<n>d)(?i)é(?:e)+"),
            ("(?x) ( a # (b)\n )", "(?x) (?: a # (b)\n )"),
            ("not a (pattern", "not a (pattern"),
        ] {
            assert_eq!(super::pattern::without_captures(pattern), expected);
        }
    }
}
