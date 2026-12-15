//! `ng grep ARGS` must print what `rg -n ARGS` prints, from the index and without it, also after any change on disk.

mod common;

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
    // No literal, but a byte outside of ASCII
    r"[^\x00-\x7F]",
    r"[^\x00-\x7F]~needle",
    r"[\x{2100}-\x{214F}]elvin",
    r"-i \p{Latin}~needle",
    r"-a [^\x00-\x7F]",
    r"-v [^\x00-\x7F]",
    r"-U [^\x00-\x7F]\w*\n",
    r"(?-u:[\x80-\xFF])",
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
    "--sort modified needle",
    "--sortr modified -l needle",
    "--sort accessed needle src docs",
    "--sortr created --files",
    "--sort created --sort modified needle",
    "--sort modified --sort none needle",
    "--sort modified -C1 --crlf needle",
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
    "--sort modified needle src/a.rs docs",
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
];

/// The same without any ignore rule, from the index of the ignored directories.
const UNRESTRICTED: &[&str] = &[
    "--no-ignore needle",
    "--no-ignore --hidden needle",
    "--no-ignore --no-ignore-vcs --no-ignore-parent needle",
    "-u needle",
    "-uu needle",
    "-uuu needle",
    "-uuu -c needle",
    "-uuu -l needle",
    "-uuu -o needle",
    "-uuu --json needle",
    "-uuu -C1 needle",
    "-uuu after~nul",
    "-uuu needle .secret skip",
    "-u -g !*.rs needle",
    "-u -g !skip needle",
    "-u -g .h needle",
    "-u -g skip/** needle",
    "-u -g .secret/** needle",
    "-u -t rust needle",
    "-u -t rust needle .secret",
    "-u needle skip",
    "-u needle ./skip/ src",
    "-u needle skip/deep",
    "-u needle skip/.h",
    "-u needle .secret",
    "-u needle .secret/skip",
    "-u --files skip",
    "-uu needle skip .secret",
    "-uu -g !.h needle skip",
    "-uu -g !.git needle",
    "--files -u",
    "--files -uu",
    "--sort path -uu needle",
    "--sortr path -uu --files",
    "--sort modified -u needle",
    "--sort path -uuu -C1 needle",
    "-uuu -j1 --heading needle",
];

/// A start in a hidden directory, without `--hidden`.
const IN_HIDDEN: &[&str] = &[
    "needle .secret",
    "needle ./.secret/ src",
    "needle .secret/deep",
    "needle .secret/deep/.h",
    "needle .secret/.shown",
    "needle src/.cfg docs",
    "needle .git",
    "-a needle .git",
    "--files .git/info .github",
    "--files .secret",
    "-t rust needle .secret",
    "-T rust needle .secret",
    "-g *.rs needle .secret",
    "-g !deep needle .secret",
    "-g .h needle .secret",
    "-g .h/** needle .secret src",
    "-g .secret/** needle .secret",
    "-g .secret/skip needle .secret",
    "-g * needle .secret",
    "-g !.h needle .secret/deep .github",
    "-c needle .secret",
    "--sort path needle .secret src",
];

/// Argument lists that the index of the hidden directories must answer.
const HIDDEN: &[&str] = &[
    "-. needle",
    "--files -.",
    "--hidden needle .secret",
    "--hidden needle ./.secret/ src",
    "--hidden needle .secret/deep/.h",
    "--hidden needle src/.cfg docs",
    "--hidden needle .git",
    "--hidden -a needle .git",
    "--hidden --files .git/info .github",
    "--hidden -t rust needle .secret",
    "--hidden -g !deep needle .secret",
    "--hidden -g !.git needle",
    "--hidden -g !.git/ -g !.secret/ needle",
    "--hidden -g !.* needle",
    "--hidden -g !**/.h/** needle",
    "--hidden -g .secret/** needle",
    "--hidden -g .secret/skip needle",
    "--hidden -g .secret/skip/** needle",
    "--hidden -g .git/** needle",
    "--hidden -g .cfg needle",
    "--hidden -g config needle",
    "--hidden --iglob .SECRET/** needle",
    // In the style of Claude Code
    "--hidden --glob !.git --glob !.svn --glob !.hg --glob !.jj --max-columns 500 -l needle",
    "--hidden --glob !.git --glob !.svn --glob !.hg --glob !.jj --max-columns 500 -n --glob *.rs needle .",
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
        &[
            "needle",
            "needle .",
            "needle deep",
            "needle .cfg",
            "-t rust needle",
            "-g /a.rs needle",
            "-g src/a.rs needle",
            "--files",
        ],
    ),
    ("src/deep", &["needle", "--files", "-g !deep/ needle"]),
    ("nested", &["needle", "--files", "-g *.log needle"]),
    ("skip", &["needle", "--files"]),
    (".secret", &["needle", "--files", "needle deep", "-g .h needle"]),
    (".git/info", &["needle", "--files"]),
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

