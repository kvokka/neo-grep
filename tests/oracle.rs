//! `ng grep ARGS` must print what `rg -n ARGS` prints, from the index and without it, also after any change on disk.

mod common;
#[path = "oracle/edits.rs"]
mod edits;
#[path = "oracle/indexed.rs"]
mod indexed;
#[path = "oracle/paths.rs"]
mod paths;

use std::fs;
use std::os::unix::fs::symlink;
use std::sync::atomic::{AtomicUsize, Ordering};

use common::{Fixture, has_rg, set_old};
use indexed::INDEXED;
use paths::{DIRECTORIES, HIDDEN, IN_HIDDEN, REFUSED, UNRESTRICTED, WALKED};

fn tree(name: &str) -> Fixture {
    let fixture = Fixture::new(name);
    let big = |size: usize| {
        let line = |i: usize| if i.is_multiple_of(997) { format!("needle {i} end\n") } else { format!("hay {i}\n") };
        (0..)
            .map(line)
            .scan(0, |sum, line| {
                Some(line).filter(|line| {
                    *sum += line.len();
                    *sum <= size
                })
            })
            .collect::<String>()
    };
    // Exactly four pieces of 256 KiB, with `bytes` at the start of the second one. The lines are short: a long one
    // makes ripgrep grow the buffer of a thread, and what it prints of a file with a NUL byte depends on that buffer.
    let at_edge = |bytes: &[u8]| {
        let filler = [&[b'x'; 63][..], b"\n"].concat();
        let mut content = [&filler.repeat((256 << 10) / 64), bytes, &filler.repeat((1 << 20) / 64)].concat();
        content.truncate(1 << 20);
        content
    };
    fixture
        .write("src/a.rs", "pre\nfn needle() {}\npost\nnext\nneedle needle\n")
        .write("src/b.ts", "const Needle = 'needle(';\n// abc\n// [x other\n")
        .write("src/deep/c.rs", "NEEDLE\nneedle\nend\n\nthe end")
        .write("src/deep/empty.rs", "")
        .write("src/skipped.rs", "needle skipped by a rule\n")
        .write("docs/crlf.md", "one\r\nneedle\r\ntwo\r\n")
        .write("docs/no newline.md", "needle in a name with a space\nlast needle")
        .write("docs/é.md", "é needle \u{212A}elvin\n")
        .write("b.txt", "needle\n")
        .write("debug.log", "needle in a log\n")
        .write(".hidden.rs", "needle hidden\n")
        .write(".env", "needle hidden\n")
        .write(".both.log", "needle hidden and ignored\n")
        .write(".secret/f.rs", "needle\n")
        .write(".secret/x.log", "needle\n")
        .write(".secret/own.txt", "needle\n")
        .write(".secret/.gitignore", "own.txt\n!.shown*\n!.own.rs\n")
        .write(".secret/.shown/f.rs", "needle\n")
        .write(".secret/.shown/.no/f.rs", "needle\n")
        .write(".secret/.shown/.own.rs", "needle\n")
        .write(".secret/deep/.own.rs", "needle\n")
        .write(".secret/.quiet.rs", "needle\n")
        .write(".secret/skip/f.rs", "needle\n")
        .write(".secret/deep/f.ts", "needle\n")
        .write(".secret/deep/.h/f.rs", "needle\nneedle\n")
        .write(".secret/big.txt", big(5 << 18))
        .write(".secret/early.bin", "a needle\n\0needle\n")
        .write("src/.cfg/f.rs", "needle\n")
        .write("src/.cfg/skipped.rs", "needle\n")
        .write(".git/objects/ab/cd", "x\x01\0needle\n")
        .write(".git/logs/HEAD", "needle\n")
        .write(".git/hooks/x.log", "needle: the ignore rules count here too\n")
        .write(".github/ci.yml", "needle\n")
        .write("skip/f.rs", "needle\n")
        .write("skip/.gitignore", "f.rs\ndeep/\n!.dot.rs\n")
        .write("skip/.dot.rs", "needle\n")
        .write("skip/.h/f.rs", "needle\n")
        .write("skip/deep/x.log", "needle\n")
        .write("skip/deep/x.bin", "needle\n\0needle after nul\n")
        .write("skip/deep/.git/HEAD", "needle\n")
        .write("src/skip/g.rs", "needle\n")
        .write("early.bin", "a\0needle\nneedle after nul\n")
        .write("late.bin", [big(300_000).as_bytes(), b"\n\0\nneedle\nend\nafter nul needle\n"].concat())
        .write("utf16le.txt", "\u{feff}a needle\n".encode_utf16().flat_map(u16::to_le_bytes).collect::<Vec<_>>())
        .write("utf16be.txt", "\u{feff}a needle\n".encode_utf16().flat_map(u16::to_be_bytes).collect::<Vec<_>>())
        .write("bom.txt", "\u{feff}needle first\nneedle\n")
        .write("big.txt", big(3 << 19))
        .write("big-bom.txt", format!("\u{feff}needle\n{}", big(5 << 18)))
        .write("big-nul.txt", [big(5 << 18).as_bytes(), b"\0needle\n", big(1 << 18).as_bytes()].concat())
        .write("big-edge16.txt", at_edge(b"\xff\xfeneedle\n"))
        .write("big-edge8.txt", at_edge(b"\xef\xbb\xbfneedle\n"))
        .write("nested/n.txt", "needle\n")
        .write("nested/own.txt", "needle\n")
        .write("nested/excluded.txt", "needle\n")
        .write("nested/x.log", "needle: the rules of the outer repository end here\n")
        .write("nested/.gitignore", "own.txt\n")
        .write("nested/.git/info/exclude", "excluded.txt\n")
        .write("global.txt", "needle\n")
        .write("rg-only.txt", "needle\n")
        .write("outer.txt", "needle\n")
        .write(".git/info/exclude", "# nothing\n")
        .write(".git/config", "needle\n")
        .write(".gitignore", "*.log\nskip/\n!.github\n")
        .write(".ignore", "src/skipped.rs\n")
        .write(".rgignore", "rg-only.txt\n")
        .write("../.ignore", "outer.txt\n")
        .write("../home/.config/git/ignore", "global.txt\n**/tmp/\n");
    symlink("src", fixture.root.join("link")).unwrap();
    symlink("b.txt", fixture.root.join("link.txt")).unwrap();
    symlink("nowhere", fixture.root.join("dangling")).unwrap();
    fixture
}

