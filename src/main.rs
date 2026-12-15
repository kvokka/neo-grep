//! `ng`: code search for AI agents.

mod grep;
// Wired into `ng grep` in the next change.
#[allow(dead_code)]
mod litquery;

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
}

fn main() -> ExitCode {
    let result = match Cli::parse().command {
        Command::Grep(args) => grep::run(&args),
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
