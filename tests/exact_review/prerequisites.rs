//! A blocked assertion must fail the test that needed it.

use std::fs;
use std::io::{ErrorKind, Result};
use std::os::unix::fs::PermissionsExt;
use std::process::Command;

pub(super) const TERMINAL: &str = "Install util-linux script on PATH with -qec support and allow a pseudo-terminal";

pub(super) fn denied<T>(result: Result<T>) {
    assert_eq!(
        result.err().map(|e| e.kind()),
        Some(ErrorKind::PermissionDenied),
        "Run as an unprivileged user on a filesystem that enforces mode 000"
    );
}

#[test]
#[should_panic(expected = "Run as an unprivileged user")]
fn a_readable_directory_blocks_the_check() {
    denied(fs::read_dir(tempfile::tempdir().unwrap().path()));
}

#[test]
#[should_panic(expected = "Run as an unprivileged user")]
fn a_readable_file_blocks_the_check() {
    denied(fs::read(tempfile::NamedTempFile::new().unwrap().path()));
}

#[test]
fn a_missing_or_broken_terminal_fails_the_test() {
    let dir = tempfile::tempdir().unwrap();
    let helper = dir.path().join("script");
    for body in [
        None,
        Some(""),
        Some("#!/bin/sh\nexit 2"),
        Some("#!/bin/sh\nexit 0"),
        Some("#!/bin/sh\nprintf 'a\\n1:needle\\n\\nb\\n1:needle\\n'"),
        Some("#!/bin/sh\nprintf 'tty\\na\\n1:needle\\n\\nb\\n1:needle\\n'\nexit 1"),
    ] {
        if let Some(script) = body {
            fs::write(&helper, script).unwrap();
            if !script.is_empty() {
                fs::set_permissions(&helper, fs::Permissions::from_mode(0o700)).unwrap();
            }
        }
        let result = Command::new(std::env::current_exe().unwrap())
            .env("PATH_FOR_TESTS", dir.path())
            .args(["--exact", "finding_21_headings_on_a_terminal"])
            .output()
            .unwrap();
        assert!(!result.status.success());
        let log = String::from_utf8_lossy(&result.stdout);
        assert!(log.contains(TERMINAL), "{log}");
    }
}