fn split(args: &str) -> Vec<String> {
    args.split(' ').map(|arg| arg.replace('~', " ")).collect()
}

/// Compares `ng` with `rg`, and returns whether the index answered.
fn compare(fixture: &Fixture, cwd: &str, args: &str, when: &str) -> bool {
    compare_in(fixture, cwd, args, when, &[&[], &[("NG_NO_SPLIT", "1")], &[("NG_NO_INDEX", "1")]])
}

/// `compare`, with `ng` run once in each of the `environments`.
fn compare_in(fixture: &Fixture, cwd: &str, args: &str, when: &str, environments: &[&[(&str, &str)]]) -> bool {
    let owned = split(args);
    let args: Vec<&str> = owned.iter().map(String::as_str).collect();
    let expected = fixture.rg_in(cwd, &args);
    let mut indexed = false;
    for env in environments {
        let run = fixture.ng_in(cwd, &args, env);
        indexed |= run.indexed;
        let diff = |a: &[String], b: &[String]| {
            // A line can be there more than once.
            let mut b: Vec<_> = b.iter().collect();
            let is_new =
                |line: &&String| b.iter().position(|other| other == line).map(|at| b.swap_remove(at)).is_none();
            let lines: Vec<_> = a.iter().filter(is_new).take(5).map(|l| &l[..l.len().min(200)]).collect();
            format!("{lines:#?}")
        };
        assert!(
            run.output == expected,
            "{when}: {args:?} in {cwd:?} with {env:?}: exit code {:?}, rg {:?}\nonly ng: {}\nonly rg: {}\n{}",
            run.output.code,
            expected.code,
            diff(&run.output.lines, &expected.lines),
            diff(&expected.lines, &run.output.lines),
            run.stderr,
        );
    }
    indexed
}

