//! `ng grep ARGS` must print what `rg -n ARGS` prints, from the index and without it, also after any change on disk.

mod common;

use std::collections::HashSet;
use std::fs;
use std::os::unix::fs::symlink;
use std::sync::atomic::{AtomicUsize, Ordering};

use common::{Fixture, has_rg, set_old};

/// Argument lists that the index must answer. A list is split at spaces; `~` stands for a space inside an argument.
const INDEXED: &[&str] = &[
    // Patterns
    "needle",
    "needle .",
    "needle ./",
    "absent-everywhere",
    "-F needle(",
    "-F -e needle( -e [x",
    "-e needle -e other",
    "-i NEEDLE",
    "-i kelvin",
    "-S needle",
    "-S Needle",
    "-S [a--A]bc",
    "-S -e [a--A]bc -e xyz",
    "-S [a&&[^A]]bc",
    "-iS NEEDLE",
    "-Si NEEDLE",
    "-i -i NEEDLE",
    "-w needle",
    "-w need",
    "^needle",
    "needle$",
    "(?i)NEEDLE",
    "n..dle",
    "[[:upper:]]eedle",
    r"\bneedle\b",
    "a|b",
    "xy",
    "é",
    "[a&&b]",
    // Multiline and text
    "-U needle",
    r"-U needle\nend",
    "-U --multiline-dotall needle.*end",
    "--multiline-dotall needle.*end",
    "-a needle",
    "-a after~nul",
    r"-a \x00",
    // Output modes
    "-l needle",
    "-c needle",
    "--count-matches needle",
    "-o needle",
    "-oc needle",
    "-co needle",
    "-cl needle",
    "-lc needle",
    "-lo needle",
    "--count-matches -c needle",
    "-c --count-matches needle",
    "--json needle",
    "--json -c needle",
    "-c --json needle",
    "--json -l needle",
    "--json -C1 needle",
    "--json -N needle",
    "--json absent-everywhere",
    "-N needle",
    "--column needle",
    "-N --column needle",
    "--column -o needle",
    "-m1 needle",
    "-m 2 -m 1 needle",
    "-m1 -c needle",
    "-m0 needle",
    "-m1 -A1 needle",
    // Context
    "-A1 needle",
    "-B1 needle",
    "-C1 needle",
    "-C1 -A2 needle",
    "-A2 -C1 needle",
    "-C1 -B0 needle",
    "-C0 -A1 needle",
    "-C1 -c needle",
    "-C1 -l needle",
    "-C1 -o needle",
    "-N -C1 needle",
    // Line numbers, paths and order
    "-n needle",
    "-nN needle",
    "-Nn needle",
    "-n -c needle",
    "-n --no-heading --color never --max-columns 500 needle",
    "-H needle",
    "-I needle",
    "-HI needle",
    "-IH needle",
    "-I -c needle",
    "-I -l needle",
    "-I -C1 needle",
    "-NI needle",
    "--heading needle",
    "--no-heading --heading needle",
    "--heading --no-heading needle",
    "--heading -C1 needle",
    "--heading -I needle",
    "--heading -0 needle",
    "--heading -c needle",
    "--heading -o needle",
    "--vimgrep needle",
    "--vimgrep --heading needle",
    "--vimgrep -N needle",
    "--vimgrep -U needle",
    r"--vimgrep -U needle\nend",
    "--vimgrep -C1 needle",
    "--vimgrep -c needle",
    "-0 needle",
    "-0 -c needle",
    "-0 -l needle",
    "-0 -C1 needle",
    "-0 -I needle",
    "-0 --files",
    "--null --files-without-match needle",
    "-b needle",
    "-b -o needle",
    "-b --column needle",
    "-b -U needle",
    "-b -C1 needle",
    "-b -c needle",
    "--sort path needle",
    "--sort none needle",
    "--sort path --sortr path needle",
    "--sortr path --sort path needle",
    "--sortr path needle",
    "--sortr path needle docs src",
    "--sort path needle src docs",
    "--sort path needle ./src docs",
    "--sort path needle .",
    "--sort path -C1 --crlf needle",
    "--sort path --files",
    "--sort path --files src docs",
    "--sortr path --files",
    "--line-buffered needle",
    "--no-messages needle",
    // Case and kind of match
    "-s NEEDLE",
    "-i -s NEEDLE",
    "-s -i NEEDLE",
    "-S -s needle",
    "-s -S needle",
    "-x needle",
    "-x -i NEEDLE",
    "-x -w needle",
    "-w -x needle",
    "-xc needle",
    "-x -F needle",
    "-x needle.*",
    "-v needle",
    "-v .",
    "-v absent-everywhere",
    "-vc needle",
    "-vl needle",
    "-vo needle",
    "-vco needle",
    "-v --count-matches needle",
    "-v --count-matches -o needle",
    "-vi NEEDLE",
    "-vx needle",
    "-vw needle",
    "-vC1 needle",
    "-v -m2 needle",
    "-v -U needle",
    "-v -M10 needle",
    "-v --json needle",
    "-v -a needle",
    "-v -t rust needle",
    "-v needle src",
    "-vN needle",
    "--files-without-match needle",
    "--files-without-match -v needle",
    "--files-without-match -i NEEDLE",
    "--files-without-match -t rust needle",
    "--files-without-match -g !*.txt needle",
    "--files-without-match needle src",
    "--files-without-match absent-everywhere",
    "--files-without-match .*",
    "--files-without-match -U needle",
    "--files-without-match -a needle",
    "--files-without-match -l needle",
    "-l --files-without-match needle",
    "-c --files-without-match needle",
    "--passthru needle",
    "--passthrough needle",
    "--passthru absent-everywhere",
    "--passthru -v needle",
    "--passthru -c needle",
    "--passthru -o needle",
    "--passthru -C1 needle",
    "-C2 --passthru -A1 needle",
    "-C1 --passthru needle",
    "--passthru -r X needle",
    "--passthru -M10 needle",
    "--passthru -U needle",
    "--passthru --heading needle",
    "--passthru --json needle",
    "--passthru needle src",
    "--crlf needle$",
    "--crlf -x needle",
    "--crlf -c needle",
    "--crlf -C1 needle",
    "--crlf -j1 -C1 needle",
    "--crlf -j1 --heading needle",
    "--crlf -l needle",
    "--crlf -o needle.*",
    "--crlf -v needle",
    r"--crlf -U needle$\n.*",
    // Text of a line
    "-M10 needle",
    "-M9 needle",
    "-M0 needle",
    "-M5 -M0 needle",
    "-M0 -M5 needle",
    "-M10 -c needle",
    "-M10 -l needle",
    "-M3 -o needle",
    "-M10 -C1 needle",
    "-M10 --column needle",
    "-M10 -U needle",
    "-M10 --json needle",
    "-M10 --max-columns-preview needle",
    "-M3 --max-columns-preview -C1 needle",
    "-M3 --max-columns-preview -o needle",
    "--max-columns-preview needle",
    "--trim .",
    "--trim needle",
    "--trim -C1 needle",
    "--trim -M7 needle",
    "-r X needle",
    "-r X -o needle",
    "-r X -c needle",
    "-r X -M3 needle",
    "-r X --column needle",
    "-r X --json needle",
    "-r X -C1 needle",
    "-r X -U needle",
    "-r $1-$0 n(ee)dle",
    "-r ${x}~ (?P<x>n.)edle",
    "-r -x needle",
    "-e -needle",
    // Quiet
    "-q needle",
    "-q absent-everywhere",
    "-qv .*",
    "-qc needle",
    "-ql needle",
    "-q --json needle",
    "-q --files-without-match needle",
    "-q --files-without-match .*",
    "-q --files",
    "-q --files -g *.nothing",
    "-q -m1 needle",
    "-q -U needle",
    // Color
    "--color never needle",
    "--color auto needle",
    "--color always needle",
    "--color ansi needle",
    "--color always --color never needle",
    "--color always -c needle",
    "--color always -l needle",
    "--color always -o needle",
    "--color always -C1 needle",
    "--color always -v needle",
    "--color always --heading needle",
    "--color always --vimgrep needle",
    "--color always -M10 needle",
    "--color always -M10 --max-columns-preview needle",
    "--color always -r X needle",
    "--color always --trim needle",
    "--color always -U needle",
    "--color always --json needle",
    "--color always --files",
    "--color always -0 -c needle",
    "--color always --passthru needle",
    "--color always --colors match:fg:blue --colors path:none needle",
    "--color always --colors highlight:bg:yellow needle",
    "--colors match:fg:blue needle",
    // Types and globs
    "--iglob *.RS needle",
    "--iglob !*.RS needle",
    "--iglob *.RS -g !a.rs needle",
    "--iglob !A.rs -g *.rs needle",
    "--iglob SRC/** needle",
    "--iglob SKIP/** needle",
    "--iglob *.RS --files",
    "-t rust needle",
    "-t rust -t ts needle",
    "-T rust needle",
    "-T rust -t rust needle",
    "-t rust -T rust needle",
    "-t ts -T rust needle",
    "-t md absent-everywhere",
    "-g *.rs needle",
    "-g !*.rs needle",
    "-g *.txt -t rust needle",
    "-g !*.rs -t rust needle",
    "-g !src/ needle",
    "-g !src/ needle src",
    "-g /src/*.rs needle",
    "-g src/*.rs needle",
    "-g src/skipped.rs needle",
    "-g *.log needle",
    "-g *.rs -g !a.rs needle",
    "-g !a.rs -g *.rs needle",
    "-g **/deep/** needle",
    "-g .hidden.rs needle",
    "-g *.nothing needle",
    "-g skip/** needle",
    "-g **/skip/*.rs needle",
    "-g *.{rs,ts} needle",
    // Globs that bring back a skipped directory
    "-g * needle",
    "-g src/** needle",
    "-g skip needle",
    "-g .secret needle",
    "-g !.secret/b.rs -g .secret/** needle ./",
    "--files -g *",
    // Roots
    "needle src",
    "needle src/",
    "needle ./src",
    "needle ./src/",
    "needle src/deep docs",
    "needle docs ./src/deep/",
    "-t rust needle src",
    "-g !deep needle src",
    "-g !deep/ needle src/deep",
    "-c needle src",
    "-C1 needle src docs",
    "needle nested",
    // Threads
    "-j0 needle",
    "-j1 needle",
    "-j3 needle",
    // Files
    "--files",
    "--files .",
    "--files src",
    "--files ./src/",
    "--files -t rust",
    "--files -T rust",
    "--files -g *.rs",
    "--files -g !*.rs",
    "--files -g *.nothing",
    "-c --files",
    "--files -c needle",
];

