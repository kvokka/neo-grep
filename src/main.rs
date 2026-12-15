//! `ng`: code search for AI agents.

mod grep;
mod index;
mod litquery;
mod scope;

use std::process::ExitCode;

use clap::{Parser, Subcommand};

#[derive(Parser)]
#[command(name = "ng", version, about)]
struct Cli {
    #[command(subcommand)]
    command: Command,
}

#[derive(Subcommand)]
enum Command {
    /// Exact search: regex or literal, same results as ripgrep
    Grep(Box<grep::GrepArgs>),
    /// Build or rebuild the index of the repository around the current directory
    Index,
}

fn main() -> ExitCode {
    let result = match Cli::parse().command {
        Command::Grep(args) => grep::run(&args),
        Command::Index => build_index(),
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
    if index::build(&root, &path)? {
        eprintln!("ng: index written to {}", path.display());
    } else {
        eprintln!("ng: another process is building the index");
    }
    Ok(true)
}