fn in_parallel(lists: &[&str], check: impl Fn(&str) + Sync) {
    let next = AtomicUsize::new(0);
    std::thread::scope(|scope| {
        for _ in 0..8 {
            scope.spawn(|| {
                while let Some(args) = lists.get(next.fetch_add(1, Ordering::Relaxed)) {
                    check(args);
                }
            });
        }
    });
}

#[test]
fn prints_what_ripgrep_prints() {
    if !has_rg() {
        return;
    }
    let fixture = tree("oracle");
    fixture.index_all();
    in_parallel(INDEXED, |args| {
        let indexed = compare(&fixture, "", args, "fresh");
        assert!(indexed || args.starts_with("-m0"), "the index did not answer {args}");
        // In the same order, which shows what is wrong between the lines too.
        if !args.contains("--sort") {
            compare(&fixture, "", &format!("--sort path {args}"), "fresh");
        }
        // Not always from the index: with nothing to narrow, a `--hidden` search walks. `HIDDEN` checks the index.
        compare_in(&fixture, "", &format!("--hidden {args}"), "fresh", &[&[]]);
        for scope in ["-u", "-uu", "-uuu"] {
            // `-a` and `-uuu` together are a known difference.
            if scope != "-uuu" || !args.contains("-a ") {
                let args = format!("{scope} {args}");
                let indexed = compare_in(&fixture, "", &args, "fresh", &[&[]]);
                assert!(indexed || scope != "-u" || args.contains("-m0"), "the index did not answer {args}");
            }
        }
    });
    in_parallel(&[HIDDEN, UNRESTRICTED, IN_HIDDEN].concat(), |args| {
        // With nothing to narrow, see above.
        let is_list = args.contains("--files") || args.contains("after~nul");
        assert!(compare(&fixture, "", args, "fresh") || is_list, "the index did not answer {args}");
    });
    in_parallel(&[WALKED, REFUSED].concat(), |args| {
        compare(&fixture, "", args, "fresh");
        compare(&fixture, "", &format!("--hidden {args}"), "fresh");
    });
    for args in WALKED {
        assert!(!fixture.ng(&split(args).iter().map(String::as_str).collect::<Vec<_>>()).indexed, "{args}");
    }
    for (cwd, lists) in DIRECTORIES {
        for args in *lists {
            let indexed = compare(&fixture, cwd, args, "fresh");
            // `nested` is a repository of its own, and has no index yet.
            assert_eq!(indexed, !["nested", "skip"].contains(cwd), "{args} in {cwd}");
            let indexed = compare(&fixture, cwd, &format!("--hidden {args}"), "fresh");
            assert_eq!(indexed, !["nested", "skip"].contains(cwd), "--hidden {args} in {cwd}");
            for scope in ["-u", "-uu", "-uuu"] {
                let indexed = compare(&fixture, cwd, &format!("{scope} {args}"), "fresh");
                assert_eq!(indexed, *cwd != "nested", "{scope} {args} in {cwd}");
            }
        }
    }
}

/// Argument lists with absolute paths: `@` is the root of the tree.
const ABSOLUTE: &[&str] = &[
    "needle @",
    "needle @/",
    "needle @/src",
    "needle @/src/ @/docs",
    "needle @/src/deep",
    "absent-everywhere @",
    "-l needle @/docs",
    "-C1 needle @/src",
    "--heading needle @/src",
    "--json needle @/src",
    "-c needle @",
    "--files @",
    "--files @/docs",
    "--sort path needle @",
    "--sortr path needle @/docs @/src",
    "--sort path --files @",
    "-t rust needle @",
    "-T rust needle @/src",
    "-g *.rs needle @",
    "-g !*.rs needle @",
    "-g src/** needle @",
    "-g /src/** needle @",
    "-g !src needle @",
    "-g !/src needle @",
    "-g !deep/ needle @/src",
    "-g **/deep/** needle @",
    "-g @/src/** needle @",
    "-g !@/src needle @",
    "--iglob SRC/** needle @",
    "--hidden needle @",
    "--hidden needle @/.secret @/src",
    "--hidden -g !.git needle @",
    "--hidden -g .secret/** needle @",
    "--hidden --files @/.git/info",
    "needle @/.secret",
    "-u needle @/skip @/src",
    "-uu needle @",
];

