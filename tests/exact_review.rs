//! One test per finding of experiments/014-exact-path-review, with the output of ripgrep 16 written out. The ones with
//! `review_2` are from experiments/046-astra-review-2.

mod common;

use std::fs;
use std::os::unix::ffi::OsStrExt;
use std::os::unix::fs::{PermissionsExt, symlink};

use common::{Fixture, Output, has_rg, set_old};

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
    if has_rg() {
        same(&fixture.rg_in(cwd, args), "ripgrep");
    }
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
    if fs::read_dir(f.root.join("d")).is_ok() {
        eprintln!("root can read everything: skipped");
        return mode(0o755);
    }
    check_refused(&f, "Permission denied");
    assert_eq!(f.ng(&["needle"]).output.code, Some(2), "ripgrep fails on the directory too");
    mode(0o755);
    check_walked(&f, &["needle"], &["d/f:1:needle"]);
    f.index();
    check(&f, &["needle"], &["d/f:1:needle"]);
    mode(0o000);
    assert_eq!(f.ng(&["needle"]).output.code, Some(2), "the index must not hide the error");
    mode(0o755);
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
    if fs::read(f.root.join("f")).is_err() {
        check_in(&f, "", &["abc"], 2, &["d/f:1:abc"]);
        check_in(&f, "", &["absent"], 2, &[]);
        f.index();
        check_in(&f, "", &["absent"], 2, &[]);
    }
}