/// Argument lists that the index does not know enough for.
const WALKED: &[&str] = &[
    "needle src/a.rs",
    "needle ./src/a.rs",
    "needle src/a.rs docs",
    "needle src/../src",
    "needle src/.",
    "needle src//deep",
    "needle src src/deep",
    "needle src src",
    "needle . src",
    "needle ..",
    "needle skip",
    "needle src/skipped.rs",
    "needle .secret",
    "needle .hidden.rs",
    "needle link",
    "needle link.txt",
    "needle missing",
    "needle src/a.rs missing",
    "needle missing src docs",
    "needle dangling",
    "needle early.bin",
    "needle src/a.rs early.bin",
    "-c needle early.bin src/a.rs",
    "-l needle early.bin",
    "-l needle early.bin src/a.rs",
    "needle late.bin",
    "needle late.bin docs",
    "-c needle late.bin",
    "-U needle late.bin",
    "-a needle early.bin",
    "needle utf16le.txt",
    "needle bom.txt",
    "needle big.txt",
    "-c needle big.txt src/a.rs",
    "-C1 needle src/a.rs docs/crlf.md",
    "--json needle early.bin",
    "--files src/a.rs docs",
    "--files link.txt",
    "--files missing src",
    "-g *.rs needle src/a.rs docs",
    "-H needle src/a.rs",
    "-I needle src/a.rs b.txt",
    "-HI needle src/a.rs",
    "--vimgrep needle src/a.rs",
    "-c -H needle src/a.rs",
    "-l needle src/a.rs",
    "-0 needle src/a.rs",
    "--heading needle src/a.rs",
    "--heading -H needle src/a.rs",
    "--heading needle src/a.rs b.txt",
    "-b needle big.txt",
    "-v needle big.txt b.txt",
    "-M5 needle big.txt",
    "-v needle early.bin",
    "-v needle late.bin",
    "--files-without-match needle early.bin src/b.ts b.txt",
    "--files-without-match needle src/b.ts",
    "--passthru needle src/a.rs",
    "--passthru needle late.bin",
    "-r X needle late.bin",
    "--color always needle late.bin",
    "--color always needle src/a.rs",
    "--crlf needle$ docs/crlf.md",
    "--crlf -C1 needle docs/crlf.md src/a.rs",
    "-q needle src/a.rs missing",
    "-q absent-everywhere src/a.rs missing",
    "-q needle missing",
    "--no-messages needle missing",
    "--no-messages needle src/a.rs missing",
    "--sort path needle src/skip src b.txt docs",
    "--sort path needle src/b.ts src/a.rs docs",
    "--sortr path needle src/b.ts src/a.rs docs",
    "--sort path -C1 needle src/a.rs docs b.txt",
    "--sort path needle src src",
    "--sort path --files src/b.ts src/a.rs docs",
    "--sort path --hidden needle",
    "--sortr path --hidden needle",
    "--sortr path --hidden --files",
    // Other files
    "-d1 needle",
    "-d 0 needle",
    "-d2 -d1 needle",
    "--max-depth 2 needle",
    "--maxdepth 1 needle src",
    "-d0 needle src/a.rs",
    "-d1 --files",
    "-L needle",
    "--follow needle src",
    "-L --files",
    "-L needle link",
    "-L -g *.rs needle",
    "--no-ignore-vcs needle",
    "--no-ignore-vcs -t rust needle",
    "--no-ignore-vcs --hidden needle",
    "--no-ignore-vcs --files",
    "--no-ignore-parent needle",
    "--no-ignore-parent needle src",
    "--no-ignore-parent --files",
    "--max-filesize 20 needle",
    "--max-filesize 1K needle",
    "--max-filesize 1M needle",
    "--max-filesize 1G -c needle",
    "--max-filesize 10 needle src/a.rs",
    "--max-filesize 20 --files",
    // Wider searches
    "-. needle",
    "--hidden needle",
    "--no-ignore needle",
    "--no-ignore --hidden needle",
    "-u needle",
    "-uu needle",
    "-uuu needle",
    "-uuu -c needle",
    "-uuu -l needle",
    "-uuu -o needle",
    "-uuu --json needle",
    "-uuu -a needle",
    "-uuu -C1 needle",
    "-. -t rust needle",
    "-u -g !*.rs needle",
    "--files -uu",
    "--files -.",
];