/// Absolute paths that the index does not answer.
const ABSOLUTE_WALKED: &[&str] = &[
    "needle @/src/../src",
    "needle @//src",
    "needle @/./src",
    "needle @ @/src",
    "needle @/skip",
    "needle @/link",
    "needle @/b.txt",
    "needle @/missing",
    "needle @/..",
];

#[test]
fn absolute_paths() {
    if !has_rg() {
        return;
    }
    let fixture = tree("absolute");
    symlink("root", fixture.root.join("../alias")).unwrap();
    fixture.index_all();
    let root = fixture.root.to_str().unwrap();
    // The last three are outside of the repository.
    let directories = ["", "src", "src/deep", "docs", "..", "../home", "../home/.config"];
    for cwd in directories {
        in_parallel(ABSOLUTE, |args| {
            let indexed = compare(&fixture, cwd, &args.replace('@', root), "fresh");
            assert!(indexed, "the index did not answer {args} in {cwd:?}");
        });
        in_parallel(ABSOLUTE_WALKED, |args| {
            let indexed = compare(&fixture, cwd, &args.replace('@', root), "fresh");
            assert!(!indexed, "{args} in {cwd:?}");
        });
        compare(&fixture, cwd, &format!("needle {root}/nested"), "a repository in the repository");
        compare(&fixture, cwd, &format!("needle {}/alias", fixture.root.parent().unwrap().display()), "by a link");
    }
    assert!(compare(&fixture, "", &format!("needle src {root}/docs"), "a relative path too"));
    // A rule with a slash is about the current directory, and not about an absolute path outside of it.
    for rules in [
        "/src/a.rs\n",
        "src/*.rs\n",
        "deep/c.rs\n",
        "**/root/b.txt\n",
        "**/src/a.rs\n",
        "*.md\n",
        "/docs\n",
        "root/b.txt\n",
    ] {
        fixture.write("../home/.config/git/ignore", rules);
        fixture.index_all();
        for cwd in directories {
            for args in ["needle @", "needle @/src", "--files @/docs", "--hidden needle @"] {
                compare(&fixture, cwd, &args.replace('@', root), &format!("global rule {rules:?}"));
            }
        }
    }
}

/// The first search by an absolute path has the index built, from whatever directory it starts.
#[test]
fn an_absolute_path_gets_its_index() {
    let fixture = tree("absolute-build");
    common::age(&fixture.root);
    std::thread::sleep(std::time::Duration::from_millis(50));
    let root = fixture.root.to_str().unwrap();
    let run = || fixture.ng_in("../home", &["needle", root], &[("NG_AUTO_INDEX", "1")]);
    assert!(!run().indexed);
    for _ in 0..200 {
        if run().indexed {
            return;
        }
        std::thread::sleep(std::time::Duration::from_millis(50));
    }
    panic!("no index");
}

/// A hidden directory that is new since the last build is covered by the next one, which keeps the index of the rest.
#[test]
fn a_build_finds_new_hidden_directories() {
    if !has_rg() {
        return;
    }
    let fixture = tree("new-hidden");
    fixture.index_all();
    let built = fs::metadata(fixture.index_file()).unwrap().modified().unwrap();
    for i in 0..1100 {
        fixture.write(&format!(".many/{i}.rs"), "needle\n");
    }
    assert!(!compare(&fixture, "", "--hidden needle", "many new files"));
    let run = fixture.command(env!("CARGO_BIN_EXE_ng"), "").args(["index", "--only", "text", "--hidden", "."]).output();
    assert!(run.unwrap().status.success());
    assert_eq!(fs::metadata(fixture.index_file()).unwrap().modified().unwrap(), built);
    assert!(compare(&fixture, "", "--hidden needle", "after the build"));
    // A new index makes the one of the hidden directories useless, so it gets a new one too.
    fixture.index();
    assert!(fixture.ng(&["--hidden", "needle"]).indexed);
}