#[test]
fn finding_21_headings_on_a_terminal() {
    let f = Fixture::new("f21");
    f.write("a", "needle\n").write("b", "needle\n").index();
    // `script` gives the command a terminal.
    let mut command = f.command("script", "");
    command.args(["-qec", &format!("{} grep needle 2>/dev/null", env!("CARGO_BIN_EXE_ng")), "/dev/null"]);
    let Ok(out) = command.env("TERM", "dumb").output() else {
        eprintln!("no `script` on PATH: skipped");
        return;
    };
    assert_eq!(String::from_utf8_lossy(&out.stdout).replace('\r', ""), "a\n1:needle\n\nb\n1:needle\n");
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

#[test]
fn review_2_finding_01_relative_git_directory() {
    let f = Fixture::new("r2-01");
    let root = f.root.to_str().unwrap().to_owned();
    let found = |names: &[&str]| names.iter().map(|name| format!("{root}/{name}:1:needle")).collect::<Vec<_>>();
    let check = |is_indexed: bool, names: &[&str]| {
        let found = found(names);
        let lines: Vec<&str> = found.iter().map(String::as_str).collect();
        let args = ["needle", &root];
        assert_eq!(check_in(&f, "..", &args, i32::from(names.is_empty()), &lines), is_indexed, "{names:?}");
    };
    f.write(".git", "gitdir: .admin\n").write(".admin/commondir", ".\n").write("foo", "needle\n");
    f.write("bar", "needle\n").index();
    check(true, &["bar", "foo"]);
    // ripgrep resolves `.admin` from the directory that it runs in.
    f.write("../.admin/commondir", ".\n").write("../.admin/info/exclude", "# a comment\n\n");
    check(true, &["bar", "foo"]);
    f.write("../.admin/info/exclude", "foo\n");
    check(false, &["bar"]);
    f.write(".admin/info/exclude", "foo\n").index();
    check(true, &["bar"]);
    f.write("../.admin/info/exclude", "bar\n");
    check(false, &["foo"]);
    // Only the caller has a `commondir`, and it is absolute.
    fs::remove_file(f.root.join(".admin/commondir")).unwrap();
    f.write("../.admin/commondir", format!("{root}/../.admin\n")).index();
    check(false, &["foo"]);
}

#[test]
fn review_2_finding_02_a_named_directory_that_is_gone() {
    let f = Fixture::new("r2-02");
    f.write("gone/sub/f", "needle\n").write("keep/f", "needle\n").index_all();
    check(&f, &["--files", "gone"], &["gone/sub/f"]);
    fs::remove_dir_all(f.root.join("gone")).unwrap();
    for args in [&["--files", "gone"][..], &["--files", "gone/sub"], &["-u", "needle", "gone"]] {
        check_in(&f, "", args, 2, &[]);
        assert!(f.ng(args).stderr.contains("No such file or directory"), "{args:?}");
    }
    check_in(&f, "", &["needle", "gone", "keep"], 2, &["keep/f:1:needle"]);
    check_in(&f, "", &["-u", "needle", "gone", "keep"], 2, &["keep/f:1:needle"]);
    check(&f, &["needle"], &["keep/f:1:needle"]);
}

#[test]
fn review_2_finding_03_pieces_have_no_start_and_no_end() {
    let f = Fixture::new("r2-03");
    let long = "x".repeat(1_100_000);
    f.write("a", format!("one\ntwo\n{long}\nthree\nfour\n")).index();
    check(&f, &["-o", r"\At|e"], &["a:1:e", "a:2:two", "a:4:e", "a:4:e"]);
    check(&f, &["--count-matches", r"\At|e"], &["a:4"]);
    // Lines that start and end in each piece.
    f.write("a", format!("t{}ree\n", " ".repeat(95)).repeat(11_000)).index();
    for pattern in [r"\At|e", r"e\z|t", r"(?-m)^t|e", r"(?-m)e$|t", r"(x|(?:\At|r))", r"(?-m:^)tr|e"] {
        for flags in [&["-o"][..], &["--count-matches"], &["-c"], &["-v", "-c"], &["-w", "-o"], &["-l"]] {
            let args = [flags, &[pattern]].concat();
            let split = f.ng(&args);
            assert!(split.indexed, "{args:?}");
            assert!(split.output == f.ng_in("", &args, &[("NG_NO_SPLIT", "1")]).output, "{args:?}");
            assert!(!has_rg() || split.output == f.rg_in("", &args), "{args:?}");
        }
    }
}

/// The index files that a build of everything writes.
const PARTS: [(&str, &[&str]); 3] = [("idx", &[]), ("hidden", &["--hidden"]), ("ignored", &["-u"])];

/// Something to find in each of them.
fn with_all_parts(name: &str) -> Fixture {
    let f = Fixture::new(name);
    f.write("f", "needle\n").write(".hid/f", "needle\n").write("gen/f", "needle\n").write(".ignore", "gen/\n");
    build_all(&f);
    f
}

fn build_all(f: &Fixture) {
    common::age(&f.root);
    std::thread::sleep(std::time::Duration::from_millis(50));
    let mut command = f.command(env!("CARGO_BIN_EXE_ng"), "");
    assert!(command.args(["index", "--hidden", "--no-ignore"]).output().unwrap().status.success());
}

#[test]
fn review_2_finding_11_a_temporary_file_that_is_there() {
    let f = with_all_parts("r2-11");
    let files = ["idx", "hidden", "ignored", "sem"].map(|ext| f.index_file_named(ext));
    f.write("../public", "keep me");
    let public = f.root.join("../public");
    for is_link in [false, true] {
        for file in &files {
            let tmp = file.with_added_extension("tmp");
            if is_link {
                symlink(&public, tmp).unwrap();
            } else {
                fs::write(&tmp, "").unwrap();
                fs::set_permissions(&tmp, fs::Permissions::from_mode(0o644)).unwrap();
            }
        }
        build_all(&f);
        for file in &files {
            let meta = file.symlink_metadata().unwrap();
            assert!(meta.is_file() && meta.permissions().mode() & 0o777 == 0o600, "{}", file.display());
        }
    }
    assert_eq!(fs::read(public).unwrap(), b"keep me");
}

#[test]
fn review_2_finding_12_a_rebuild_repairs_the_dictionary_and_the_postings() {
    let f = with_all_parts("r2-12");
    let root = f.root.to_str().unwrap();
    for (part, flags) in PARTS {
        let (path, args) = (f.index_file_named(part), [flags, &["needle"]].concat());
        let sound = fs::read(&path).unwrap();
        let dict = sound.len() - 20 * grams(&sound);
        // The last byte is of the dictionary, the first one of its top is after the last posting.
        for at in [sound.len() - 1, dict - 12 - 1] {
            let mut damaged = sound.clone();
            damaged[at] ^= 1;
            fs::write(&path, damaged).unwrap();
            let build = || {
                let mut command = f.command(env!("CARGO_BIN_EXE_ng"), "");
                assert!(command.args(["index", root, "--only", "text"]).output().unwrap().status.success());
            };
            if at == sound.len() - 1 {
                let run = f.ng(&args);
                assert!(!run.indexed && run.stderr.contains("damaged index"), "{part}: {}", run.stderr);
            }
            build();
            let run = f.ng(&args);
            assert!(run.indexed && !run.stderr.contains("the index is not used"), "{part}: {}", run.stderr);
            let inode = |path| std::os::unix::fs::MetadataExt::ino(&fs::metadata(path).unwrap());
            let before = inode(&path);
            build();
            assert_eq!(inode(&path), before, "{part}: a sound one is kept");
        }
    }
}

/// The number of entries in the dictionary of an index.
fn grams(index: &[u8]) -> usize {
    usize::from_le_bytes(index[88..96].try_into().unwrap())
}

/// Whatever is wrong in an index file, a search prints what it prints without one, and does not try to get the memory that
/// a number in there asks for.
#[test]
fn review_2_finding_13_damaged_lengths() {
    let f = with_all_parts("r2-13");
    f.write("song.py", "def needle_song():\n    return 1\n");
    build_all(&f);
    let run = |args: &[&str], env: &[(&str, &str)]| {
        // Without a limit on the memory a gigabyte of zeros in a sparse file is only slow.
        let script = r#"ulimit -v 786432 2>/dev/null; exec "$0" "$@""#;
        let mut command = f.command("sh", "");
        command.args(["-c", script, env!("CARGO_BIN_EXE_ng")]).args(args).envs(env.iter().copied());
        let out = command.output().unwrap();
        let mut lines: Vec<_> = out.stdout.split(|&b| b == b'\n').map(<[u8]>::to_vec).collect();
        if args[0] == "grep" {
            lines.sort_unstable();
        }
        (lines, out.status.code(), String::from_utf8_lossy(&out.stderr).into_owned())
    };
    let searches = PARTS.map(|(part, flags)| (part, [&["grep", "needle"], flags].concat(), 128));
    let semantic = ("sem", vec!["search", "needle song"], 188);
    for (part, args, header) in searches.into_iter().chain([semantic]) {
        let path = f.index_file_named(part);
        let sound = fs::read(&path).unwrap();
        let expected = run(&args, &[("NG_NO_INDEX", "1")]);
        assert_eq!(expected.1, Some(0), "{}", expected.2);
        let check = |at: usize, value: &[u8], sparse: u64, must_warn: bool| {
            let mut damaged = sound.clone();
            damaged[at..at + value.len()].copy_from_slice(value);
            if damaged == sound {
                return;
            }
            fs::write(&path, &damaged).unwrap();
            fs::File::options().write(true).open(&path).unwrap().set_len(sound.len() as u64 + sparse).unwrap();
            let (lines, code, stderr) = run(&args, &[]);
            assert!((&lines, code) == (&expected.0, expected.1), "{part}, {value:x?} at {at}: {code:?}\n{stderr}");
            assert!(
                !must_warn || stderr.contains("the index is not used") || part == "sem",
                "{part} at {at}: {stderr}"
            );
        };
        for at in (8..header).step_by(if part == "sem" { 4 } else { 8 }) {
            let mut old = [0; 8];
            old.copy_from_slice(&sound[at..at + 8]);
            let old = u64::from_le_bytes(old);
            check(at, &old.wrapping_add(1 << 30).to_le_bytes(), 1 << 30, true);
            check(at, &(old ^ 1).to_le_bytes(), 0, true);
            check(at, &u64::MAX.to_le_bytes(), 0, true);
            check(at, &0u64.to_le_bytes(), 0, true);
        }
        // Some places in the rest, always the same: rows of the tables, postings and the dictionary.
        let mut random = 0x9e37_79b9_u64;
        for _ in 0..40 {
            random = random.wrapping_mul(6_364_136_223_846_793_005).wrapping_add(1_442_695_040_888_963_407);
            let at = header + usize::try_from(random >> 33).unwrap() % (sound.len() - header - 4);
            check(at, &[0xff; 4], 0, false);
            check(at, &[sound[at] ^ 1 << (random >> 61)], 0, false);
        }
        fs::write(&path, sound).unwrap();
    }
}

#[test]
fn review_2_finding_14_the_limit_for_ignored_directories() {
    let f = Fixture::new("r2-14");
    f.write(".ignore", "gen/\n").write("gen/giant", "");
    let giant = fs::File::options().write(true).open(f.root.join("gen/giant")).unwrap();
    giant.set_len((1 << 30) + 1).unwrap();
    let build = || {
        let mut command = f.command(env!("CARGO_BIN_EXE_ng"), "");
        String::from_utf8(command.args(["index", "--only", "text", "--no-ignore"]).output().unwrap().stderr).unwrap()
    };
    assert!(build().contains("there is too much in them"));
    check_walked(&f, &["-u", "--files"], &["gen/giant"]);
    giant.set_len(1 << 30).unwrap();
    assert!(!build().contains("there is too much in them"));
}

#[test]
fn review_2_finding_16_a_named_pipe() {
    let f = Fixture::new("r2-16");
    let pipe = f.root.join("pipe");
    let made = std::process::Command::new("mkfifo").arg(&pipe).status();
    assert!(made.unwrap().success());
    for program in [env!("CARGO_BIN_EXE_ng"), "rg"].into_iter().take(1 + usize::from(has_rg())) {
        let mut command = f.command(program, "");
        if program != "rg" {
            command.arg("grep");
        }
        let reader = command.args(["-n", "needle", "pipe"]).stdout(std::process::Stdio::piped()).spawn().unwrap();
        fs::write(&pipe, "hay\nneedle\n").unwrap();
        let out = reader.wait_with_output().unwrap();
        assert_eq!((out.status.code(), &*out.stdout), (Some(0), &b"2:needle\n"[..]), "{program}");
    }
}
