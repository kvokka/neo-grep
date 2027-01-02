//! The literal prefilter and the index must not change a result: every query of `tests/fixtures/ast/queries.jsonl` gives
//! the same output with them and without. `expected_matches` is the count from ast-grep 0.51.3 on the same tree.

#[path = "common/environment.rs"]
mod environment;

use std::path::Path;
use std::process::Output;
use std::sync::atomic::{AtomicUsize, Ordering};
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

/// The tree that the queries run on, in a new directory `tree` below the returned one, and its index.
fn fixture(name: &str) -> tempfile::TempDir {
    let fixtures = Path::new(FIXTURES);
    let dir = tempfile::Builder::new().prefix(name).tempdir().unwrap();
    let work = dir.path();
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

    // Cut from a header of velox. tree-sitter 0.27.3 repairs it in another way than the 0.27.2 of ast-grep 0.51.3.
    let broken = format!(
        "#define VELOX_TRACE_LIMIT_EXCEEDEDVeloxRuntimeError{:25}\n      ::facebook\\\n      :::kTraceLimitExceeded.c_str(),   \\\n      /*isRetriable*\\__VA_ARGS__)",
        ""
    );
    write(&tree.join("other/broken.h"), broken.as_bytes());

    age(&tree);
    // The change time cannot be set; the index waits out one tick of the clock.
    std::thread::sleep(Duration::from_millis(50));

    assert!(ng(work, &["index"], "NG_TRACE").status.success());
    dir
}

const FIXTURES: &str = concat!(env!("CARGO_MANIFEST_DIR"), "/tests/fixtures/ast");

/// `ng` with the environment variable `env` set to 1.
fn ng(work: &Path, args: &[&str], env: &str) -> Output {
    let mut command = environment::command(env!("CARGO_BIN_EXE_ng"), work);
    command
        .args(args)
        .current_dir(work.join("tree"))
        .env("NG_INDEX_DIR", work.join("index"))
        .env("NG_AUTO_INDEX", "0")
        .env(env, "1");
    command.output().expect("run ng")
}

fn queries() -> Vec<Value> {
    let queries = std::fs::read_to_string(Path::new(FIXTURES).join("queries.jsonl")).expect("read the queries");
    assert!(!queries.trim().is_empty(), "no structural queries in queries.jsonl");
    queries.lines().map(|line| serde_json::from_str(line).expect(line)).collect()
}

/// The arguments of a query, without the output format.
fn arguments(query: &Value) -> Vec<&str> {
    if let Some(rule) = query["rule"].as_str() {
        return vec!["scan", "--inline-rules", rule];
    }
    let pattern = ["run", "-p", query["pattern"].as_str().expect("a pattern or a rule")];
    pattern.into_iter().chain(query["lang"].as_str().into_iter().flat_map(|lang| ["-l", lang])).collect()
}

