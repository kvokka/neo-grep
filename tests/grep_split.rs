//! A big file is searched in pieces on all cores. The output must not depend on that.

pub mod common;

use std::fmt::Write as _;
use std::io::Read;
use std::os::unix::fs::{FileExt, PermissionsExt};
use std::process::Stdio;

use common::Fixture;

#[test]
fn split_search_prints_what_whole_file_search_prints() {
    let fixture = Fixture::new("split");
    // About 3 MB of lines; a needle now and then, also at piece edges whatever the piece size is.
    let mut text = String::new();
    for i in 0..60_000 {
        let needle = if i % 97 == 0 { "needle Service" } else { "hay" };
        writeln!(text, "line {i} with some {needle} padding to make it long enough {}", i * 7919).unwrap();
    }
    let half = text.len() / 2;
    fixture
        .write("src/big.txt", &text)
        .write("src/crlf-no-final-newline.txt", text.replace('\n', "\r\n") + "last needle line")
        .write("src/bom.txt", format!("\u{feff}needle first\n{text}"))
        .write("src/nul-inside.txt", format!("{}\0{}", &text[..half], &text[half..]))
        .write("src/small.txt", "a needle here\n")
        .write("src/long-lines.js", long_lines())
        .write("src/skipped-lines.js", skipped_lines())
        .index();

    for args in [
        &["needle"][..],
        &["-N", "needle"],
        &["-c", "needle"],
        &["-l", "needle"],
        &["-lc", "needle"],
        &["-cl", "needle"],
        &["-i", "NEEDLE SERVICE"],
        &["-S", "needle service"],
        &["-a", "needle"],
        &["-e", "needle", "-e", "line 77 "],
        &["-j0", "needle"],
        &["-j1", "needle"],
        &["needle", "./src/"],
        &[r"^line \d+0 with"],
        &["-w", "first"],
        &["absent-everywhere"],
        &["-C1", "line 97 "],
        &["-C0", "-A1", "line 97 "],
        &["-o", "need[a-z]+"],
        &["-oc", "need[a-z]+"],
        &["-oN", "need[a-z]+"],
        &["-o", "^"],
        &["-o", "Service.*$"],
        &["-o", "-M5", "need[a-z]+"],
        &["-o", "-v", "a"],
        &["-o", "-l", "needle"],
        &["--count-matches", "need|Serv"],
        &["--count-matches", "$"],
        &["--count-matches", "-v", "a"],
        &["rare Token"],
        &["-i", "RARE TOKEN"],
        &["-c", "rare Token"],
        &["-l", "rare Token"],
        &["-v", "rare Token"],
        &["-i", "task kiss"],
        &["-e", "rare Token", "-e", "Short.*line"],
        &["Short line"],
    ] {
        let split = fixture.ng(args);
        assert!(split.indexed && split.output.code.is_some_and(|code| code < 2), "{args:?}\n{}", split.stderr);
        for env in ["NG_NO_SPLIT", "NG_NO_INDEX"] {
            let whole = fixture.ng_in("", args, &[(env, "1")]);
            assert!(split.output == whole.output, "the result for {args:?} differs with {env}");
        }
    }
    let counts = fixture.ng(&["-c", "needle"]).output.lines;
    assert!(counts.contains(&r"src/big.txt:619\n".to_owned()), "{counts:?}");
}

/// Lines from a few bytes to 3 MB, the last one without a line break.
fn long_lines() -> String {
    let line = |len: usize| format!("{}needle Service{}", "a ".repeat(len / 4), " b".repeat(len / 4));
    let lines = [10, 700_000, 100, 3_000_000, 120_000, 1_200_000, 50, 600_000].map(line);
    lines.join("\n")
}

/// Long lines that are read in parts, most of them without a match. The text is at each place around the end of the first
/// part, and once with signs that only fold to ASCII.
fn skipped_lines() -> String {
    let text = (32_760..32_800).map(|at| {
        format!(
            "{}rare Token{}\n{}\nShort line",
            "ab".repeat(at / 2),
            "x ".repeat(70_000 + at % 2),
            "y ".repeat(90_000)
        )
    });
    let signs = format!("\n{}ta\u{17F}k \u{212A}iss{}\nShort line\n", "ab".repeat(100_000), "x ".repeat(70_000));
    text.collect::<Vec<_>>().join("\n") + &signs + &"z".repeat(300_000)
}

/// The output is not sorted by the test: the results of 8 threads come in path order, also when they are big.
#[test]
fn prints_in_path_order() {
    let fixture = Fixture::new("order");
    for i in 0..400 {
        let lines = if i % 50 == 7 { 20_000 } else { 1 + i % 5 };
        fixture.write(&format!("d{}/{i:03}", i % 10), format!("a needle in {i}\n").repeat(lines));
    }
    fixture.write("d5/long-lines.js", long_lines()).index();
    for args in [&["needle"][..], &["-C1", "needle"], &["-c", "needle"], &["-l", "needle"], &["-o", "needle"]] {
        let run = |threads: &str, split: bool| {
            let mut command = fixture.command(env!("CARGO_BIN_EXE_ng"), "");
            if !split {
                command.env("NG_NO_SPLIT", "1");
            }
            command.args(["grep", threads]).args(args).output().unwrap().stdout
        };
        let expected = run("-j1", false);
        let first_files = expected.split(|&b| b == b'\n').filter_map(|line| line.get(..2)).filter(|dir| dir[0] == b'd');
        assert!(first_files.is_sorted(), "{args:?} is not in path order");
        assert!(run("-j8", true) == expected && run("-j1", true) == expected, "{args:?} depends on the threads");
    }
}

