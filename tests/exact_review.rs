//! One test per finding of experiments/014-exact-path-review, with the output of ripgrep 16 written out. The ones with
//! `review_2` are from experiments/046-astra-review-2.

pub mod common;
#[path = "exact_review/prerequisites.rs"]
mod prerequisites;
#[path = "exact_review/review_2.rs"]
mod review_2;

use std::fs;
use std::os::unix::ffi::OsStrExt;
use std::os::unix::fs::{PermissionsExt, symlink};

use common::{Fixture, Output, set_old};

/// Runs `args` from the index, from the index without splitting big files, and by a walk.
#[track_caller]
fn check_in(fixture: &Fixture, cwd: &str, args: &[&str], code: i32, expected: &[&str]) -> bool {
    let mut indexed = false;
    let mut expected = expected.to_vec();
    expected.sort_unstable();
    let same = |output: &Output, what: &str| {
        let lines: Vec<_> = output.lines.iter().map(|line| line.strip_suffix("\\n").unwrap_or(line)).collect();
        assert_eq!((&lines, output.code), (&expected, Some(code)), "{args:?} in {cwd:?}: {what}");
    };
    for env in [&[][..], &[("NG_NO_SPLIT", "1")], &[("NG_NO_INDEX", "1")]] {
        let run = fixture.ng_in(cwd, args, env);
        same(&run.output, &format!("{env:?}\n{}", run.stderr));
        indexed |= run.indexed;
    }
    // The written expectation must not be wrong itself.
    same(&fixture.rg_in(cwd, args), "ripgrep");
    indexed
}

/// The index must give this answer.
#[track_caller]
fn check(fixture: &Fixture, args: &[&str], expected: &[&str]) {
    assert!(check_in(fixture, "", args, i32::from(expected.is_empty()), expected), "{args:?} went to the walk");
}

/// The index must step back, and the walk gives this answer.
#[track_caller]
fn check_walked(fixture: &Fixture, args: &[&str], expected: &[&str]) {
    assert!(!check_in(fixture, "", args, i32::from(expected.is_empty()), expected), "{args:?} used the index");
}

#[test]
fn finding_01_smart_case_with_class_operators() {
    let f = Fixture::new("f01");
    f.write("f", "abc\n").write("g", "ABC\n").index();
    check(&f, &["-S", "[a--A]bc"], &["f:1:abc"]);
    check(&f, &["-S", "-e", "[a--A]bc", "-e", "xyz"], &["f:1:abc"]);
    check(&f, &["-S", "[a&&[^A]]bc"], &["f:1:abc"]);
    check(&f, &["-S", "abc"], &["f:1:abc", "g:1:ABC"]);
}

#[test]
fn finding_02_multiline_match_after_a_nul_byte() {
    let f = Fixture::new("f02");
    f.write("f", [&b"x".repeat(300_000)[..], b"\n\0\nneedle\nend\n"].concat()).index();
    check(&f, &["-U", r"needle\nend"], &["f:3:needle", "f:4:end"]);
    check(&f, &["-U", "--multiline-dotall", "needle.*end"], &["f:3:needle", "f:4:end"]);
}

#[test]
fn finding_03_piece_that_starts_like_a_byte_order_mark() {
    let f = Fixture::new("f03");
    let big = |bytes: &[u8]| {
        let mut content = [&b"x".repeat((256 << 10) - 1)[..], b"\n", bytes, b"needle\n"].concat();
        content.resize(1 << 20, b'x');
        content
    };
    f.write("utf16", big(b"\xff\xfe")).write("utf8", big(b"\xef\xbb\xbf")).index();
    check(&f, &["needle"], &[r"utf16:2:\xff\xfeneedle", r"utf8:2:\xef\xbb\xbfneedle"]);
    check(&f, &["^needle"], &[]);
}

#[test]
fn finding_04_zero_threads() {
    let f = Fixture::new("f04");
    f.write("f", "abc\n").index();
    check(&f, &["-j0", "abc"], &["f:1:abc"]);
}

