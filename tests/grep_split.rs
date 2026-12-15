//! A big file is searched in pieces on all cores. The output must not depend on that.

mod common;

use std::fmt::Write as _;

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
