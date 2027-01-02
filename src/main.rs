//! `ng`: code search for AI agents.

mod ast;
mod astquery;
mod grep;
mod index;
mod litquery;
mod mcp;
#[cfg(test)]
mod reference;
mod scope;
mod search;

use std::path::PathBuf;
use std::process::ExitCode;

use anyhow::Context as _;
use clap::error::{ContextKind, ContextValue, ErrorKind};
use clap::{Args, Parser, Subcommand, ValueEnum};

use crate::index::Part;

#[derive(Parser)]
#[command(name = "ng", version, about, args_override_self = true)]
struct Cli {
    #[command(subcommand)]
    command: Command,
}

#[derive(Subcommand)]
enum Command {
    /// Find lines by regular expression or literal text
    #[command(after_help = "Find every mention of a payment.\n\n    ng grep -F charge shop.rs")]
    Grep(Box<grep::GrepArgs>),
    /// Match code by syntax or YAML rules
    #[command(after_help = "Find the checkout name in Rust code.\n\n    ng ast -l rust -p checkout shop.rs")]
    Ast(Box<ast::AstArgs>),
    /// Build text and semantic indexes for a directory
    #[command(after_help = "Build both indexes here.\n\n    ng index .")]
    Index(IndexArgs),
    /// Rank passages by question, keywords or symbol name
    #[command(after_help = "Rank passages about payments.\n\n    ng search payment .")]
    Search(search::SearchArgs),
    /// Serve three search tools over the Model Context Protocol
    #[command(after_help = "Serve a local client over standard input and output.\n\n    ng mcp")]
    Mcp,
}

#[derive(Args)]
struct IndexArgs {
    /// Directory that `ng search` will search (default: the repository around the current directory). Keeps the index for
    /// `ng grep` while that is good enough
    dir: Option<PathBuf>,
    /// Build only this index
    #[arg(long)]
    only: Option<Only>,
    /// Build what `--hidden` needs: for `ng grep` and `ng ast` in addition to the usual index, for `ng search` instead of
    /// it
    #[arg(long)]
    hidden: bool,
    /// Build what `-u` and `--no-ignore` need, in addition to the usual index
    #[arg(long)]
    no_ignore: bool,
}

#[derive(Clone, Copy, PartialEq, ValueEnum)]
enum Only {
    Text,
    Semantic,
}

fn main() -> ExitCode {
    let cli = Cli::try_parse().unwrap_or_else(|err| {
        let _ = err.print();
        if err.kind() == ErrorKind::UnknownArgument
            && let Some(ContextValue::String(flag)) = err.get(ContextKind::InvalidArg)
            && let Some(reason) = why_unsupported(&std::env::args().nth(1).unwrap_or_default(), flag)
        {
            eprintln!("\nng: {reason}");
        }
        std::process::exit(err.exit_code())
    });
    // glibc asks for a huge page for the heap of each thread, at least on aarch64: 2 MB for a few hundred bytes. The flag
    // goes to child processes too, and a build of the index is faster without it.
    #[cfg(target_os = "linux")]
    let _ = nix::sys::prctl::set_thp_disable(matches!(cli.command, Command::Grep(_) | Command::Ast(_)));
    let result = match cli.command {
        Command::Grep(args) => return grep::run(&args).unwrap_or_else(|err| fail(&err)),
        Command::Ast(args) => return ast::run(&args),
        Command::Index(args) => build_index(&args),
        Command::Search(args) => search::run(&args),
        Command::Mcp => mcp::run(),
    };
    // Exit codes follow grep: 0 = match, 1 = no match, 2 = error.
    match result {
        Ok(true) => ExitCode::SUCCESS,
        Ok(false) => ExitCode::from(1),
        Err(err) => fail(&err),
    }
}

/// For the flags of ripgrep and ast-grep that are left out on purpose.
fn why_unsupported(command: &str, flag: &str) -> Option<&'static str> {
    match (command, flag) {
        ("grep", "--stats") => {
            Some("no --stats: the index answers without reading every file, so there is nothing to count")
        }
        ("grep", "-P" | "--pcre2" | "--engine" | "--auto-hybrid-regex") => {
            Some("no PCRE2: look-around and backreferences are not supported")
        }
        ("ast", "-r" | "--rewrite" | "-U" | "--update-all" | "-i" | "--interactive") => {
            Some("ng only searches and never changes a file: use ast-grep itself to rewrite code")
        }
        _ => None,
    }
}

fn fail(err: &anyhow::Error) -> ExitCode {
    eprintln!("ng: {err:#}");
    ExitCode::from(2)
}

fn build_index(args: &IndexArgs) -> anyhow::Result<bool> {
    let dir = match &args.dir {
        Some(dir) => dir.canonicalize().with_context(|| dir.display().to_string())?,
        None => index::find_root(&std::env::current_dir()?),
    };
    let root = index::find_root(&dir);
    let path = index::index_path(&root);
    let fails = || format!("cannot lock indexes for {}", root.display());
    let build_text = args.only != Some(Only::Semantic);
    let Some(_locks) = index::lock(&root, &path, build_text).with_context(fails)? else {
        eprintln!("ng: another process is building the index");
        return Ok(true);
    };
    let mut failures = Vec::new();
    let (mut hidden, mut ignored) = (args.hidden, args.no_ignore);
    if build_text {
        let keeps_text = args.dir.is_some() && index::is_current(&root, &path);
        // Some ignore rules are relative to the current directory. The index is the answer for the root.
        std::env::set_current_dir(&root)?;
        let (hidden_at, ignored_at) = (index::hidden_path(&path), index::ignored_path(&path));
        if keeps_text {
            // A query that meets damage asks for a build, but does not say of what.
            hidden |= index::is_damaged(&root, &hidden_at, Part::Hidden);
            ignored |= !index::is_refused(&path) && index::is_damaged(&root, &ignored_at, Part::Ignored);
        } else {
            // Where `--hidden` was used once it will be again, and the old one does not fit a new index. The same for `-u`.
            hidden |= hidden_at.exists();
            ignored |= ignored_at.exists();
            match index::build(&root, &path) {
                Ok(()) => eprintln!("ng: index written to {}", path.display()),
                Err(err) => failures.push(format!("cannot build text index {}: {err}", path.display())),
            }
        }
        // The ignored index also uses the hidden index to find skipped directories.
        for (requested, name, target, build) in [
            (hidden, "hidden", hidden_at, index::build_hidden as fn(&_, &_) -> _),
            (ignored, "ignored", ignored_at, index::build_ignored),
        ] {
            if !requested {
                continue;
            }
            if failures.is_empty() {
                match build(&root, &path) {
                    Ok(()) => eprintln!("ng: {name} index written to {}", target.display()),
                    Err(err) => failures.push(format!("cannot build {name} index {}: {err}", target.display())),
                }
            } else {
                failures.push(format!("skipped {name} index after an earlier failure"));
            }
        }
    }
    if args.only != Some(Only::Text) {
        match search::build(&dir, args.hidden) {
            Ok(path) => eprintln!("ng: semantic index written to {}", path.display()),
            Err(err) => failures.push(format!("cannot build semantic index for {}: {err}", dir.display())),
        }
    }
    anyhow::ensure!(failures.is_empty(), "{}", failures.join("\nng: "));
    Ok(true)
}