#[test]
fn finding_05_spelling_of_a_root() {
    let f = Fixture::new("f05");
    f.write("src/sub/f", "needle\n").index();
    check(&f, &["needle", "."], &["./src/sub/f:1:needle"]);
    check(&f, &["needle", "./"], &["./src/sub/f:1:needle"]);
    check(&f, &["needle", "./src"], &["./src/sub/f:1:needle"]);
    check(&f, &["needle", "src/"], &["src/sub/f:1:needle"]);
    check(&f, &["--files", "."], &["./src/sub/f"]);
    check_walked(&f, &["needle", "src/."], &["src/./sub/f:1:needle"]);
    check_walked(&f, &["needle", "src//sub"], &["src//sub/f:1:needle"]);
    check_walked(&f, &["needle", "src", "src/sub"], &["src/sub/f:1:needle", "src/sub/f:1:needle"]);
}

#[test]
fn finding_06_roots_that_the_default_walk_skips() {
    let f = Fixture::new("f06");
    f.write("skip/f", "needle\n")
        .write(".secret/f", "needle\n")
        .write("src/f", "needle\n")
        .write(".ignore", "skip/\n")
        .write("keep", "abc\n");
    fs::create_dir(f.root.join(".git")).unwrap();
    symlink("src", f.root.join("sy")).unwrap();
    f.index();
    check_walked(&f, &["needle", "skip"], &["skip/f:1:needle"]);
    check_walked(&f, &["needle", ".secret"], &[".secret/f:1:needle"]);
    check_walked(&f, &["needle", "sy"], &["sy/f:1:needle"]);
    check(&f, &["-g", "!src/", "needle", "src"], &["src/f:1:needle"]);
    check(&f, &["-g", "!src/", "needle"], &[]);
    assert!(!check_in(&f, "skip", &["needle"], 0, &["f:1:needle"]));
    assert!(check_in(&f, "src", &["needle"], 0, &["f:1:needle"]));
}

#[test]
fn finding_07_types_and_globs_that_widen_the_search() {
    let f = Fixture::new("f07");
    f.write("d/f.rs", "needle\n")
        .write(".h.rs", "needle\n")
        .write("b.txt", "needle\n")
        .write(".ignore", "d/f.rs\nout/\n");
    f.write("out/f.rs", "needle\n").index();
    check(&f, &["needle"], &["b.txt:1:needle"]);
    check(&f, &["-g", "d/*.rs", "needle"], &["d/f.rs:1:needle"]);
    check(&f, &["-t", "rust", "needle"], &[".h.rs:1:needle"]);
    check(&f, &["-t", "rust", "-g", "*.txt", "needle"], &["b.txt:1:needle"]);
    check(&f, &["-g", "*.rs", "needle"], &[".h.rs:1:needle", "d/f.rs:1:needle"]);
    check(&f, &["-g", "out", "-g", "f.rs", "needle"], &["d/f.rs:1:needle", "out/f.rs:1:needle"]);
    check(&f, &["-g", "out/**", "-g", "out", "needle", "."], &["./out/f.rs:1:needle"]);
    // The index does not know what is in there, and a walk of all threads is better at much of it.
    for i in 0..1000 {
        f.write(&format!("out/{i}/f.rs"), "");
    }
    check_walked(&f, &["-g", "out", "-g", "f.rs", "needle"], &["d/f.rs:1:needle", "out/f.rs:1:needle"]);
}

#[test]
fn finding_08_rgignore() {
    let f = Fixture::new("f08");
    f.write("f", "needle\n").write("keep", "abc\n").write(".rgignore", "f\n").index();
    check(&f, &["needle"], &[]);
    check_walked(&f, &["-u", "needle"], &["f:1:needle"]);
}

/// Builds the index, changes the tree, and compares the answer.
fn after(name: &str, before: impl Fn(&Fixture), change: impl Fn(&Fixture), args: &[&str], expected: &[&str]) -> bool {
    let f = Fixture::new(name);
    f.write(".git/config", "").write("f", "needle\n").write("keep", "abc\n");
    before(&f);
    f.index();
    change(&f);
    check_in(&f, "", args, i32::from(expected.is_empty()), expected)
}