#[test]
fn prefilter_and_index_do_not_change_the_result() {
    let dir = fixture("ast");
    let work = dir.path();
    let ng = |args: &[&str], env: &str| ng(work, args, env);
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

    for query in queries() {
        let args = [vec!["ast"], arguments(&query), vec!["--json=stream"]].concat();
        let reference = ng(&args, "NG_NO_PREFILTER");
        let matches = reference.stdout.split_inclusive(|&b| b == b'\n').count();
        let mut expected = query["expected_matches"].as_u64().unwrap();
        // The archived counts predate the two Markdown paragraphs matched by ast-grep 0.51.4.
        if matches!(query["id"].as_str(), Some("log-any-language" | "md-meta" | "throw-any-language")) {
            let paragraphs: Vec<_> = serde_json::Deserializer::from_slice(&reference.stdout)
                .into_iter::<Value>()
                .map(Result::unwrap)
                .filter(|row| row["file"] == "other/notes.md")
                .map(|row| row["range"]["start"]["line"].as_u64().unwrap())
                .collect();
            assert_eq!(paragraphs, [2, 4], "{query}");
            expected += 2;
        }
        assert_eq!(matches as u64, expected, "{query}");
        for env in ["NG_NO_INDEX", "NG_WITH_INDEX"] {
            let got = ng(&args, env);
            assert_eq!(got.status, reference.status, "{env} {query}");
            assert!(got.stdout == reference.stdout, "{env} {query}");
        }
    }

    let tree = work.join("tree");
    let absolute = ng(&["ast", "-l", "ts", "-p", "Effect", tree.to_str().unwrap()], "NG_TRACE");
    assert!(String::from_utf8_lossy(&absolute.stderr).contains("candidates"), "the index is not used");

    // With `--hidden` too, which has an index of its own.
    assert!(ng(&["index", "--only", "text", "--hidden"], "NG_TRACE").status.success());
    for query in queries() {
        let args = [vec!["ast"], arguments(&query), vec!["--json=stream", "--hidden"]].concat();
        let (walked, indexed) = (ng(&args, "NG_NO_INDEX"), ng(&args, "NG_WITH_INDEX"));
        assert_eq!(indexed.status, walked.status, "--hidden {query}");
        assert!(indexed.stdout == walked.stdout, "--hidden {query}");
    }
    let found = ng(&["ast", "-l", "ts", "-p", "console.log(1)", "--hidden"], "NG_TRACE");
    assert!(String::from_utf8_lossy(&found.stderr).contains("candidates"), "the index is not used");
    assert!(String::from_utf8_lossy(&found.stdout).contains("src/.cache/inside.ts"));
}

/// Argument lists that `queries.jsonl` has nothing like. A list is split at spaces; `~` stands for a space inside an
/// argument, and `@` for the absolute path of the tree.
const LISTS: &[&str] = &[
    "run -p class~A~{~b~=~1~} --selector public_field_definition -l ts",
    "run -p class~A~{~$B~=~$C~} --selector public_field_definition -l ts",
    "run -p $A($$$) --selector call_expression",
    "run -p foo($A) --selector identifier -l ts",
    "run -p foo($A) --selector arguments -l ts --strictness relaxed",
    "run -p foo --selector no_such_kind -l ts",
    "run -p foo --selector class_body -l ts",
    "run -p foo --selector class_body",
    "run -p foo --strictness nonsense",
    "run -p console.log($A) -l js",
    "run -p console.log($A) -l js web",
    "scan --rule ../one.yml",
    "scan -r ../rules/many.yml",
    "scan -r ../rules/many.yml src",
    "scan -r inside.yml",
    "scan -r src/files.yml",
    "scan -r ../rules/files.yml",
    "scan -r ../broken.yml",
    "scan -r ../one.yml --inline-rules x",
    "run -p console.log($A) @",
    "run -p console.log($A) -l ts @/src",
    "run -p console.log($A) -l js @/web/ @/src",
    "scan -r ../rules/many.yml @/src",
    "scan -r src/files.yml @",
];

const RULES: &[(&str, &str)] = &[
    ("one.yml", "language: ts\nrule: {pattern: throw new Error($A)}\nmessage: found $A\nseverity: error\n"),
    (
        "rules/many.yml",
        "language: ts\nrule: {kind: import_statement}\n---\nid: named\nlanguage: ts\nrule: {pattern: await $A}\n---\n\
         language: py\nrule: {pattern: print($A)}\nseverity: off\n---\nlanguage: js\nrule: {pattern: $A($$$)}\n",
    ),
    ("tree/inside.yml", "id: inside\nlanguage: ts\nrule: {kind: class_declaration}\nfiles: [src/**]\n"),
    ("tree/src/files.yml", "id: files\nlanguage: ts\nrule: {pattern: $A($$$)}\nfiles: [calls.ts]\n"),
    ("rules/files.yml", "id: far\nlanguage: ts\nrule: {pattern: $A($$$)}\nignores: [src/calls.ts]\n"),
    ("broken.yml", "id: broken\nlanguage: ts\nrule: {pattern: [}\n"),
];