/// The same for changes that only `--hidden` sees.
const HIDDEN_EDITS: &[Edit] = &[
    ("modify a hidden file", true, |f| {
        f.write(".secret/f.rs", "changed\nneedle here\n");
    }),
    ("modify a hidden file with the same size and time", true, |f| {
        f.write(".secret/deep/f.ts", "noodle\n");
        set_old(&f.root.join(".secret/deep/f.ts"));
    }),
    ("create hidden files", true, |f| {
        f.write(".secret/new.rs", "needle\n").write(".secret/.new.rs", "needle\n").write(".secret/new.log", "needle\n");
    }),
    ("create hidden directories", true, |f| {
        f.write(".fresh/deep/x.rs", "needle\n")
            .write(".fresh/skip/x.rs", "needle\n")
            .write(".fresh/.h/x.rs", "needle\n");
        f.write(".secret/fresh/x.rs", "needle\n").write("visible/.fresh/x.rs", "needle\n");
    }),
    ("what git does", true, |f| {
        f.write(".git/index", "DIRC\0needle\n")
            .write(".git/HEAD", "needle\n")
            .write(".git/objects/ef/01", "\0needle\n");
        fs::remove_file(f.root.join(".git/objects/ab/cd")).unwrap();
        fs::remove_dir(f.root.join(".git/objects/ab")).unwrap();
        f.write(".git/logs/HEAD", "noodle\nneedle\n");
    }),
    ("delete a hidden file", true, |f| fs::remove_file(f.root.join("src/.cfg/f.rs")).unwrap()),
    ("rename a hidden directory", true, |f| {
        fs::rename(f.root.join(".github"), f.root.join(".gitlab")).unwrap();
    }),
    ("show a hidden directory", true, |f| fs::rename(f.root.join(".gitlab"), f.root.join("shown")).unwrap()),
    ("hide a directory", true, |f| fs::rename(f.root.join("docs"), f.root.join(".docs")).unwrap()),
    ("delete a hidden directory", true, |f| fs::remove_dir_all(f.root.join(".secret/deep")).unwrap()),
    ("edit a hidden ignore file, same size and time", false, |f| {
        f.write(".secret/.gitignore", "big.txt\n");
        set_old(&f.root.join(".secret/.gitignore"));
    }),
    ("add an ignore file in a hidden directory", false, |f| {
        f.write("src/.cfg/.ignore", "skipped.rs\n");
    }),
    ("remove an ignore file in a hidden directory", false, |f| {
        fs::remove_file(f.root.join("src/.cfg/.ignore")).unwrap();
    }),
    ("add an ignore file in .git", false, |f| {
        f.write(".git/.rgignore", "logs/\n");
    }),
    ("replace a hidden directory by a symlink", false, |f| {
        fs::rename(f.root.join("src/.cfg"), f.root.join("../cfg")).unwrap();
        symlink("../../cfg", f.root.join("src/.cfg")).unwrap();
    }),
];

