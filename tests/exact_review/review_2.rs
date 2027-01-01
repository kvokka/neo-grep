use super::*;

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
            assert!(split.output == f.rg_in("", &args), "{args:?}");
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
                fs::write(&tmp, "unrelated").unwrap();
                fs::set_permissions(&tmp, fs::Permissions::from_mode(0o644)).unwrap();
            }
        }
        build_all(&f);
        for file in &files {
            let tmp = file.with_added_extension("tmp");
            if is_link {
                assert_eq!(fs::read_link(&tmp).unwrap(), public);
            } else {
                assert_eq!(fs::read_to_string(&tmp).unwrap(), "unrelated");
                fs::remove_file(&tmp).unwrap();
            }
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
    let made = f.command("mkfifo", "").arg(&pipe).status();
    assert!(made.unwrap().success());
    for program in [env!("CARGO_BIN_EXE_ng"), "rg"] {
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