#[test]
fn finding_09_rule_files_that_appear_and_change() {
    let needle = &["needle"][..];
    for rules in [".gitignore", ".ignore", ".rgignore", ".git/info/exclude", "../.ignore", "../home/.config/git/ignore"]
    {
        let add = |f: &Fixture| {
            f.write(rules, "f\n");
        };
        assert!(!after("f09-add", |_| (), add, needle, &[]), "{rules}");
        let change = |f: &Fixture| {
            f.write(rules, "other\n");
        };
        assert!(!after("f09-change", add, change, needle, &["f:1:needle"]), "{rules}");
        let remove = |f: &Fixture| fs::remove_file(f.root.join(rules)).unwrap();
        assert!(!after("f09-remove", add, remove, needle, &["f:1:needle"]), "{rules}");
    }
    let nested = |f: &Fixture| {
        f.write("d/.git/info/exclude", "g\n").write("d/f", "needle\n");
    };
    let change = |f: &Fixture| {
        f.write("d/.git/info/exclude", "f\n");
    };
    assert!(!after("f09-nested", nested, change, needle, &["f:1:needle"]));
    let ignored = |f: &Fixture| {
        f.write(".gitignore", "f\n").write("d/sub/f", "needle\n");
    };
    let boundary = |f: &Fixture| fs::create_dir(f.root.join("d/.git")).unwrap();
    assert!(!after("f09-boundary", ignored, boundary, needle, &["d/sub/f:1:needle"]));
}

#[test]
fn finding_09_worktree_exclude_file() {
    // A linked worktree: `.git` is a file, and the exclude file is in the main repository.
    for relative in [false, true] {
        let f = Fixture::new("f09-worktree");
        let main = if relative { "..".to_owned() } else { f.root.join("..").display().to_string() };
        f.write("../main/.git/worktrees/w/commondir", "../..\n").write("../main/.git/info/exclude", "f\n");
        f.write(".git", format!("gitdir: {main}/main/.git/worktrees/w\n"));
        f.write("f", "needle\n").write("d/f", "needle\n").write("d/g", "needle\n").index();
        check(&f, &["needle"], &["d/g:1:needle"]);
        // ripgrep resolves the relative path against the current directory, and so misses the rules here.
        let found: &[&str] = if relative { &["f:1:needle", "g:1:needle"] } else { &["g:1:needle"] };
        assert_eq!(check_in(&f, "d", &["needle"], 0, found), !relative);
        f.write("../main/.git/info/exclude", "g\n");
        check_walked(&f, &["needle"], &["d/f:1:needle", "f:1:needle"]);
    }
}

#[test]
fn finding_09_rules_relative_to_the_current_directory() {
    let f = Fixture::new("f09-cwd");
    f.write(".git/config", "").write("f", "needle\n").write("d/f", "needle\n").write("d/g", "abc\n");
    f.write("../home/.config/git/ignore", "/f\n").index();
    check(&f, &["needle"], &["d/f:1:needle"]);
    assert!(!check_in(&f, "d", &["needle"], 1, &[]), "here `/f` is another file");
    f.write("../home/.config/git/ignore", ".claude/worktrees/\n").index();
    assert!(check_in(&f, "d", &["needle"], 0, &["f:1:needle"]), "a rule for what is not here costs nothing");
}

#[test]
fn finding_10_same_size_and_time() {
    let edit = |f: &Fixture| {
        f.write("keep", "new\n");
        set_old(&f.root.join("keep"));
    };
    assert!(after("f10-edit", |_| (), edit, &["new"], &["keep:1:new"]));
    let replace = |f: &Fixture| {
        f.write("../new", "new\n");
        set_old(&f.root.join("../new"));
        fs::rename(f.root.join("../new"), f.root.join("keep")).unwrap();
    };
    assert!(after("f10-replace", |_| (), replace, &["new"], &["keep:1:new"]));
    let directory = |f: &Fixture| {
        f.write("d/f", "abc\n");
    };
    let replace = |f: &Fixture| {
        fs::rename(f.root.join("d"), f.root.join("../old")).unwrap();
        f.write("d/g", "new\n");
        set_old(&f.root.join("d"));
        set_old(&f.root);
    };
    assert!(after("f10-directory", directory, replace, &["new"], &["d/g:1:new"]));
    let rules = |f: &Fixture| {
        f.write(".ignore", "g\n");
    };
    let change = |f: &Fixture| {
        f.write(".ignore", "f\n");
        set_old(&f.root.join(".ignore"));
    };
    assert!(!after("f10-rules", rules, change, &["needle"], &[]));
}

