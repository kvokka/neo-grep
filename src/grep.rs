//! Exact search without an index. It runs ripgrep's own library crates, so the results match ripgrep.

use std::io::{IsTerminal, Write};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};

use anyhow::{Context, Result, bail};
use grep_printer::{JSON, Standard, StandardBuilder, Summary, SummaryBuilder, SummaryKind};
use grep_regex::{RegexMatcher, RegexMatcherBuilder};
use grep_searcher::{BinaryDetection, Searcher, SearcherBuilder};
use ignore::WalkState;
use termcolor::{Buffer, BufferWriter, ColorChoice};

use crate::litquery::{self, LitQuery};
use crate::scope::{Scope, par_targets, trace};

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
    let matcher = build_matcher(args, &patterns)?;
    // ripgrep prints no path when the only target is one file.
    let with_path = !(paths.len() == 1 && paths[0].is_file());
    let color = if std::io::stdout().is_terminal() { ColorChoice::Auto } else { ColorChoice::Never };
    let mut writer = BufferWriter::stdout(color);
    if args.context.unwrap_or(args.before_context.max(args.after_context)) > 0 {
        writer.separator(Some(b"--".to_vec()));
    }
    trace("setup");
    // `--text` searches past NUL bytes, where the index did not look.
    let targets = if args.text { None } else { args.scope.indexed(&paths, &prefilter(args, &patterns))? };
    if let Some(targets) = targets {
        let init = || Worker::new(args, &matcher, writer.buffer(), true);
        let outputs = par_targets(args.scope.threads(), &targets, init, |worker, target| {
            let buffer = worker.search(Path::new(&target.path), Path::new(&target.path), true);
            (!buffer.is_empty()).then(|| std::mem::replace(buffer, writer.buffer()))
        });
        trace("search");
        for buffer in &outputs {
            if writer.print(buffer).is_err() {
                break; // stdout is closed
            }
        }
        trace("print");
        return Ok(!outputs.is_empty());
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
