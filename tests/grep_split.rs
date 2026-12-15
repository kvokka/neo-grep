//! A big file is searched in pieces on all cores. The output must not depend on that.

use std::fmt::Write as _;
use std::path::Path;
use std::process::Command;

fn ng(root: &Path, env: &[(&str, &str)], args: &[&str]) -> String {
    let out = Command::new(env!("CARGO_BIN_EXE_ng"))
        .current_dir(root)
        .env("NG_INDEX_DIR", root.join(".idx"))
        .envs(env.iter().copied())
        .args(args)
        .output()
        .unwrap();
    assert!(out.status.code().is_some_and(|code| code < 2), "{}", String::from_utf8_lossy(&out.stderr));
    String::from_utf8_lossy(&out.stdout).into_owned()
}

#[test]
fn split_search_prints_what_whole_file_search_prints() {
    let root = std::env::temp_dir().join(format!("ng-split-test-{}", std::process::id()));
    let _ = std::fs::remove_dir_all(&root);
    std::fs::create_dir_all(root.join("src")).unwrap();
    // About 3 MB of lines; a needle now and then, also at piece edges whatever the piece size is.
    let mut text = String::new();
    for i in 0..60_000 {
        let needle = if i % 97 == 0 { "needle Service" } else { "hay" };
        writeln!(text, "line {i} with some {needle} padding to make it long enough {}", i * 7919).unwrap();
    }
    std::fs::write(root.join("src/big.txt"), &text).unwrap();
    std::fs::write(root.join("src/crlf-no-final-newline.txt"), text.replace('\n', "\r\n") + "last needle line")
        .unwrap();
    std::fs::write(root.join("src/bom.txt"), format!("\u{feff}needle first\n{text}")).unwrap();
    std::fs::write(
        root.join("src/nul-inside.txt"),
        format!("{}\0{}", &text[..text.len() / 2], &text[text.len() / 2..]),
    )
    .unwrap();
    std::fs::write(root.join("src/small.txt"), "a needle here\n").unwrap();
    ng(&root, &[], &["index"]);

    for args in [
        &["grep", "needle"][..],
        &["grep", "-N", "needle"],
        &["grep", "-c", "needle"],
        &["grep", "-l", "needle"],
        &["grep", "-i", "NEEDLE SERVICE"],
        &["grep", r"^line \d+0 with"],
        &["grep", "-w", "first"],
        &["grep", "absent-everywhere"],
        &["grep", "-C1", "line 97 "],
        &["grep", "-o", "need[a-z]+"],
    ] {
        let split = ng(&root, &[], args);
        assert_eq!(split, ng(&root, &[("NG_NO_SPLIT", "1")], args), "split differs from whole for {args:?}");
        let mut walked: Vec<_> = ng(&root, &[("NG_NO_INDEX", "1")], args).lines().map(str::to_owned).collect();
        let mut split: Vec<_> = split.lines().map(str::to_owned).collect();
        walked.sort_unstable();
        split.sort_unstable();
        assert_eq!(split, walked, "indexed differs from walked for {args:?}");
    }
    assert!(ng(&root, &[], &["grep", "-c", "needle"]).contains("src/big.txt:619"));
    std::fs::remove_dir_all(root).unwrap();
}