/// Both programs refuse these, or cannot match.
const REFUSED: &[&str] = &[
    "(",
    r"\x00|abc",
    r"a\nb",
    "-t nonsense needle",
    "-g [ needle",
    "-uuuu needle",
    "--iglob [ needle",
    "--max-filesize 1k needle",
    "--max-filesize +1 needle",
    "--max-filesize 99999999999G needle",
    "-M x needle",
    "--color sometimes needle",
    "--colors match:fg:nocolor needle",
    "--sort size needle",
    "--nonsense needle",
];

const DIRECTORIES: &[(&str, &[&str])] = &[
    (
        "src",
        &["needle", "needle .", "needle deep", "-t rust needle", "-g /a.rs needle", "-g src/a.rs needle", "--files"],
    ),
    ("src/deep", &["needle", "--files", "-g !deep/ needle"]),
    ("nested", &["needle", "--files", "-g *.log needle"]),
    ("skip", &["needle", "--files"]),
    (".secret", &["needle", "--files"]),
];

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
        .write(".github/ci.yml", "needle\n")
        .write("skip/f.rs", "needle\n")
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
    let owned = split(args);
    let args: Vec<&str> = owned.iter().map(String::as_str).collect();
    let expected = fixture.rg_in(cwd, &args);
    let mut indexed = false;
    for env in [&[][..], &[("NG_NO_SPLIT", "1")], &[("NG_NO_INDEX", "1")]] {
        let run = fixture.ng_in(cwd, &args, env);
        indexed |= run.indexed;
        let diff = |a: &[String], b: &[String]| {
            let b: HashSet<_> = b.iter().collect();
            let lines: Vec<_> =
                a.iter().filter(|line| !b.contains(line)).take(5).map(|l| &l[..l.len().min(200)]).collect();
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
    fixture.index();
    in_parallel(INDEXED, |args| {
        let indexed = compare(&fixture, "", args, "fresh");
        assert!(indexed || args.starts_with("-m0"), "the index did not answer {args}");
        // In the same order, which shows what is wrong between the lines too.
        if !args.contains("--sort") {
            compare(&fixture, "", &format!("--sort path {args}"), "fresh");
        }
    });
    in_parallel(&[WALKED, REFUSED].concat(), |args| {
        compare(&fixture, "", args, "fresh");
    });
    for args in WALKED {
        assert!(!fixture.ng(&split(args).iter().map(String::as_str).collect::<Vec<_>>()).indexed, "{args}");
    }
    for (cwd, lists) in DIRECTORIES {
        for args in *lists {
            let indexed = compare(&fixture, cwd, args, "fresh");
            // `nested` is a repository of its own, and has no index yet.
            assert_eq!(indexed, cwd.starts_with("src"), "{args} in {cwd}");
        }
    }
}

/// One change on disk, and whether the index still answers after it.
type Edit = (&'static str, bool, fn(&Fixture));

const EDITS: &[Edit] = &[
    ("modify a file", true, |f| {
        f.write("src/a.rs", "changed\nneedle here\n");
    }),
    ("modify with the same size and time", true, |f| {
        f.write("b.txt", "noodle\n");
        set_old(&f.root.join("b.txt"));
    }),
    ("replace with the same size and time", true, |f| {
        f.write("../new", "needle\n");
        set_old(&f.root.join("../new"));
        fs::rename(f.root.join("../new"), f.root.join("b.txt")).unwrap();
    }),
    ("create files", true, |f| {
        f.write("src/new.rs", "needle\n").write("src/.new.rs", "needle\n").write("src/new.log", "needle\n");
    }),
    ("create directories", true, |f| {
        f.write("fresh/deep/x.rs", "needle\n").write("fresh/skip/x.rs", "needle\n").write("fresh/.h/x.rs", "needle\n");
    }),
    ("delete a file", true, |f| fs::remove_file(f.root.join("src/b.ts")).unwrap()),
    ("delete a directory", true, |f| fs::remove_dir_all(f.root.join("docs")).unwrap()),
    ("rename a file", true, |f| fs::rename(f.root.join("src/a.rs"), f.root.join("src/z.rs")).unwrap()),
    ("rename a file to a skipped name", true, |f| {
        fs::rename(f.root.join("src/z.rs"), f.root.join("src/z.log")).unwrap();
    }),
    ("rename a directory", true, |f| fs::rename(f.root.join("src/deep"), f.root.join("moved")).unwrap()),
    ("replace a directory, same time", true, |f| {
        fs::rename(f.root.join("moved"), f.root.join("../away")).unwrap();
        f.write("moved/other.rs", "needle\n");
        set_old(&f.root.join("moved"));
    }),
    ("replace a file by a symlink", true, |f| {
        fs::rename(f.root.join("b.txt"), f.root.join("../alt")).unwrap();
        symlink("../alt", f.root.join("b.txt")).unwrap();
    }),
    ("replace a file by a directory", true, |f| {
        fs::remove_file(f.root.join("bom.txt")).unwrap();
        f.write("bom.txt/inside.txt", "needle\n");
    }),
    ("edit an ignore file", false, |f| {
        f.write(".ignore", "big.txt\n");
    }),
    ("edit an ignore file, same size and time", false, |f| {
        f.write(".ignore", "bom.txt\n");
        set_old(&f.root.join(".ignore"));
    }),
    ("add a .gitignore below", false, |f| {
        f.write("src/.gitignore", "*.rs\n");
    }),
    ("remove a .gitignore below", false, |f| fs::remove_file(f.root.join("src/.gitignore")).unwrap()),
    ("add an .rgignore below", false, |f| {
        f.write("src/.rgignore", "*.rs\n");
    }),
    ("remove an .rgignore below", false, |f| fs::remove_file(f.root.join("src/.rgignore")).unwrap()),
    ("remove the .ignore", false, |f| fs::remove_file(f.root.join(".ignore")).unwrap()),
    ("remove the .gitignore", false, |f| fs::remove_file(f.root.join(".gitignore")).unwrap()),
    ("add the .gitignore", false, |f| {
        f.write(".gitignore", "*.txt\n");
    }),
    ("edit the exclude file", false, |f| {
        f.write(".git/info/exclude", "moved/\n");
    }),
    ("remove the exclude file", false, |f| fs::remove_file(f.root.join(".git/info/exclude")).unwrap()),
    ("add the exclude file", false, |f| {
        f.write(".git/info/exclude", "src/\n");
    }),
    ("edit the exclude file below", false, |f| {
        f.write("nested/.git/info/exclude", "n.txt\n");
    }),
    ("edit the ignore file above", false, |f| {
        f.write("../.ignore", "other\n");
    }),
    ("remove the ignore file above", false, |f| fs::remove_file(f.root.join("../.ignore")).unwrap()),
    ("add an ignore file above", false, |f| {
        f.write("../.rgignore", "outer.txt\n");
    }),
    ("edit the global rules", false, |f| {
        f.write("../home/.config/git/ignore", "*.rs\n");
    }),
    ("remove the global rules", false, |f| fs::remove_file(f.root.join("../home/.config/git/ignore")).unwrap()),
    ("point git to other global rules", false, |f| {
        f.write("../home/other", "outer.txt\n");
        f.write("../home/.gitconfig", format!("[core]\nexcludesFile = {}\n", f.root.join("../home/other").display()));
    }),
    ("add a repository boundary", false, |f| fs::create_dir(f.root.join("moved/.git")).unwrap()),
    ("remove a repository boundary", false, |f| fs::remove_dir_all(f.root.join("nested/.git")).unwrap()),
    ("replace a directory by a symlink", false, |f| {
        fs::rename(f.root.join("moved"), f.root.join("../moved")).unwrap();
        symlink("../moved", f.root.join("moved")).unwrap();
    }),
];

const AFTER_EDIT: &[&str] = &[
    "needle",
    "noodle",
    "-t rust needle",
    "-g *.log needle",
    "-g !*.rs needle",
    "needle src",
    "--files",
    "--files -g *.rs",
];

fn edit_and_compare(fixture: &Fixture, (what, stays, edit): &Edit) {
    edit(fixture);
    for args in AFTER_EDIT {
        assert_eq!(compare(fixture, "", args, what), *stays, "{what}: {args}: whether the index answered");
    }
    compare(fixture, "", "-g moved needle", what);
    compare(fixture, "src", "needle", what);
}

#[test]
fn follows_every_change_on_disk() {
    if !has_rg() {
        return;
    }
    let fixture = tree("edits");
    for edit in EDITS {
        fixture.index();
        let before = fixture.ng(&["needle"]);
        assert!(before.indexed, "before: {}\n{}", edit.0, before.stderr);
        edit_and_compare(&fixture, edit);
    }
}

#[test]
fn follows_many_changes_on_one_index() {
    if !has_rg() {
        return;
    }
    let fixture = tree("edits-together");
    fixture.index();
    for edit in EDITS.iter().filter(|(_, stays, _)| *stays) {
        edit_and_compare(&fixture, edit);
    }
}