#[test]
fn finding_11_gone_and_retyped_paths() {
    let directory = |f: &Fixture| {
        f.write("d/a", "needle\n");
    };
    let change = |f: &Fixture| {
        fs::remove_file(f.root.join("f")).unwrap();
        fs::rename(f.root.join("d"), f.root.join("moved")).unwrap();
    };
    assert!(after("f11-files", directory, change, &["--files"], &["keep", "moved/a"]));
    assert!(after("f11-grep", directory, change, &["needle"], &["moved/a:1:needle"]));
    let link = |f: &Fixture| {
        fs::rename(f.root.join("f"), f.root.join("../alt")).unwrap();
        symlink("../alt", f.root.join("f")).unwrap();
    };
    assert!(after("f11-link", |_| (), link, &["needle"], &[]));
    let link = |f: &Fixture| {
        fs::rename(f.root.join("d"), f.root.join("../out")).unwrap();
        f.write("../out/new", "needle\n");
        symlink("../out", f.root.join("d")).unwrap();
    };
    assert!(!after("f11-dir-link", directory, link, &["needle"], &["f:1:needle"]));
}

/// `ng index` must refuse, and say so.
#[track_caller]
fn check_refused(f: &Fixture, message: &str) {
    let out = f.command(env!("CARGO_BIN_EXE_ng"), "").arg("index").output().unwrap();
    let stderr = String::from_utf8_lossy(&out.stderr);
    assert!(out.status.code() == Some(2) && stderr.contains(message), "{stderr}");
}

#[test]
fn finding_12_a_build_with_a_hole_is_not_published() {
    let f = Fixture::new("f12");
    f.write("d/f", "needle\n").write("keep", "abc\n");
    let mode = |mode| fs::set_permissions(f.root.join("d"), fs::Permissions::from_mode(mode)).unwrap();
    mode(0o000);
    prerequisites::denied(fs::read_dir(f.root.join("d")));
    check_refused(&f, "Permission denied");
    assert!(!fs::read_dir(f.index_dir()).unwrap().any(|f| f.unwrap().path().extension().is_some_and(|e| e == "idx")));
    assert_eq!(f.ng(&["needle"]).output.code, Some(2), "ripgrep fails on the directory too");
    mode(0o755);
    check_walked(&f, &["needle"], &["d/f:1:needle"]);
    f.index();
    check(&f, &["needle"], &["d/f:1:needle"]);
    mode(0o000);
    prerequisites::denied(fs::read_dir(f.root.join("d")));
    assert_eq!(f.ng(&["needle"]).output.code, Some(2), "the index must not hide the error");
    mode(0o755);
    f.index();
    check(&f, &["needle"], &["d/f:1:needle"]);
}

#[test]
fn finding_13_names_that_are_not_utf8() {
    let f = Fixture::new("f13");
    f.write("keep", "abc\n").index();
    let name = std::ffi::OsStr::from_bytes(b"f\xff");
    fs::write(f.root.join(name), "needle\n").unwrap();
    check_walked(&f, &["needle"], &[r"f\xff:1:needle"]);
    check_walked(&f, &["--files"], &[r"f\xff", "keep"]);
    check_refused(&f, "not UTF-8");
    let out = f.command(env!("CARGO_BIN_EXE_ng"), "").args(["grep", "needle"]).arg(name).output().unwrap();
    assert_eq!(out.stdout, b"1:needle\n");
}

#[test]
fn findings_14_and_20_damaged_postings() {
    let f = Fixture::new("f14");
    f.write("f", "abc").write("g", "xx").index();
    check(&f, &["abc"], &["f:1:abc"]);
    let path = f.index_file();
    let sound = fs::read(&path).unwrap();
    // After the only posting come the first trigram and the checksum of the only dictionary block, and its only entry.
    let (head, tail) = sound.split_at(sound.len() - 12 - 20);
    let (posting, head) = head.split_last().unwrap();
    assert_eq!(*posting, 0, "the only posting has the id of `f`");
    // The id of the other file, an id that does not exist, and a missing byte.
    for damage in [&[1][..], &[2], &[]] {
        fs::write(&path, [head, damage, tail].concat()).unwrap();
        check_walked(&f, &["abc"], &["f:1:abc"]);
        assert!(f.ng(&["abc"]).stderr.contains("ng: the index is not used: "));
    }
}