/// `--sort` by a time reads it at the search. The index is older than the times here.
#[test]
fn sorts_by_time() {
    if !has_rg() {
        return;
    }
    let fixture = Fixture::new("sort-time");
    let names = ["b.rs", "a/x.rs", ".h/y.rs", "a.rs", "c.rs", ".z.rs", "a/b/z.rs"];
    for name in names {
        fixture.write(name, "needle\nneedle\n");
        std::thread::sleep(std::time::Duration::from_millis(15)); // for `created`
    }
    fixture.write(".git/HEAD", "x\n").index_all();
    let at = |secs: u64| std::time::UNIX_EPOCH + std::time::Duration::from_secs(1_000_000_000 + secs);
    let set = |name: &str, modified, accessed| {
        let times = fs::FileTimes::new().set_modified(at(modified)).set_accessed(at(accessed));
        fs::File::open(fixture.root.join(name)).unwrap().set_times(times).unwrap();
    };
    let out = |program: &str, args: &[&str], env: &[(&str, &str)]| {
        let out = fixture.command(program, "").envs(env.iter().copied()).args(args).output().unwrap();
        (String::from_utf8(out.stdout).unwrap(), String::from_utf8(out.stderr).unwrap())
    };
    for key in ["modified", "accessed", "created"] {
        for (i, name) in (0..).zip(names) {
            set(name, 1 + i * 3 % 7, 1 + i * 5 % 7);
        }
        for flag in ["--sort", "--sortr"] {
            for more in [&["--files"][..], &["--files", "--hidden"], &["-l", "needle"], &["--hidden", "-c", "needle"]] {
                if key == "accessed" && more.contains(&"needle") {
                    continue; // a search changes these times
                }
                let args = [&[flag, key], more].concat();
                let expected = out("rg", &args, &[]).0;
                assert!(expected.lines().count() >= 5);
                let (indexed, trace) = out(env!("CARGO_BIN_EXE_ng"), &[&["grep"], &args[..]].concat(), &[]);
                assert!(trace.contains("ng trace: candidates"), "{args:?}");
                assert_eq!(indexed, expected, "{args:?}");
                let walked = out(env!("CARGO_BIN_EXE_ng"), &[&["grep"], &args[..]].concat(), &[("NG_NO_INDEX", "1")]).0;
                assert_eq!(walked, expected, "{args:?} without the index");
            }
        }
    }
}

/// Ignored directories with gigabytes of data get no index, and no search starts a build of one again.
#[test]
fn too_much_is_ignored() {
    let fixture = Fixture::new("too-much");
    fixture
        .write(".gitignore", "data/\n")
        .write(".git/HEAD", "x\n")
        .write("a.rs", "needle\n")
        .write("data/a", "needle\n");
    for i in 0..257 {
        fs::File::create(fixture.root.join(format!("data/{i}"))).unwrap().set_len(4 << 20).unwrap(); // a hole
    }
    fixture.index();
    let mut command = fixture.command(env!("CARGO_BIN_EXE_ng"), "");
    let out = command.args(["index", "--only", "text", "--no-ignore"]).output().unwrap();
    assert!(!out.status.success() && String::from_utf8_lossy(&out.stderr).contains("too much"), "{out:?}");
    assert_eq!(fs::metadata(fixture.index_file_named("ignored")).unwrap().len(), 0);
    assert!(fixture.ng(&["needle"]).indexed);
    let run = fixture.ng_in("", &["-u", "-l", "needle"], &[("NG_AUTO_INDEX", "1")]);
    assert!(!run.indexed && !run.stderr.contains("not used"), "{}", run.stderr);
    assert_eq!(run.output.lines, ["a.rs\\n", "data/a\\n"]);
    assert_eq!(fs::metadata(fixture.index_file_named("ignored")).unwrap().len(), 0);
    fs::remove_dir_all(fixture.root.join("data")).unwrap();
    assert!(fixture.index_all().ng(&["-u", "needle"]).indexed);
}
