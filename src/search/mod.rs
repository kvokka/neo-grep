//! `ng search`: ranked search by meaning. The specification is experiments/017-consolidation/README.md, and for the
//! ranking of files experiments/024-one-recipe/README.md too.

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
mod tokens;
mod vector;
mod vocab;
mod walk;
mod words;

use std::fmt::Write as _;
use std::io::{self, Write as _};
use std::mem::ManuallyDrop;
use std::path::{Path, PathBuf};

use anyhow::{Context, ensure};
use clap::Args;

use crate::scope::trace;
use index::{Index, Kept};
use rank::{Hit, Query};
use segment::Chunk;
use walk::Rules;

/// Search scopes that a server keeps at hand. Each takes about 10 MB for ten thousand files.
const MAX_KEPT: usize = 3;

/// What `resident` keeps between two calls, the most recently used scope last.
#[derive(Default)]
pub struct Resident(Vec<(Rules, Kept)>);

#[derive(Args)]
pub struct SearchArgs {
    /// What to look for: a question, keywords or a symbol name
    query: String,
    /// Names that the answer probably has, as you guess them: types, functions, fields, APIs, settings, messages
    #[arg(long, allow_hyphen_values = true, default_value = "", hide_default_value = true)]
    names: String,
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
    let query = Query::new(&args.query).with_names(&args.names);
    let in_memory = || answer(&Index::in_memory(&rules)?, &query, args);
    let out = if std::env::var_os("NG_NO_INDEX").is_some() {
        in_memory()
    } else {
        // Not freed: the process is about to end.
        let mut kept = ManuallyDrop::new(Kept::default());
        match Index::with_stored(
            &rules,
            &mut kept,
            |segment| query.warm_up(segment),
            |index| answer(index, &query, args),
        ) {
            Ok(Some(out)) => Ok(out),
            // No index, or not a sound one: do the work here, then have the index ready for the next query.
            missing => {
                if let Err(err) = missing {
                    eprintln!("ng: the semantic index is not used: {err}");
                }
                let out = in_memory();
                if out.is_ok() {
                    rules.spawn_build();
                }
                out
            }
        }
    };
    let out = out.with_context(shown)?;
    io::stdout().write_all(out.as_bytes())?;
    Ok(!out.is_empty())
}

/// What `run` prints, from the index on disk. `None` when that is not all it takes: `run` has the fallbacks, and the errors
/// to report.
pub fn resident(args: &SearchArgs, Resident(kept): &mut Resident) -> Option<String> {
    if args.query.trim().is_empty() || std::env::var_os("NG_NO_INDEX").is_some() {
        return None;
    }
    trace("start");
    let rules = Rules::new(&args.path.canonicalize().ok()?, args.hidden);
    let query = Query::new(&args.query).with_names(&args.names);
    let known = kept.iter().position(|(known, _)| *known == rules);
    let (rules, mut last) = known.map_or_else(|| (rules, Kept::default()), |at| kept.remove(at));
    let out =
        Index::with_stored(&rules, &mut last, |segment| query.warm_up(segment), |index| answer(index, &query, args))
            .ok()??;
    if kept.len() == MAX_KEPT {
        kept.remove(0);
    }
    kept.push((rules, last));
    Some(out)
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
            let _ = writeln!(out, "{gap}{}:{start}-{end}", file.path);
            let text = index::text(&index.root, file, &chunk)?;
            for (number, line) in (start..).zip(text.trim_end().lines()) {
                let _ = writeln!(out, "{number}: {line}");
            }
        }
    }
    Ok(out)
}

/// Builds the index of `dir`, and returns its path. The caller holds the lock of the repository and has built its text
/// index.
pub fn build(dir: &Path, hidden: bool) -> io::Result<PathBuf> {
    store::build(&Rules::new(dir, hidden))
}