/// What a run printed, in any order of files, and its exit code.
fn records(output: &Output) -> (Vec<String>, Option<i32>) {
    let mut lines: Vec<String> = String::from_utf8_lossy(&output.stdout)
        .lines()
        .map(|line| {
            let Ok(mut record @ Value::Object(_)) = serde_json::from_str(line) else { return line.to_owned() };
            // ast-grep has the metavariables and the labels of a match in another order in every run.
            record.sort_all_objects();
            if let Some(labels) = record.get_mut("labels").and_then(Value::as_array_mut) {
                labels.sort_by_key(Value::to_string);
            }
            record.to_string()
        })
        .collect();
    lines.sort_unstable();
    (lines, output.status.code())
}

#[test]
fn prints_what_ast_grep_prints() {
    let dir = fixture("ast-grep");
    let work = dir.path();
    for (path, rule) in RULES {
        std::fs::create_dir_all(work.join(path).parent().unwrap()).expect("create a directory");
        write(&work.join(path), rule.as_bytes());
    }
    let queries = queries();
    let mut lists: Vec<Vec<String>> = Vec::new();
    let mut add = |args: &[&str], more: &[&str]| {
        lists.push(args.iter().chain(more).map(|arg| (*arg).to_owned()).collect());
    };
    for (query, strictness) in
        queries.iter().zip(["cst", "smart", "ast", "relaxed", "signature", "template"].iter().cycle())
    {
        let args = arguments(query);
        add(&args, &["--json=stream"]);
        if args[0] == "run" {
            for strictness in ["ast", "template", strictness] {
                add(&args, &["--strictness", strictness, "--json=stream"]);
            }
            add(&args, &["-C1", "--json=stream"]);
            add(&args, &["-B2", "-A", "1", "--json=stream"]);
            // Without a context `ng` has a text format of its own. ast-grep loses the line break at the end of a match, and
            // then its line numbers are wrong: the nodes that have one start with `#` here.
            if query["pattern"].as_str().is_some_and(|pattern| pattern.starts_with('#')) {
                continue;
            }
            for context in [["-C", "1"], ["-A", "2"], ["-B", "1"]] {
                add(&args, &context);
            }
        }
    }
    for list in LISTS {
        let tree = work.join("tree");
        let args: Vec<_> =
            list.split(' ').map(|arg| arg.replace('~', " ").replace('@', tree.to_str().unwrap())).collect();
        add(&args.iter().map(String::as_str).collect::<Vec<_>>(), &["--json=stream"]);
    }
    let (next, matched) = (AtomicUsize::new(0), AtomicUsize::new(0));
    std::thread::scope(|scope| {
        for _ in 0..8 {
            scope.spawn(|| {
                while let Some(args) = lists.get(next.fetch_add(1, Ordering::Relaxed)) {
                    let args: Vec<&str> = args.iter().map(String::as_str).collect();
                    let expected =
                        environment::command("ast-grep", work).args(&args).current_dir(work.join("tree")).output();
                    let reference = expected.expect("run ast-grep");
                    let expected = records(&reference);
                    matched.fetch_add(usize::from(!expected.0.is_empty()), Ordering::Relaxed);
                    for env in ["NG_NO_INDEX", "NG_WITH_INDEX"] {
                        let got = ng(work, &[&["ast"], &args[..]].concat(), env);
                        assert_eq!(
                            records(&got),
                            expected,
                            "{args:?} {env}\nng: {}\nast-grep: {}",
                            String::from_utf8_lossy(&got.stderr),
                            String::from_utf8_lossy(&reference.stderr)
                        );
                    }
                }
            });
        }
    });
    eprintln!("{} argument lists, {} with matches", lists.len(), matched.into_inner());
}

