use super::candidates::{is_test, path_words};
use super::query::{can_begin_part, first_letters, is_symbol, said, strings};
use super::*;
use crate::search::{encode::file_name_stems, words::parts};

#[test]
fn symbols_are_told_from_words() {
    for symbol in ["Session", "get_user", "getUser", "HTTP", "_x", "foo_", "A::B", "a.b", "a->b.c", "A\\B"] {
        assert!(is_symbol(symbol), "{symbol}");
    }
    for words in ["session", "foo2", "a:::b", "a.", "2fa", "a-b", "how x", "é_x", "a.b()"] {
        assert!(!is_symbol(words), "{words}");
    }
    assert_eq!(
        Query::new("does StateManager use getUser or _x, my_foo, HTTP").wanted(),
        ["StateManager", "getUser", "_x", "my_foo"]
    );
    assert_eq!(Query::new("auth::Session").wanted(), ["Session"]);
    for (query, members) in [
        ("auth::Session", &["Session"][..]),
        ("UserStore get: what if", &["get"]),
        ("why UserStore.get and UserStore::set, UserStore", &["get", "set"]),
        ("store get", &[]),
    ] {
        assert_eq!(Query::new(query).members, members, "{query}");
    }
    for query in ["Layer", "Layer record", "class Layer", "Struct Layer type"] {
        assert_eq!(Query::new(query).symbol.as_deref(), Some("Layer"), "{query}");
    }
    for query in ["layer class", "Layer service", "Layer Stack class", "class"] {
        assert_eq!(Query::new(query).symbol, None, "{query}");
    }
}

#[test]
fn a_part_of_a_name_begins_where_the_words_are_cut() {
    let names = ["getHTTPResponse2", "retry_delay", "HTTPServer", "utf8Decode", "x2y", "MAX_SIZE", "__init__", "a1b22"];
    for name in names {
        for part in parts(name) {
            for len in 1..=part.len() {
                let start = &part[..len];
                assert!(can_begin_part(name, start), "{name} {start}");
                assert!(first_letters(name) & first_letters(start) != 0, "{name} {start}");
            }
        }
    }
    for (name, start) in [("connection", "on"), ("retryDelay", "etry"), ("build2013", "13"), ("retry", "retries")] {
        assert!(!can_begin_part(name, start), "{name} {start}");
    }
}

#[test]
fn a_part_is_said_next_to_a_neighbour_of_the_query() {
    let query = [("a", 1.0), ("b", 2.0), ("c", 3.0), ("d", 4.0)].map(|(text, weight)| Part::new(text, weight));
    assert_eq!(said(&query, "x cD, a (c) b"), 0.7);
    assert_eq!(said(&query, "a-b_cD"), 1.0);
    assert_eq!(said(&query[..1], "a"), 0.0);
}

#[test]
fn strings_are_told_from_code() {
    let text = "fail(\"no \\\"user\\\"\" + 'given', `to`); // don't\nx = \"a\\nb\"";
    assert_eq!(
        strings(text).split_whitespace().collect::<Vec<_>>(),
        ["no", "\"user", "\"", "given", "to", "t", "a", "nb"]
    );
    let query =
        [("no", 1.0), ("user", 3.0), ("given", 1.0), ("fail", 5.0)].map(|(text, weight)| Part::new(text, weight));
    assert_eq!(said(&query, &strings(text)), 0.5);
}

#[test]
fn a_file_is_called_by_its_name_or_its_directory() {
    for (path, stems, words) in [
        ("src/axum/extract/mod.rs", &["extract"][..], "extract mod"),
        ("a/httpClient/retry_delay.ts", &["retri", "delay"], "http client retry delay"),
        ("a/.pnpmfile", &["pnpmfile"], "a pnpmfile"),
        ("index.js", &["index"], "index"),
    ] {
        assert_eq!(
            (file_name_stems(path), path_words(path).as_str()),
            (stems.iter().map(ToString::to_string).collect(), words)
        );
    }
}

#[test]
fn tests_are_known_by_their_path() {
    for path in ["test_a.py", "a/FooTests.java", "x/foo.test.tsx", "FooTestCase.php", "tests/a.rs", "a-spec/b.c"] {
        assert!(is_test(path), "{path}");
    }
    for path in ["src/latest/a.py", "contest.py", "a/Attest.java.txt", "respect.rs"] {
        assert!(!is_test(path), "{path}");
    }
}