/// The same for changes that only `-u` sees.
const IGNORED_EDITS: &[Edit] = &[
    ("modify an ignored file", true, |f| {
        f.write("skip/f.rs", "changed\nneedle here\n");
    }),
    ("modify an ignored file with the same size and time", true, |f| {
        f.write("skip/deep/x.log", "noodle\n");
        set_old(&f.root.join("skip/deep/x.log"));
    }),
    ("create ignored files", true, |f| {
        f.write("skip/new.rs", "needle\n").write("skip/.new.rs", "needle\n").write("skip/new/a/b.rs", "needle\n");
        f.write("skip/.new/b.rs", "needle\n");
    }),
    ("create an ignored directory", true, |f| {
        f.write("docs/skip/x.rs", "needle\n").write(".secret/deep/skip/.h/x.rs", "needle\n");
    }),
    ("edit an ignore file in an ignored directory", true, |f| {
        f.write("skip/.gitignore", "*\n").write("skip/deep/.ignore", "*\n");
    }),
    ("delete an ignored directory", true, |f| fs::remove_dir_all(f.root.join("skip/deep")).unwrap()),
    ("rename an ignored directory", true, |f| {
        fs::rename(f.root.join("src/skip"), f.root.join("src/seen")).unwrap();
    }),
    ("ignore a directory by its name", true, |f| fs::rename(f.root.join("docs"), f.root.join("docs.log")).unwrap()),
    ("replace an ignored directory by a symlink", false, |f| {
        fs::rename(f.root.join("skip/.h"), f.root.join("../h")).unwrap();
        symlink("../../h", f.root.join("skip/.h")).unwrap();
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

/// Which searches see the edit.
#[derive(Clone, Copy, PartialEq)]
enum Seen {
    Always,
    WithHidden,
    WithIgnored,
}

fn edit_and_compare(fixture: &Fixture, (what, stays, edit): &Edit, seen: Seen) {
    edit(fixture);
    let scopes = [
        ("", seen == Seen::Always),
        ("--hidden ", seen != Seen::WithIgnored),
        ("-u ", seen != Seen::WithHidden),
        ("-uu ", true),
    ];
    for (scope, sees) in scopes {
        for args in AFTER_EDIT {
            let args = format!("{scope}{args}");
            // The search in `src` does not see a change elsewhere, and only `-u` finds it there once a rule skips it.
            let indexed = compare(fixture, "", &args, what);
            assert!(
                indexed == (*stays || !sees)
                    || args.ends_with("src") && (seen != Seen::Always || scope.starts_with("-u")),
                "{what}: {args}: whether the index answered"
            );
        }
        compare(fixture, "", &format!("{scope}-g moved needle"), what);
        compare(fixture, "src", &format!("{scope}needle"), what);
        compare(fixture, "", &format!("{scope}needle .secret"), what);
        compare(fixture, "", &format!("{scope}needle skip"), what);
    }
    for args in ["--hidden -g !.git needle", "--hidden -g .fresh needle", "-u -g !skip needle", "-g .h needle .secret"]
    {
        compare(fixture, "", args, what);
    }
}

#[test]
fn follows_every_change_on_disk() {
    if !has_rg() {
        return;
    }
    for (name, edits, seen) in [
        ("edits", EDITS, Seen::Always),
        ("edits-hidden", HIDDEN_EDITS, Seen::WithHidden),
        ("edits-ignored", IGNORED_EDITS, Seen::WithIgnored),
    ] {
        let fixture = tree(name);
        for edit in edits {
            fixture.index_all();
            for args in [&["needle"][..], &["--hidden", "needle"], &["-uu", "needle"]] {
                let before = fixture.ng(args);
                assert!(before.indexed, "before: {}\n{}", edit.0, before.stderr);
            }
            edit_and_compare(&fixture, edit, seen);
        }
    }
}

#[test]
fn follows_many_changes_on_one_index() {
    if !has_rg() {
        return;
    }
    let fixture = tree("edits-together");
    fixture.index_all();
    for (edits, seen) in [(IGNORED_EDITS, Seen::WithIgnored), (HIDDEN_EDITS, Seen::WithHidden), (EDITS, Seen::Always)] {
        // `docs` is gone by then.
        let possible = |(what, stays, _): &&Edit| {
            *stays && (seen != Seen::Always || *what != "delete a directory") && *what != "hide a directory"
        };
        for edit in edits.iter().filter(possible) {
            edit_and_compare(&fixture, edit, seen);
        }
    }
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
