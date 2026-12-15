//! `ng search`: ranked search by meaning. A port of semble 0.9.1 (experiments/001-semble has the specification).

mod chunk;
mod index;
mod model;
#[cfg(test)]
#[allow(dead_code)]
mod next;
#[cfg(test)]
mod parity;
mod query;
mod rank;
mod store;
mod vocab;
mod walk;

use std::fmt::Write as _;
use std::io::{self, Write as _};
use std::path::{Path, PathBuf};

use anyhow::{Context, ensure};
use clap::Args;

use crate::index::{find_root, spawn_build};
use crate::scope::trace;
use index::Index;
use query::Query;
use walk::Rules;

#[derive(Args)]
pub struct SearchArgs {
    /// What to look for: a question, keywords or a symbol name
    query: String,
    /// Directory to search
    #[arg(default_value = ".")]
    path: PathBuf,
    /// Number of results
    #[arg(short, default_value_t = 5)]
    k: usize,
    /// Print one JSON object per result: path, `start_line`, `end_line`, score
    #[arg(long)]
    json: bool,
}

pub fn run(args: &SearchArgs) -> anyhow::Result<bool> {
    ensure!(!args.query.trim().is_empty(), "the query is empty");
    trace("start");
    let shown = || args.path.display().to_string();
    let root = args.path.canonicalize().with_context(shown)?;
    let rules = Rules::new(&root, &std::env::current_dir()?);
    let query = Query::new(&args.query);
    let in_memory = || answer(&Index::in_memory(&rules)?, &query, args);
    let out = if std::env::var_os("NG_NO_INDEX").is_some() {
        in_memory()
    } else {
        match Index::load(&rules, &query).and_then(|index| {
            // Not freed: the process is about to end, and that would take a tenth of its time.
            let index = index.map(std::mem::ManuallyDrop::new);
            index.map(|index| answer(&index, &query, args)).transpose()
        }) {
            Ok(Some(out)) => Ok(out),
            // No index, or not a sound one: do the work here, then have the index ready for the next query.
            missing => {
                if let Err(err) = missing {
                    eprintln!("ng: the semantic index is not used: {err}");
                }
                let out = in_memory();
                if out.is_ok() {
                    spawn_build(&find_root(&root), Some(&root));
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
    for (i, (chunk, score)) in query::search(index, query, args.k)?.into_iter().enumerate() {
        let path = index.path(chunk);
        let index::Chunk { start_line: start, end_line: end, .. } = index.chunk(chunk);
        if args.json {
            let path = serde_json::to_string(path)?;
            let _ = writeln!(out, r#"{{"path":{path},"start_line":{start},"end_line":{end},"score":{score}}}"#);
        } else {
            let gap = if i > 0 { "\n" } else { "" };
            let _ = writeln!(out, "{gap}{path}:{start}-{end}\n{}", index.text(chunk).trim_end());
        }
    }
    index.check()?;
    Ok(out)
}

/// Builds the semantic index of `dir` as a search from `cwd` sees it, and returns its path. The caller holds the lock of
/// the repository and has built its text index.
pub fn build(dir: &Path, cwd: &Path) -> io::Result<PathBuf> {
    store::build(&Rules::new(dir, cwd))
}
