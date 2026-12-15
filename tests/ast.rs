//! The literal prefilter and the index must not change a result: every query of `tests/fixtures/ast/queries.jsonl` gives
//! the same output with them and without. `expected_matches` is the count from ast-grep 0.51.3 on the same tree.

use std::path::Path;
use std::process::{Command, Output};
use std::time::{Duration, SystemTime};

use serde_json::Value;

fn copy(from: &Path, to: &Path) {
    std::fs::create_dir_all(to).expect("create a directory");
    for entry in std::fs::read_dir(from).expect("read a directory").map(|e| e.expect("read an entry")) {
        let target = to.join(entry.file_name());
        if entry.path().is_dir() {
            copy(&entry.path(), &target);
        } else {
            write(&target, &std::fs::read(entry.path()).expect("read a file"));
        }
    }
}

fn write(path: &Path, content: &[u8]) {
    std::fs::write(path, content).expect("write a file");
}

/// The index does not trust what changed just before the build, so everything gets an old time.
fn age(path: &Path) {
    if path.is_dir() {
        for entry in std::fs::read_dir(path).expect("read a directory") {
            age(&entry.expect("read an entry").path());
        }
    }
    let file = std::fs::File::open(path).expect("open a path");
    file.set_modified(SystemTime::now() - Duration::from_hours(1)).expect("set the time");
}

#[test]
fn prefilter_and_index_do_not_change_the_result() {
    let fixtures = Path::new(env!("CARGO_MANIFEST_DIR")).join("tests/fixtures/ast");
    let work = Path::new(env!("CARGO_TARGET_TMPDIR")).join(format!("ast-{}", std::process::id()));
    let tree = work.join("tree");
    copy(&fixtures.join("tree"), &tree);
    std::fs::create_dir(tree.join(".git")).expect("mark the root of the index");
    // ast-grep reads a hidden file when a language is given, but no file in a hidden directory and no ignored file.
    write(&tree.join(".gitignore"), b".secret.ts\n");
    std::fs::create_dir(tree.join("src/.cache")).expect("create a directory");
    for name in [".root.ts", "src/.config.ts", "src/.secret.ts", "src/.cache/inside.ts"] {
        write(&tree.join(name), b"throw new Error(\"effect\"); console.log(1);\n");
    }
    // Files that an editor or git would not keep as they are.
    let nul = b"const before = 1;\0 Effect.runPromiseExit(after_nul); throw new Error(\"effect\");";
    write(&tree.join("src/nul.ts"), nul);
    write(&tree.join("src/crlf.ts"), b"import { a } from \"effect\";\r\nthrow new Error(\"crlf\");\r\nawait x;\r\n");
    write(&tree.join("src/bom.ts"), b"\xef\xbb\xbfimport { a } from \"effect\";\n");
    write(&tree.join("src/latin1.ts"), b"throw new Error(\"\xff latin1\");\n");
    write(&tree.join("src/empty.ts"), b"");
    write(&tree.join("src/nul_string.ts"), b"import { a } from \"effect\0\n\";\n");
    write(&tree.join("src/no_newline.ts"), b"export const last = \"effect\"");

    age(&tree);
    // The change time cannot be set; the index waits out one tick of the clock.
    std::thread::sleep(Duration::from_millis(50));

    let ng = |args: &[&str], env: &str| -> Output {
        let mut command = Command::new(env!("CARGO_BIN_EXE_ng"));
        command
            .args(args)
            .current_dir(&tree)
            .env("NG_INDEX_DIR", work.join("index"))
            .env("NG_AUTO_INDEX", "0")
            .env(env, "1");
        command.output().expect("run ng")
    };
    assert!(ng(&["index"], "NG_TRACE").status.success());
    let traced = ng(&["ast", "-l", "ts", "-p", "Effect"], "NG_TRACE");
    assert!(String::from_utf8_lossy(&traced.stderr).contains("candidates"), "the index is not used");

    // `ng grep` takes its files from the same place.
    let lines = |output: Output| {
        let mut lines: Vec<_> = output.stdout.split(|&b| b == b'\n').map(<[u8]>::to_vec).collect();
        lines.sort();
        lines
    };
    let grep = ["grep", "-l", "-t", "ts", "throw new Error"];
    let walked = lines(ng(&grep, "NG_NO_INDEX"));
    assert!(walked.contains(&b"src/.config.ts".to_vec()));
    assert_eq!(lines(ng(&grep, "NG_WITH_INDEX")), walked);

    let queries = std::fs::read_to_string(fixtures.join("queries.jsonl")).expect("read the queries");
    for query in queries.lines().map(|line| serde_json::from_str::<Value>(line).expect(line)) {
        let mut args = vec!["ast"];
        if let Some(rule) = query["rule"].as_str() {
            args.extend(["scan", "--inline-rules", rule]);
        } else {
            args.extend(["run", "-p", query["pattern"].as_str().expect("a pattern or a rule")]);
            args.extend(query["lang"].as_str().into_iter().flat_map(|lang| ["-l", lang]));
        }
        args.push("--json=stream");
        let reference = ng(&args, "NG_NO_PREFILTER");
        let matches = reference.stdout.split_inclusive(|&b| b == b'\n').count();
        assert_eq!(Some(matches as u64), query["expected_matches"].as_u64(), "{query}");
        for env in ["NG_NO_INDEX", "NG_WITH_INDEX"] {
            let got = ng(&args, env);
            assert_eq!(got.status, reference.status, "{env} {query}");
            assert!(got.stdout == reference.stdout, "{env} {query}");
        }
    }
    std::fs::remove_dir_all(&work).expect("remove the test tree");
}