#[test]
fn finding_15_binary_files() {
    let f = Fixture::new("f15");
    f.write("f", "a\0needle\n").write("t", "abc\n").index();
    let message = r#"binary file matches (found \"\\0\" byte around offset 1)"#;
    check_walked(&f, &["needle", "f"], &[message]);
    check_walked(&f, &["-uuu", "needle"], &[&format!("f: {message}")]);
    check_walked(&f, &["-l", "needle", "f"], &["f"]);
    check(&f, &["-a", "needle"], &[r"f:1:a\x00needle"]);
    check(&f, &["needle"], &[]);
    assert!(check_in(&f, "", &[r"\x00|abc"], 2, &[]), "ripgrep refuses a pattern with a NUL byte");
    check(&f, &["-a", r"\x00|abc"], &[r"f:1:a\x00needle", "t:1:abc"]);
}

#[test]
fn finding_16_order_of_flags() {
    let f = Fixture::new("f16");
    f.write("f", "abc abc\n").index();
    check(&f, &["-iS", "ABC"], &[]);
    check(&f, &["-Si", "ABC"], &["f:1:abc abc"]);
    check(&f, &["-cl", "abc"], &["f"]);
    check(&f, &["-lc", "abc"], &["f:1"]);
    check(&f, &["--count-matches", "-c", "abc"], &["f:1"]);
    check(&f, &["-oc", "abc"], &["f:2"]);
    check(&f, &["--json", "-c", "abc"], &["f:1"]);
    let f = Fixture::new("f16-types");
    f.write("a.rs", "needle\n").write("b.txt", "abc\n").index();
    check(&f, &["-T", "rust", "-t", "rust", "needle"], &["a.rs:1:needle"]);
    assert!(check_in(&f, "", &["-t", "rust", "-T", "rust", "abc"], 2, &[]), "no file is left");
}

#[test]
fn finding_17_context() {
    let f = Fixture::new("f17");
    f.write("f", "pre\nabc abc\npost\nnext\n").index();
    check(&f, &["-C1", "-A2", "abc"], &["f-1-pre", "f:2:abc abc", "f-3-post", "f-4-next"]);
    check(&f, &["-C1", "-B0", "abc"], &["f:2:abc abc", "f-3-post"]);
    f.write("g", "abc\n").index();
    check(&f, &["-C1", "-c", "abc"], &["f:1", "g:1"]);
    check(&f, &["-C1", "-l", "abc"], &["f", "g"]);
    check(&f, &["-B0", "-A0", "-C1", "abc"], &["f:2:abc abc", "g:1:abc"]);
    let json = f.ng(&["--json", "-C1", "abc"]).output.lines;
    assert!(json.iter().all(|line| line.starts_with('{')), "{json:#?}");
    // A context of one side only must not be lost in a file that is searched in pieces.
    f.write("g", [&b"abc\nafter\n"[..], &b"x\n".repeat(1 << 20)].concat()).index();
    check(&f, &["-C0", "-A1", "^abc$"], &["g:1:abc", "g-2-after"]);
}

#[test]
fn finding_18_json_has_no_summary() {
    let f = Fixture::new("f18");
    f.write("f", "abc\n").index();
    check(&f, &["--json", "absent"], &[]);
    assert_eq!(f.ng(&["--json", "abc"]).output.lines.len(), 3, "begin, match, end");
    let help = f.command(env!("CARGO_BIN_EXE_ng"), "").args(["grep", "--help"]).output().unwrap();
    assert!(String::from_utf8_lossy(&help.stdout).contains("without its last record, the summary"));
}

