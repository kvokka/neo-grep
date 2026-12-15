//! `ng`: code search for AI agents.

mod ast;
mod astquery;
mod grep;
mod index;
mod litquery;
mod scope;
mod search;

use std::process::ExitCode;

use anyhow::Context as _;
use clap::{Parser, Subcommand};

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
    /// Build or rebuild the index of the repository around the current directory
    Index,
    /// Search by meaning: ranked code chunks for a question, keywords or a symbol name
    Search(search::SearchArgs),
}

fn main() -> ExitCode {
    let result = match Cli::parse().command {
        Command::Grep(args) => grep::run(&args),
        Command::Ast(args) => return ast::run(&args),
        Command::Index => build_index(),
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

fn build_index() -> anyhow::Result<bool> {
    let root = index::find_root(&std::env::current_dir()?);
    let path = index::index_path(&root);
    // Some ignore rules are relative to the current directory. The index is the answer for the root.
    std::env::set_current_dir(&root)?;
    let built = index::build(&root, &path);
    if built.with_context(|| format!("no index for {}, searches walk the tree", root.display()))? {
        eprintln!("ng: index written to {}", path.display());
    } else {
        eprintln!("ng: another process is building the index");
    }
    Ok(true)
}
