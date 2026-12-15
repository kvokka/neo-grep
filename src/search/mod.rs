//! `ng search`: ranked search by meaning. A port of semble 0.9.1 (experiments/001-semble has the specification).

mod chunk;
mod index;
mod model;
#[cfg(test)]
mod parity;
mod query;
mod rank;
mod vocab;
mod walk;

use std::io::{self, BufWriter, Write};
use std::path::PathBuf;

use anyhow::{Context, ensure};
use clap::Args;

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
    let root = args.path.canonicalize().with_context(|| args.path.display().to_string())?;
    let index = index::build(&root).with_context(|| args.path.display().to_string())?;
    let hits = query::search(&index, &args.query, args.k);
    let mut out = BufWriter::new(io::stdout().lock());
    for (i, (chunk, score)) in hits.iter().enumerate() {
        let chunk = &index.chunks[*chunk as usize];
        let path = &index.files[chunk.file as usize].path;
        let (start, end) = (chunk.start_line, chunk.end_line);
        if args.json {
            let path = serde_json::to_string(path)?;
            writeln!(out, r#"{{"path":{path},"start_line":{start},"end_line":{end},"score":{score}}}"#)?;
        } else {
            let gap = if i > 0 { "\n" } else { "" };
            writeln!(out, "{gap}{path}:{start}-{end}\n{}", index.text(chunk).trim_end())?;
        }
    }
    out.flush()?;
    Ok(!hits.is_empty())
}
