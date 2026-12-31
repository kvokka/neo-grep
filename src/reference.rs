//! Validate published examples with the real parser. Only the test build links the exporter.

use std::collections::BTreeSet;
use std::fs;
use std::process::Command;

use clap::{CommandFactory, Parser, error::ErrorKind};
use clap_usage::usage::SpecCommand;

use super::Cli;

fn check_command(spec: &mut SpecCommand, args: &[&str]) {
    let error = Cli::try_parse_from(args.iter().copied().chain(["--help"])).err().unwrap();
    assert_eq!(error.kind(), ErrorKind::DisplayHelp);
    let help = error.to_string();
    let mut section = "";
    let mut flags = BTreeSet::new();
    let mut commands = BTreeSet::new();
    for line in help.lines() {
        if !line.starts_with(' ') && !line.is_empty() {
            section = line;
        } else if section == "Commands:" {
            if let Some(command) = line.split_whitespace().next() {
                commands.insert(command);
            }
        } else if section == "Options:" && line.trim_start().starts_with('-') {
            for word in line.split_whitespace().take_while(|s| s.starts_with('-')) {
                flags.insert(word.split('=').next().unwrap().trim_end_matches(',').trim_end_matches("...").to_owned());
            }
        }
    }
    let expected = spec
        .flags
        .iter()
        .flat_map(|flag| flag.short.iter().map(|s| format!("-{s}")).chain(flag.long.iter().map(|s| format!("--{s}"))));
    assert_eq!(flags, expected.collect(), "{args:?}");
    assert_eq!(commands, spec.subcommands.keys().map(String::as_str).collect(), "{args:?}");
    for (name, child) in &mut spec.subcommands {
        // Clap mirrors the entire command tree below its built-in help command.
        if name == "help" {
            child.subcommands.clear();
            child.after_help = Some(format!("Show the available commands.\n\n    {} help", args.join(" ")));
        } else {
            check_command(child, &[args, &[name.as_str()]].concat());
        }
    }
}

#[test]
fn command_reference() {
    let mut cli = Cli::command();
    cli.build();
    let mut spec = clap_usage::spec(&mut cli, "ng");
    check_command(&mut spec.cmd, &["ng"]);
    if let Some(path) = std::env::var_os("NG_REFERENCE_DIR") {
        let out = std::path::PathBuf::from(path);
        fs::write(out.join("ng.kdl"), spec.to_string()).unwrap();
        fs::write(out.join("tools.json"), serde_json::to_vec(&crate::mcp::schemas()).unwrap()).unwrap();
    }
}

#[test]
fn examples_parse() {
    let home = tempfile::tempdir().unwrap();
    let output = Command::new("python")
        .env_clear()
        .env("PATH", std::env::var_os("PATH").unwrap())
        .env("HOME", home.path())
        .args(["-B", "docs/reference.py", "examples"])
        .output()
        .unwrap();
    assert!(output.status.success(), "{}", String::from_utf8_lossy(&output.stderr));
    let mut examples: Vec<(bool, Vec<String>)> = serde_json::from_slice(&output.stdout).unwrap();
    assert_ne!(examples.len(), 0, "no examples in README.md or docs");
    let mut cli = Cli::command();
    cli.build();
    for cmd in cli.get_subcommands().chain(cli.get_subcommands().flat_map(clap::Command::get_subcommands)) {
        if let Some(help) = cmd.get_after_help() {
            let help = help.to_string();
            let (_, example) = help.split_once("\n    ng ").unwrap();
            examples
                .push((false, std::iter::once("ng").chain(example.split_whitespace()).map(str::to_owned).collect()));
        }
    }
    for (inline, args) in examples {
        if let Err(error) = Cli::try_parse_from(&args) {
            assert!(
                matches!(error.kind(), ErrorKind::DisplayHelp | ErrorKind::DisplayVersion)
                    || inline && error.kind() == ErrorKind::MissingRequiredArgument,
                "{args:?}: {error}"
            );
        }
    }
}