#[test]
#[should_panic(expected = "Run as an unprivileged user")]
fn closed_pipe_rejects_a_readable_file() {
    check_pipe(0o600);
}

#[test]
#[should_panic(expected = "Run as an unprivileged user")]
fn closed_pipe_rejects_a_missing_file() {
    common::denied(std::fs::read(Fixture::new("missing").root.join("last")));
}

/// When nobody reads on, the rest is not searched. The last file would be an error.
#[test]
fn a_closed_pipe_stops_the_search() {
    check_pipe(0o000);
}

fn check_pipe(mode: u32) {
    let fixture = Fixture::new("pipe");
    for i in 0..300 {
        fixture.write(&format!("{i:03}"), "a needle in a line\n".repeat(5_000));
    }
    fixture.write("last", "needle\n").index();
    let last = fixture.root.join("last");
    std::fs::set_permissions(&last, std::fs::Permissions::from_mode(mode)).unwrap();
    common::denied(std::fs::read(&last));
    let full = fixture.ng(&["needle"]);
    assert_eq!(full.output.code, Some(2));
    assert!(full.stderr.contains("last"), "{}", full.stderr);
    let mut command = fixture.command(env!("CARGO_BIN_EXE_ng"), "");
    let mut child = command.args(["grep", "needle"]).stdout(Stdio::piped()).stderr(Stdio::piped()).spawn().unwrap();
    child.stdout.take().unwrap().read_exact(&mut [0; 100]).unwrap();
    let out = child.wait_with_output().unwrap();
    assert_eq!(out.status.code(), Some(0), "{}", String::from_utf8_lossy(&out.stderr));
}

/// The index says that a file has no NUL byte and how long it is. Both can be wrong by the time of the search.
#[test]
fn a_big_file_that_changed_after_the_index() {
    let text = "a needle in a line of some length\n".repeat(60_000);
    for (name, now) in [
        ("shorter", text[..text.len() / 2].to_owned()),
        ("longer", text.clone() + "last needle"),
        ("binary", format!("{}\0{}", &text[..1_100_000], &text[1_100_000..])),
        ("mark", format!("\u{feff}{text}")),
    ] {
        let fixture = Fixture::new(&format!("changed-{name}"));
        fixture.write("big", &text).index();
        fixture.write("big", &now);
        for args in [&["needle"][..], &["-c", "needle"], &["-l", "needle"], &["^a needle"]] {
            let run = fixture.ng(args);
            assert!(run.indexed);
            assert!(run.output == fixture.ng_in("", args, &[("NG_NO_INDEX", "1")]).output, "{name}: {args:?}");
        }
    }
}

/// ripgrep maps a file that the user names, and sees a NUL byte only at the start or next to a match.
#[test]
fn a_named_file_too_big_to_read_unseen() {
    let fixture = Fixture::new("huge");
    fixture.write("huge", "a line without it\n".repeat(5_000));
    let file = std::fs::File::options().write(true).open(fixture.root.join("huge")).unwrap();
    file.write_all_at(b"\nneedle\n", 257 << 20).unwrap(); // the hole in front reads as NUL bytes
    for args in [&["-c", "needle", "huge"], &["-F", "needle", "huge"]] {
        let run = fixture.ng(args);
        assert_eq!(run.output.lines.len(), 1);
        assert!(!run.output.lines[0].contains("binary"), "{:?}", run.output.lines);
        assert_eq!(run.output, fixture.rg_in("", args));
    }
}

/// Runs `args` in pieces and whole, and compares with ripgrep, which prints several files in any order.
fn same_as_ripgrep(fixture: &Fixture, args: &[&str]) {
    let split = fixture.ng(args).output;
    assert!(split == fixture.ng_in("", args, &[("NG_NO_SPLIT", "1")]).output, "{args:?} depends on the pieces");
    assert!(split == fixture.rg_in("", args), "{args:?} differs from ripgrep");
}

/// `text` with `inserted` at each of the places.
fn with(text: &str, inserted: &str, places: &[usize]) -> String {
    let mut text = text.to_owned();
    places.iter().rev().for_each(|at| text.insert_str(*at, inserted));
    text
}

