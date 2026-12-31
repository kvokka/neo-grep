use std::path::PathBuf;

use anyhow::{Context, Result};
use grep_matcher::LineTerminator;
use grep_regex::{RegexMatcher, RegexMatcherBuilder};
use grep_searcher::{BinaryDetection, Searcher, SearcherBuilder};
use regex_syntax::ast::{self, Ast, GroupKind};
use regex_syntax::hir::Look;

use super::GrepArgs;
use crate::litquery::{self, LitQuery};

/// What is known of the patterns.
pub(super) struct Pattern {
    pub(super) matcher: RegexMatcher,
    pub(super) query: LitQuery,
    /// See `sees_file_ends`.
    pub(super) sees_ends: bool,
    /// See `Worker::is_bounded`.
    pub(super) is_bounded: bool,
}

/// A condition that the folded content of every matching file meets, for the index to pick candidates.
pub(super) fn prefilter(args: &GrepArgs, patterns: &[String]) -> LitQuery {
    if args.matching.invert_match || args.summary.files_without_match || args.output.passthru {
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
    let cases: &[bool] = if args.case.smart_case { &[false, true] } else { &[args.case.ignore_case] };
    let mut queries: Vec<_> = cases.iter().flat_map(|&case| patterns.iter().map(move |p| query(p, case))).collect();
    queries.sort_unstable();
    queries.dedup();
    LitQuery::Or(queries)
}

/// How long a match can be in bytes, `None` without a limit.
pub(super) fn longest_match(args: &GrepArgs, patterns: &[String]) -> Option<usize> {
    let longest = |pattern: &String| {
        let pattern = if args.fixed_strings { regex_syntax::escape(pattern) } else { pattern.clone() };
        let mut parser = regex_syntax::ParserBuilder::new();
        // A letter in the other case can be longer.
        parser.utf8(false).multi_line(true).case_insensitive(args.case.ignore_case || args.case.smart_case);
        parser.build().parse(&pattern).ok()?.properties().maximum_len()
    };
    patterns.iter().map(longest).try_fold(0, |max, len| Some(max.max(len?)))
}

/// Whether a pattern tells the start or the end of the file from those of its lines, as `\A`, `\z` and `(?-m)$` do. A
/// piece of the file has both elsewhere.
pub(super) fn sees_file_ends(args: &GrepArgs, patterns: &[String]) -> bool {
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
pub(super) fn split_patterns_and_paths(args: &GrepArgs) -> Result<(Vec<String>, Vec<PathBuf>)> {
    let mut rest = args.args.iter();
    let patterns = if args.listing.files {
        Vec::new()
    } else if args.regexps.is_empty() {
        vec![rest.next().context("no pattern given")?.to_str().context("the pattern is not UTF-8")?.to_owned()]
    } else {
        args.regexps.clone()
    };
    Ok((patterns, rest.map(PathBuf::from).collect()))
}

pub(super) fn build_matcher(args: &GrepArgs, patterns: &[String]) -> Result<RegexMatcher> {
    let mut builder = RegexMatcherBuilder::new();
    builder
        .case_insensitive(args.case.ignore_case)
        .case_smart(args.case.smart_case)
        .word(args.matching.word_regexp)
        .whole_line(args.matching.line_regexp)
        .fixed_strings(args.fixed_strings)
        .multi_line(true);
    if args.lines.multiline {
        builder.dot_matches_new_line(args.lines.multiline_dotall).crlf(args.lines.crlf);
        if args.lines.crlf {
            builder.line_terminator(None);
        }
    } else {
        // Lets the searcher work line by line with no match spanning lines: ripgrep's fast path.
        builder.line_terminator(Some(b'\n'));
        if args.lines.crlf {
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
pub(super) fn without_captures(pattern: &str) -> String {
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
pub(super) fn binary_detection(args: &GrepArgs, is_named: bool) -> BinaryDetection {
    if args.text {
        BinaryDetection::none()
    } else if is_named || args.scope.unrestricted >= 3 {
        BinaryDetection::convert(b'\0')
    } else {
        BinaryDetection::quit(b'\0')
    }
}

pub(super) fn build_searcher(args: &GrepArgs, bom_sniffing: bool) -> Searcher {
    let (before, after) = args.context();
    SearcherBuilder::new()
        .line_number(args.has_line_numbers())
        .line_terminator(if args.lines.crlf { LineTerminator::crlf() } else { LineTerminator::byte(b'\n') })
        .invert_match(args.matching.invert_match)
        .passthru(args.output.passthru)
        .multi_line(args.lines.multiline)
        .binary_detection(binary_detection(args, false))
        .bom_sniffing(bom_sniffing)
        .before_context(before)
        .after_context(after)
        .max_matches(args.output.max_count)
        .build()
}
