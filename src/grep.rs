//! Exact search without an index. It runs ripgrep's own library crates, so the results match ripgrep.

use std::io::IsTerminal;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};

use anyhow::{Context, Result, bail};
use grep_printer::{JSON, Standard, StandardBuilder, Summary, SummaryBuilder, SummaryKind};
use grep_regex::{RegexMatcher, RegexMatcherBuilder};
use grep_searcher::{BinaryDetection, Searcher, SearcherBuilder};
use ignore::overrides::{Override, OverrideBuilder};
use ignore::types::{Types, TypesBuilder};
use ignore::{WalkBuilder, WalkParallel, WalkState};
use termcolor::{Buffer, BufferWriter, ColorChoice};

use crate::index::{self, Index};
use crate::litquery::{self, LitQuery};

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
    let (patterns, paths) = split_patterns_and_paths(args)?;
    let matcher = build_matcher(args, &patterns)?;
    // ripgrep prints no path when the only target is one file.
    let with_path = !(paths.len() == 1 && paths[0].is_file());
    let color = if std::io::stdout().is_terminal() { ColorChoice::Auto } else { ColorChoice::Never };
    let writer = BufferWriter::stdout(color);
    if let Some(missing) = paths.iter().find(|p| !p.exists()) {
        bail!("path does not exist: {}", missing.display());
    }
    if let Some(targets) = indexed_targets(args, &patterns, &paths)? {
        return Ok(search_targets(args, &matcher, &writer, &targets));
    }

    let found = AtomicBool::new(false);
    build_walker(args, &paths)?.run(|| {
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
    Ok(found.load(Ordering::Relaxed))
}

/// Searches the given files on all cores and prints the results in the order of `targets`.
fn search_targets(args: &GrepArgs, matcher: &RegexMatcher, writer: &BufferWriter, targets: &[String]) -> bool {
    let next = AtomicUsize::new(0);
    // A thread costs more to start than a handful of small files costs to search.
    let threads = thread_count(args).min(targets.len() / 16 + 1);
    let mut outputs: Vec<(usize, Buffer)> = std::thread::scope(|scope| {
        let next = &next;
        let workers: Vec<_> = (0..threads)
            .map(|_| {
                scope.spawn(move || {
                    let mut worker = Worker::new(args, matcher, writer.buffer(), true);
                    let mut outputs = Vec::new();
                    loop {
                        let order = next.fetch_add(1, Ordering::Relaxed);
                        let Some(target) = targets.get(order) else { break };
                        let buffer = worker.search(Path::new(target), Path::new(target), true);
                        if !buffer.is_empty() {
                            outputs.push((order, std::mem::replace(buffer, writer.buffer())));
                        }
                    }
                    outputs
                })
            })
            .collect();
        workers.into_iter().flat_map(|w| w.join().expect("search worker panicked")).collect()
    });
    outputs.sort_unstable_by_key(|(order, _)| *order);
    for (_, buffer) in &outputs {
        if writer.print(buffer).is_err() {
            break; // stdout is closed
        }
    }
    !outputs.is_empty()
}

/// The files that the index says can match, relative to the current directory and sorted. `None` when the
/// index cannot answer this query; the caller then walks the tree as ripgrep does.
fn indexed_targets(args: &GrepArgs, patterns: &[String], paths: &[PathBuf]) -> Result<Option<Vec<String>>> {
    // The index holds what the default filters select.
    if args.hidden || args.no_ignore || args.unrestricted > 0 || args.text || std::env::var_os("NG_NO_INDEX").is_some()
    {
        return Ok(None);
    }
    let cwd = std::env::current_dir()?;
    let root = index::find_root(&cwd);
    let Some(base) = cwd.strip_prefix(&root).ok().and_then(Path::to_str) else { return Ok(None) };
    // Directories below the current one, as path prefixes. An explicit file is searched even when it is
    // ignored, which the index cannot know, so that goes the ripgrep way too.
    let mut prefixes = Vec::new();
    for path in paths {
        let Some(text) = path.to_str().filter(|t| !path.is_absolute() && !t.contains("..") && path.is_dir()) else {
            return Ok(None);
        };
        prefixes.push(text.trim_start_matches("./").trim_end_matches('/'));
    }
    let Some(index) = Index::open(&root, &index::index_path(&root))? else { return Ok(None) };
    let Some(delta) = index.delta() else { return Ok(None) };

    let ids: Vec<u32> = match index.candidates(&prefilter(args, patterns))? {
        Some(mut ids) => {
            ids.extend(index.always());
            ids.extend(&delta.stale);
            ids.sort_unstable();
            ids.dedup();
            ids
        }
        None => index.all().collect(),
    };
    let (types, overrides) = (build_types(args)?, build_overrides(args)?);
    let keep = |shown: &str| {
        prefixes.iter().any(|p| p.is_empty() || shown.strip_prefix(p).is_some_and(|rest| rest.starts_with('/')))
            && types.as_ref().is_none_or(|t| !t.matched(shown, false).is_ignore())
            && overrides.as_ref().is_none_or(|o| {
                // The walk tests a glob on each directory on the way down; do the same.
                let mut dirs = Path::new(shown).ancestors().skip(1).filter(|d| !d.as_os_str().is_empty());
                !o.matched(shown, false).is_ignore() && dirs.all(|d| !o.matched(d, true).is_ignore())
            })
    };
    let mut targets: Vec<String> = ids
        .iter()
        .map(|&id| index.files[id as usize].path.as_str())
        .chain(delta.added.iter().map(String::as_str))
        .filter_map(|path| if base.is_empty() { Some(path) } else { path.strip_prefix(base)?.strip_prefix('/') })
        .filter(|shown| keep(shown))
        .map(str::to_owned)
        .collect();
    targets.sort_unstable();
    Ok(Some(targets))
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

fn thread_count(args: &GrepArgs) -> usize {
    args.threads.unwrap_or_else(|| std::thread::available_parallelism().map_or(1, |n| n.get().min(12)))
}

fn build_types(args: &GrepArgs) -> Result<Option<Types>> {
    if args.types.is_empty() && args.types_not.is_empty() {
        return Ok(None);
    }
    let mut types = TypesBuilder::new();
    types.add_defaults();
    for name in &args.types {
        types.select(name);
    }
    for name in &args.types_not {
        types.negate(name);
    }
    Ok(Some(types.build().context("unknown file type")?))
}

fn build_overrides(args: &GrepArgs) -> Result<Option<Override>> {
    if args.globs.is_empty() {
        return Ok(None);
    }
    let mut overrides = OverrideBuilder::new(std::env::current_dir()?);
    for glob in &args.globs {
        overrides.add(glob)?;
    }
    Ok(Some(overrides.build()?))
}

fn build_walker(args: &GrepArgs, paths: &[PathBuf]) -> Result<WalkParallel> {
    let mut builder = WalkBuilder::new(&paths[0]);
    for path in &paths[1..] {
        builder.add(path);
    }
    let respect_ignore = !(args.no_ignore || args.unrestricted >= 1);
    builder
        .threads(thread_count(args))
        .hidden(!(args.hidden || args.unrestricted >= 2))
        .parents(respect_ignore)
        .ignore(respect_ignore)
        .git_ignore(respect_ignore)
        .git_global(respect_ignore)
        .git_exclude(respect_ignore);
    if let Some(types) = build_types(args)? {
        builder.types(types);
    }
    if let Some(overrides) = build_overrides(args)? {
        builder.overrides(overrides);
    }
    Ok(builder.build_parallel())
}
