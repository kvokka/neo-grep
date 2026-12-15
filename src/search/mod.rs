//! `ng search`: ranked search by meaning. experiments/017-consolidation/README.md is the specification.

mod chunk;
mod encode;
mod index;
mod lang;
#[cfg(test)]
mod parity;
mod rank;
mod recipe;
mod segment;
mod shimmer;
mod stem;
mod store;
mod syntax;
mod vocab;
mod walk;
mod words;

use std::fmt::Write as _;
use std::io::{self, Write as _};
use std::path::{Path, PathBuf};

use anyhow::{Context, ensure};
use clap::Args;

use crate::index::spawn_build;
use crate::scope::trace;
use index::Index;
use rank::{Hit, Query};
use segment::Chunk;
use walk::Rules;

#[derive(Args)]
pub struct SearchArgs {
    /// What to look for: a question, keywords or a symbol name
    #[arg(allow_hyphen_values = true)]
    query: String,
    /// Directory to search
    #[arg(default_value = ".")]
    path: PathBuf,
    /// Number of results
    #[arg(short, default_value_t = 5)]
    k: usize,
    /// Search all hidden directories too, not only the ones with settings like `.github`
    #[arg(long)]
    hidden: bool,
    /// Print one JSON object per result: path, `start_line`, `end_line`, score
    #[arg(long)]
    json: bool,
}

pub fn run(args: &SearchArgs) -> anyhow::Result<bool> {
    ensure!(!args.query.trim().is_empty(), "the query is empty");
    trace("start");
    let shown = || args.path.display().to_string();
    let root = args.path.canonicalize().with_context(shown)?;
    let rules = Rules::new(&root, args.hidden);
    let query = Query::new(&args.query);
    let in_memory = || answer(&Index::in_memory(&rules)?, &query, args);
    let out = if std::env::var_os("NG_NO_INDEX").is_some() {
        in_memory()
    } else {
        match Index::with_stored(&rules, |index| answer(index, &query, args)) {
            Ok(Some(out)) => Ok(out),
            // No index, or not a sound one: do the work here, then have the index ready for the next query.
            missing => {
                if let Err(err) = missing {
                    eprintln!("ng: the semantic index is not used: {err}");
                }
                let out = in_memory();
                if out.is_ok() && (!args.hidden || store::request(&rules).is_ok()) {
                    spawn_build(&rules.repo, Some(&root));
                }
                out
            }
        }
    };
    let out = out.with_context(shown)?;
    io::stdout().write_all(out.as_bytes())?;
    Ok(!out.is_empty())
}

/// What the search prints. Complete before anything is printed: an error on the way means that all of it is wrong.
fn answer(index: &Index, query: &Query, args: &SearchArgs) -> io::Result<String> {
    let mut out = String::new();
    for (i, Hit { file, chunk, score }) in rank::search(index, query, args.k)?.into_iter().enumerate() {
        let file = &index.files[file];
        let Chunk { start_line: start, end_line: end, .. } = chunk;
        if args.json {
            let path = serde_json::to_string(&file.path)?;
            let _ = writeln!(out, r#"{{"path":{path},"start_line":{start},"end_line":{end},"score":{score}}}"#);
        } else {
            let gap = if i > 0 { "\n" } else { "" };
            let text = index::text(&index.root, file, &chunk)?;
            let _ = writeln!(out, "{gap}{}:{start}-{end}\n{}", file.path, text.trim_end());
        }
    }
    Ok(out)
}

/// Builds the index of `dir`, and returns its path. The caller holds the lock of the repository and has built its text
/// index.
pub fn build(dir: &Path) -> io::Result<PathBuf> {
    let hidden = Rules::new(dir, true);
    if store::is_requested(&hidden) {
        store::build(&hidden)?;
    }
    store::build(&Rules::new(dir, false))
}