/// A named file is searched in pieces too, though nobody knows whether it has a NUL byte.
#[test]
fn a_big_named_file() {
    let fixture = Fixture::new("named");
    let text = "a needle in a line\nand one with nothing\n".repeat(40_000);
    let odd = "x\0y needle\0 z\n";
    let line = |at: usize| at / 40 * 40;
    let absent = with(&text.replace("needle", "nothing"), odd, &[line(900_000), line(1_300_000)]);
    fixture
        .write("none", &text)
        .write("first", with(&text, odd, &[line(1_000)]))
        .write("late", with(&text, odd, &[line(700_000), line(900_000)]))
        .write("unseen", with(&text, "x\0\0y\n", &[line(700_000), line(1_200_000)]))
        .write("absent", absent)
        .write("mark", format!("\u{feff}{text}"))
        .write(
            "utf16",
            [&b"\xff\xfe"[..], &text.encode_utf16().flat_map(u16::to_le_bytes).collect::<Vec<_>>()].concat(),
        )
        .write("long", long_lines())
        .write("small", "a needle\n");
    for file in ["none", "first", "late", "unseen", "absent", "mark", "utf16", "long", "small"] {
        for args in [
            &["needle"][..],
            &["-c", "needle"],
            &["-l", "needle"],
            &["-o", "need"],
            &["-v", "nothing"],
            &["-c", "-v", "needle"],
            &["--count-matches", "n"],
            &["-H", "-w", "needle"],
            &["-N", "^a.*line$"],
            &["-C1", "y needle"],
            &["-A1", "-b", "needle"],
            &["-m2", "needle"],
            &["-v", "-m1", "-B1", "line"],
            &["--files-without-match", "y"],
            &["-U", r"line\nand"],
            &["-U", "--multiline-dotall", "y.*z"],
            &["y"],
            &["-a", "y"],
            &["-uuu", "y"],
            &["absent-everywhere"],
        ] {
            same_as_ripgrep(&fixture, &[args, &[file]].concat());
        }
    }
    // Around the edge after the second piece, the next one starts one byte early. A NUL byte is no line break here.
    for at in 122_874..122_884 {
        let name = format!("edge-{at}");
        fixture.write(&name, format!("{}{}\0needle\n{text}", "h\n".repeat((at - 6) / 2), &"oddline"[..6 + at % 2]));
        same_as_ripgrep(&fixture, &["needle", &name]);
        same_as_ripgrep(&fixture, &["^needle", &name]);
    }
    same_as_ripgrep(&fixture, &["needle", "late", "small", "unseen", "late", "none"]);
    same_as_ripgrep(&fixture, &["--sort", "path", "needle", "unseen", "late", "small"]);
}

/// A line that is longer than a piece is searched in parts. A match is at each place around the edges that a part sees.
#[test]
fn a_long_line_in_parts() {
    let fixture = Fixture::new("parts");
    let filler = "ab ".repeat(200_000);
    let places = [61_440, 65_536, 122_880, 126_976].into_iter().flat_map(|edge| edge - 8..edge + 4);
    for at in places.chain([0, 600_000]) {
        let line = with(&filler, "needle", &[at]);
        let text = format!("first\n{filler}\n{line}\nshort needle\n{filler}");
        fixture.write("text", &text[6..]).write("number", &text).write("last", format!("{text}\n{line}"));
        fixture.write("nul", format!("\0{text}")).write("nul-late", with(&text, "\0", &[900_000]));
        for args in [
            &["needle"][..],
            &[r"\bneedle\b"],
            &[r"\Bneedle"],
            &["^needle"],
            &["needle$"],
            &["-c", "need"],
            &["-l", "bneedle"],
            &["-M", "100", "needle"],
        ] {
            for file in ["text", "number", "last", "nul", "nul-late"] {
                same_as_ripgrep(&fixture, &[args, &[file]].concat());
            }
        }
    }
}

/// `-uuu` looks for a match in the pieces of a binary file, and what it prints then depends on the start of the file.
#[test]
fn a_big_binary_file() {
    let fixture = Fixture::new("past-nul");
    let text = "some text\0in a file\nand \0\0 more of it\n".repeat(40_000);
    let no_nul = text.replace('\0', " ");
    fixture
        .write("none", &text)
        .write("start", with(&text, "a needle\n", &[100]))
        .write("first-line", format!("needle 1\n{}", with(&text, "needle 2\n", &[900_000])))
        .write("late", with(&text, "\0needle\0", &[600_000, 1_100_000]))
        .write("edge", with(&text, "needle", &[61_437]))
        .write("nul-late", with(&with(&no_nul, "needle\n", &[200_000]), "\0", &[900_000]))
        .write("end", format!("{text}needle"))
        .write("mark", format!("\u{feff}{text}needle"))
        .write("long", format!("\0{}needle{}", "ab".repeat(400_000), "\0c".repeat(300_000)))
        .write("text", no_nul + "needle\n")
        .index_all();
    for args in [
        &["needle"][..],
        &["^needle$"],
        &["-l", "needle"],
        &["-c", "needle"],
        &["-o", "need"],
        &["-w", "needle"],
        &["-i", "NEEDLE"],
        &["-v", "t"],
        &["-a", "-c", "needle"],
        &["-C1", "needle"],
        &["(need)(le)"],
        &["-q", "needle"],
        &["absent-everywhere"],
    ] {
        same_as_ripgrep(&fixture, &[&["-uuu"], args].concat());
    }
    assert!(fixture.ng(&["-uuu", "needle"]).indexed);
}
