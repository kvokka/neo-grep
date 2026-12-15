//! Exact search without an index. It runs ripgrep's own library crates, so the results match ripgrep.

use std::io::IsTerminal;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, Ordering};

use anyhow::{Context, Result, bail};
use grep_printer::{JSON, Standard, StandardBuilder, Summary, SummaryBuilder, SummaryKind};
use grep_regex::{RegexMatcher, RegexMatcherBuilder};
use grep_searcher::{BinaryDetection, Searcher, SearcherBuilder};
use ignore::overrides::OverrideBuilder;
use ignore::types::TypesBuilder;
use ignore::{WalkBuilder, WalkParallel, WalkState};
use termcolor::{Buffer, BufferWriter, ColorChoice};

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
    /// Search only files of this type (e.g. ts, rust, md)
    #[arg(short = 't', long = "type")]
    types: Vec<String>,
    /// Skip files of this type
    #[arg(short = 'T', long = "type-not")]
    types_not: Vec<String>,
    /// Include or exclude (with a leading `!`) paths by glob
    #[arg(short = 'g', long = "glob")]
    globs: Vec<String>,
    /// Search hidden files
    #[arg(short = '.', long)]
    hidden: bool,
    /// Do not respect ignore files
    #[arg(long)]
    no_ignore: bool,
    /// -u = --no-ignore, -uu adds --hidden, -uuu adds binary files
    #[arg(short = 'u', long, action = clap::ArgAction::Count)]
    unrestricted: u8,
    /// Search binary files as text
    #[arg(short = 'a', long)]
    text: bool,
    /// Worker threads (default: number of cores, at most 12)
    #[arg(short = 'j', long)]
    threads: Option<usize>,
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
        } else if args.files_with_matches || args.count {
            let kind = if args.count { SummaryKind::Count } else { SummaryKind::PathWithMatch };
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

/// Returns whether anything found.
pub fn run(args: &GrepArgs) -> Result<bool> {
    let (patterns, paths) = split_patterns_and_paths(args)?;
    let matcher = build_matcher(args, &patterns)?;
    // ripgrep prints no path when the only target is one file.
    let with_path = !(paths.len() == 1 && paths[0].is_file());
    let color = if std::io::stdout().is_terminal() { ColorChoice::Auto } else { ColorChoice::Never };
    let writer = BufferWriter::stdout(color);
    let found = AtomicBool::new(false);

    build_walker(args, &paths)?.run(|| {
        let mut searcher = build_searcher(args);
        let mut printer = Printer::new(args, writer.buffer(), with_path);
        let (matcher, writer, found) = (&matcher, &writer, &found);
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
            let shown = path.strip_prefix("./").unwrap_or(path);
            printer.buffer().clear();
            if let Err(err) = printer.search(&mut searcher, matcher, path, shown) {
                eprintln!("ng: {}: {err}", shown.display());
            }
            if !printer.buffer().is_empty() {
                found.store(true, Ordering::Relaxed);
                if writer.print(printer.buffer()).is_err() {
                    return WalkState::Quit; // stdout is closed
                }
            }
            WalkState::Continue
        })
    });
    Ok(found.load(Ordering::Relaxed))
}

fn split_patterns_and_paths(args: &GrepArgs) -> Result<(Vec<String>, Vec<PathBuf>)> {
    let mut rest = args.args.iter();
    let patterns = if args.regexps.is_empty() {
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
    let binary =
        if args.text || args.unrestricted >= 3 { BinaryDetection::none() } else { BinaryDetection::quit(b'\x00') };
    SearcherBuilder::new()
        .line_number(!args.no_line_number)
        .multi_line(args.multiline)
        .binary_detection(binary)
        .before_context(args.context.unwrap_or(args.before_context))
        .after_context(args.context.unwrap_or(args.after_context))
        .max_matches(args.max_count)
        .build()
}

fn build_walker(args: &GrepArgs, paths: &[PathBuf]) -> Result<WalkParallel> {
    let mut builder = WalkBuilder::new(&paths[0]);
    for path in &paths[1..] {
        builder.add(path);
    }
    let threads = args.threads.unwrap_or_else(|| std::thread::available_parallelism().map_or(1, |n| n.get().min(12)));
    let respect_ignore = !(args.no_ignore || args.unrestricted >= 1);
    builder
        .threads(threads)
        .hidden(!(args.hidden || args.unrestricted >= 2))
        .parents(respect_ignore)
        .ignore(respect_ignore)
        .git_ignore(respect_ignore)
        .git_global(respect_ignore)
        .git_exclude(respect_ignore);

    if !args.types.is_empty() || !args.types_not.is_empty() {
        let mut types = TypesBuilder::new();
        types.add_defaults();
        for name in &args.types {
            types.select(name);
        }
        for name in &args.types_not {
            types.negate(name);
        }
        builder.types(types.build().context("unknown file type")?);
    }
    if !args.globs.is_empty() {
        let mut overrides = OverrideBuilder::new(std::env::current_dir()?);
        for glob in &args.globs {
            overrides.add(glob)?;
        }
        builder.overrides(overrides.build()?);
    }
    if let Some(missing) = paths.iter().find(|p| !p.exists()) {
        bail!("path does not exist: {}", missing.display());
    }
    Ok(builder.build_parallel())
}