/// Byte for byte the line of ast-grep 0.51.3, with its order of the keys.
#[test]
fn a_rule_prints_the_json_of_ast_grep() {
    let dir = tempfile::tempdir().unwrap();
    let work = dir.path();
    std::fs::create_dir_all(work.join("tree")).expect("create a directory");
    write(&work.join("tree/a.cpp"), b"v.push_back(1);\n");
    let rule = r#"{id: r, language: cpp, note: n, message: "found $V", fix: "$V.emplace_back($$$A)", labels: {V: {style: secondary, message: m}}, rule: {pattern: "$V.push_back($$$A)"}}"#;
    let printed = ng(work, &["ast", "scan", "--inline-rules", rule, "--json=stream", "a.cpp"], "NG_NO_INDEX");
    let expected = concat!(
        r#"{"text":"v.push_back(1)","range":{"byteOffset":{"start":0,"end":14},"start":{"line":0,"column":0},"end":{"line":0,"column":14}},"#,
        r#""file":"a.cpp","lines":"v.push_back(1);","charCount":{"leading":0,"trailing":1},"#,
        r#""replacement":"v.emplace_back(1)","replacementOffsets":{"start":0,"end":14},"language":"Cpp","#,
        r#""metaVariables":{"single":{"V":{"text":"v","range":{"byteOffset":{"start":0,"end":1},"start":{"line":0,"column":0},"end":{"line":0,"column":1}}}},"#,
        r#""multi":{"A":[{"text":"1","range":{"byteOffset":{"start":12,"end":13},"start":{"line":0,"column":12},"end":{"line":0,"column":13}}}]},"transformed":{}},"#,
        r#""ruleId":"r","severity":"hint","note":"n","message":"found v","#,
        r#""labels":[{"text":"v","range":{"byteOffset":{"start":0,"end":1},"start":{"line":0,"column":0},"end":{"line":0,"column":1}},"message":"m","style":"secondary"}]}"#,
        "\n"
    );
    assert_eq!(String::from_utf8_lossy(&printed.stdout), expected);
}

#[test]
fn rewriting_is_refused() {
    let dir = tempfile::tempdir().unwrap();
    let tree = dir.path().join("tree");
    std::fs::create_dir(&tree).unwrap();
    let file = tree.join("shop.rs");
    let source = b"fn checkout() { charge(order); }\n";
    write(&file, source);
    let query = ["ast", "-l", "rust", "-p", "charge($A)", "shop.rs"];
    let matched = ng(dir.path(), &query, "NG_NO_INDEX");
    assert!(matched.status.success());
    assert!(String::from_utf8_lossy(&matched.stdout).contains("charge(order)"));

    for flags in [
        &["--rewrite=refund($A)"][..],
        &["--rewrite", "refund($A)"],
        &["-rrefund($A)"],
        &["-r", "refund($A)"],
        &["-U", "-r", "refund($A)"],
        &["--update-all", "--rewrite=refund($A)"],
        &["-i", "-r", "refund($A)"],
        &["--interactive", "--rewrite=refund($A)"],
    ] {
        let output = ng(dir.path(), &[&query[..], flags].concat(), "NG_NO_INDEX");
        assert_eq!(output.status.code(), Some(2), "{flags:?}");
        let diagnostic = String::from_utf8_lossy(&output.stderr);
        let flag = match flags[0] {
            "--rewrite=refund($A)" => "--rewrite",
            "-rrefund($A)" => "-r",
            other => other,
        };
        assert!(diagnostic.contains(&format!("unexpected argument '{flag}'")), "{flags:?}: {diagnostic}");
        assert!(diagnostic.contains("only searches and never changes a file"), "{flags:?}");
        assert_eq!(std::fs::read_dir(&tree).unwrap().count(), 1, "{flags:?}");
        assert!(file.symlink_metadata().unwrap().is_file());
        assert_eq!(std::fs::read(&file).unwrap(), source, "{flags:?}");
    }
}