#[test]
fn finding_19_errors_do_not_hide_results() {
    let f = Fixture::new("f19");
    f.write("f", "abc\n").write("d/f", "abc\n").index();
    check_in(&f, "", &["abc", "f", "missing"], 2, &["f:1:abc"]);
    check_in(&f, "", &["abc", "missing", "d"], 2, &["d/f:1:abc"]);
    check_in(&f, "", &["--files", "missing", "d"], 2, &["d/f"]);
    let run = f.ng(&["abc", "f", "-"]);
    assert_eq!((run.output.code, run.stderr.contains("stdin is not supported")), (Some(2), true));
    check_in(&f, "", &["-g", "*.nothing", "abc"], 2, &[]);

    fs::set_permissions(f.root.join("f"), fs::Permissions::from_mode(0o000)).unwrap();
    prerequisites::denied(fs::read(f.root.join("f")));
    check_in(&f, "", &["abc"], 2, &["d/f:1:abc"]);
    check_in(&f, "", &["absent"], 2, &[]);
    f.index();
    check_in(&f, "", &["abc"], 2, &["d/f:1:abc"]);
    check_in(&f, "", &["absent"], 2, &[]);
    fs::set_permissions(f.root.join("f"), fs::Permissions::from_mode(0o600)).unwrap();
    f.index();
    check(&f, &["abc"], &["d/f:1:abc", "f:1:abc"]);
}

#[test]
fn finding_21_headings_on_a_terminal() {
    let f = Fixture::new("f21");
    f.write("a", "needle\n").write("b", "needle\n").index();
    let mut command = f.command("script", "");
    command.env("TERM", "dumb").env("NG", env!("CARGO_BIN_EXE_ng")).args([
        "-qec",
        r#"test -t 1 && echo tty && exec "$NG" grep needle 2>/dev/null"#,
        "/dev/null",
    ]);
    let out = command.output().expect(prerequisites::TERMINAL);
    assert!(out.status.success(), "{}: {out:?}", prerequisites::TERMINAL);
    assert_eq!(
        String::from_utf8_lossy(&out.stdout).replace('\r', ""),
        "tty\na\n1:needle\n\nb\n1:needle\n",
        "{}",
        prerequisites::TERMINAL
    );
}

#[test]
fn finding_24_a_relative_index_directory() {
    let f = Fixture::new("f24");
    f.write("src/f", "needle\n").write(".git/config", "");
    common::age(&f.root);
    let ng = |args: &[&str]| {
        let mut command = f.command(env!("CARGO_BIN_EXE_ng"), "src");
        let out = command.env("NG_INDEX_DIR", "../../cache").env_remove("NG_AUTO_INDEX").args(args).output().unwrap();
        String::from_utf8_lossy(&out.stderr).contains("ng trace: candidates")
    };
    assert!(!ng(&["grep", "needle"]), "the first query starts the build");
    let found = (0..200).any(|_| {
        std::thread::sleep(std::time::Duration::from_millis(50));
        ng(&["grep", "needle"])
    });
    assert!(found, "the background build did not write to the directory that the query reads");
}

#[test]
fn output_is_not_input() {
    let f = Fixture::new("stdout");
    f.write("f", "needle\n").write("out", "needle\n").index();
    for env in ["NG_TRACE", "NG_NO_INDEX"] {
        let file = fs::File::options().append(true).open(f.root.join("out")).unwrap();
        let mut command = f.command(env!("CARGO_BIN_EXE_ng"), "");
        assert!(command.env(env, "1").args(["grep", "needle"]).stdout(file).status().unwrap().success());
    }
    assert_eq!(fs::read_to_string(f.root.join("out")).unwrap(), "needle\nf:1:needle\nf:1:needle\n");
}

#[test]
fn an_invalid_rule_above_the_start_directory() {
    let f = Fixture::new("bad-rule");
    f.write(".ignore", "{a\nskipped\n").write("src/f", "needle\n").write("src/skipped", "needle\n").index();
    check(&f, &["needle"], &["src/f:1:needle"]);
    // ripgrep reports the line, and fails, only when it has to read the file as a parent.
    assert!(!check_in(&f, "", &["needle", "src"], 2, &["src/f:1:needle"]));
    assert!(!check_in(&f, "src", &["needle"], 2, &["f:1:needle"]));
}
