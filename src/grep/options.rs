//! Interpret the combinations of ripgrep flags used by the matcher, workers and printer.

use std::cmp::Reverse;
use std::fs::Metadata;
use std::io::{self, IsTerminal};
use std::path::Path;
use std::time::SystemTime;

use grep_printer::{ColorSpecs, SummaryKind, default_color_specs};
use termcolor::ColorChoice;

use super::{GrepArgs, SortKey, When};

impl GrepArgs {
    pub(super) fn context(&self) -> (usize, usize) {
        let side = |side: Option<usize>| side.or(self.output.context).unwrap_or(0);
        (side(self.output.before_context), side(self.output.after_context))
    }

    /// The kind of summary to print, or `None` to print matches.
    pub(super) fn summary(&self) -> Option<SummaryKind> {
        let kind = if self.summary.files_with_matches {
            Some(SummaryKind::PathWithMatch)
        } else if self.summary.files_without_match {
            Some(SummaryKind::PathWithoutMatch)
        } else if self.listing.count_matches && !self.matching.invert_match || self.summary.count && self.only_matching
        {
            Some(SummaryKind::CountMatches)
        } else {
            (self.summary.count || self.listing.count_matches).then_some(SummaryKind::Count)
        };
        match kind {
            Some(SummaryKind::PathWithoutMatch) if self.messages.quiet => Some(SummaryKind::QuietWithoutMatch),
            _ if self.messages.quiet => Some(SummaryKind::QuietWithMatch),
            kind => kind,
        }
    }

    /// Counting line breaks costs time, and a summary does not show them.
    pub(super) fn has_line_numbers(&self) -> bool {
        !self.numbers.no_line_number && self.summary().is_none()
    }

    pub(super) fn has_heading(&self) -> bool {
        !self.headings.vimgrep && !self.headings.no_heading && (self.headings.heading || io::stdout().is_terminal())
    }

    pub(super) fn line_limit(&self) -> Option<u64> {
        self.display.max_columns.filter(|&limit| limit > 0)
    }

    pub(super) fn color_choice(&self) -> ColorChoice {
        match self.color {
            When::Never => ColorChoice::Never,
            When::Auto if !io::stdout().is_terminal() => ColorChoice::Never,
            When::Auto => ColorChoice::Auto,
            When::Always => ColorChoice::Always,
            When::Ansi => ColorChoice::AlwaysAnsi,
        }
    }

    pub(super) fn color_specs(&self) -> ColorSpecs {
        ColorSpecs::new(&[default_color_specs(), self.colors.clone()].concat())
    }

    /// Whether `--sort` or `--sortr` decides the order.
    pub(super) fn is_sorted(&self) -> bool {
        self.sort.or(self.sortr).is_some_and(|key| key != SortKey::None)
    }

    /// Puts `files` into the order of `--sort modified` and the like. Files with the same time stay as they are.
    /// Returns whether a time decides the order.
    pub(super) fn sort_by_time<T>(&self, files: &mut [T], path: impl Fn(&T) -> &Path) -> bool {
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
    pub(super) fn stops_at_match(&self) -> bool {
        self.summary.files_with_matches || self.messages.quiet
    }

    /// Whether `Output::print_piece` can format the results. It does so by hand, for the plain output modes only.
    pub(super) fn is_plain(&self) -> bool {
        !(self.output.json || self.numbers.column || self.headings.vimgrep || self.paths.byte_offset)
            && !(self.summary.files_without_match || self.lines.multiline || self.lines.crlf)
            && !((self.only_matching || self.listing.count_matches) && self.matching.invert_match)
            && !(self.only_matching && self.line_limit().is_some())
            && !(self.display.trim || self.output.passthru || self.display.max_columns_preview || self.has_heading())
            && self.replace.is_none()
            && self.output.max_count.is_none()
            && self.context() == (0, 0)
            && self.color_choice() == ColorChoice::Never
    }
}
