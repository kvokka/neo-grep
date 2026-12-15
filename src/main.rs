//! `ng`: code search for AI agents.

mod ast;
mod astquery;
mod grep;
mod index;
mod litquery;
mod scope;
mod search;

use std::path::PathBuf;
use std::process::ExitCode;

use anyhow::Context as _;
use clap::{Args, Parser, Subcommand, ValueEnum};

#[derive(Parser)]
#[command(name = "ng", version, about, args_override_self = true)]
struct Cli {
    #[command(subcommand)]
    command: Command,
}

#[derive(Subcommand)]
enum Command {
    /// Exact search: regex or literal, same results as ripgrep
    Grep(Box<grep::GrepArgs>),
    /// Structural search: code patterns and rules, same results as ast-grep
    Ast(Box<ast::AstArgs>),
    /// Build or rebuild the indexes of a repository: for `ng grep`, and for `ng search`
    Index(IndexArgs),
    /// Search by meaning: ranked code chunks for a question, keywords or a symbol name
    Search(search::SearchArgs),
}

#[derive(Args)]
struct IndexArgs {
    /// Directory that `ng search` will search (default: the repository around the current directory). Keeps the index for
    /// `ng grep` while that is good enough
    dir: Option<PathBuf>,
    /// Build only this index
    #[arg(long)]
    only: Option<Only>,
    /// Build what `ng search --hidden` uses instead of what `ng search` uses
    #[arg(long)]
    hidden: bool,
}

#[derive(Clone, Copy, PartialEq, ValueEnum)]
enum Only {
    Text,
    Semantic,
}

fn main() -> ExitCode {
    let result = match Cli::parse().command {
        Command::Grep(args) => grep::run(&args),
        Command::Ast(args) => return ast::run(&args),
        Command::Index(args) => build_index(&args),
        Command::Search(args) => search::run(&args),
    };
    // Exit codes follow grep: 0 = match, 1 = no match, 2 = error.
    match result {
        Ok(true) => ExitCode::SUCCESS,
        Ok(false) => ExitCode::from(1),
        Err(err) => {
            eprintln!("ng: {err:#}");
            ExitCode::from(2)
        }
    }
}

fn build_index(args: &IndexArgs) -> anyhow::Result<bool> {
    let dir = match &args.dir {
        Some(dir) => dir.canonicalize().with_context(|| dir.display().to_string())?,
        None => index::find_root(&std::env::current_dir()?),
    };
    let root = index::find_root(&dir);
    let path = index::index_path(&root);
    let fails = || format!("no index for {}, searches walk the tree", root.display());
    let Some(_lock) = index::lock(&path).with_context(fails)? else {
        eprintln!("ng: another process is building the index");
        return Ok(true);
    };
    let mut text = Ok(());
    let keeps_text = args.dir.is_some() && index::is_current(&root, &path);
    if args.only != Some(Only::Semantic) && !keeps_text {
        // Some ignore rules are relative to the current directory. The index is the answer for the root.
        std::env::set_current_dir(&root)?;
        text = index::build(&root, &path);
        if text.is_ok() {
            eprintln!("ng: index written to {}", path.display());
        }
    }
    if args.hidden && args.only != Some(Only::Semantic) && text.is_ok() {
        text = index::build_hidden(&root, &path);
    }
    // It works without a text index too, only slower.
    if args.only != Some(Only::Text) {
        let path =
            search::build(&dir, args.hidden).with_context(|| format!("no semantic index for {}", dir.display()))?;
        eprintln!("ng: semantic index written to {}", path.display());
    }
    text.with_context(fails)?;
    Ok(true)
}
